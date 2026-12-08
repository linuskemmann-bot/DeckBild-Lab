"""Download in existing trusted LAB supervisor; execute only via non-root probe worker."""
import asyncio,os,tempfile,threading
from pathlib import Path
from native_alpha_probe import NativeAlphaProbe
from native_alpha_contents_fetch import fetch_any as fetch,DownloadFailure
class PrivateNativeAlphaProbe(NativeAlphaProbe):
    async def fetch_optional(self):pass
    def ready(self):
        try:return self.box is not None and self.box.sync.config() is not None
        except (OSError,ValueError,TypeError):return False
    async def run(self):
        original=self.root
        try:
            self.progress="Privates Testpaket wird geprüft und geladen"
            with tempfile.TemporaryDirectory(prefix="deckbild-v11-private-",dir="/tmp") as name:
                self.root=Path(name)
                stop=threading.Event()
                task=asyncio.create_task(asyncio.to_thread(fetch,self.box.sync,self.root,stop))
                try:await asyncio.shield(task)
                except asyncio.CancelledError:
                    stop.set()
                    try:await task
                    except Exception:pass
                    raise
                await self.fetch_optional()
                # Only expose read-only, hash-verified payload to the Steam user.
                os.chmod(name,0o755)
                await super().run()
        except asyncio.CancelledError:
            if self.report is None:self.report=self.failure("cancelled");self.state="cancelled"
            raise
        except DownloadFailure as e:
            from native_alpha_probe import canonical
            self.report=canonical(dict(self.failure("payload_download_failed"),download_diagnostic=e.diagnostic));self.state="failed"
        except Exception:
            self.report=self.failure("payload_download_failed");self.state="failed"
        finally:
            self.root=original
            self.finish_receipt()

class ComparisonPrivateNativeAlphaProbe(PrivateNativeAlphaProbe):
    """Optional second variant, never a prerequisite for the reference run."""
    async def fetch_optional(self):
        from native_alpha_overlay_fetch import fetch_overlay
        from native_alpha_comparison import canonical as canonical_comparison,failure
        self.overlay_failure=None
        self.progress="Privates V11-Vergleichspaket wird geprüft"
        stop=threading.Event()
        task=asyncio.create_task(asyncio.to_thread(fetch_overlay,self.box.sync,self.root,stop))
        try:await asyncio.shield(task)
        except asyncio.CancelledError:
            stop.set()
            try:await task
            except Exception:pass
            raise
        except DownloadFailure as e:
            self.overlay_failure=canonical_comparison(dict(failure("overlay_download_failed"),download_diagnostic=e.diagnostic))
        except Exception:
            self.overlay_failure=failure("overlay_download_failed")
    async def read_result(self):
        from native_alpha_probe import canonical
        await super().read_result()
        error=getattr(self,"overlay_failure",None)
        if error is not None and self.report["status"]=="passed" and "comparison" not in self.report:
            self.report=canonical(dict(self.report,comparison=error))

class SpecializationPrivateNativeAlphaProbe(ComparisonPrivateNativeAlphaProbe):
    """Use only the fusion reference and the new specialization when available."""
    async def fetch_optional(self):
        from native_alpha_specialization_fetch import fetch_specialized
        from native_alpha_specialization import canonical as canonical_specialization,failure
        self.specialization_failure=None
        await super().fetch_optional()
        if self.overlay_failure is not None:return
        self.progress="Privates V11-Spezialisierungspaket wird geprüft"
        stop=threading.Event()
        task=asyncio.create_task(asyncio.to_thread(fetch_specialized,self.box.sync,self.root,stop))
        try:await asyncio.shield(task)
        except asyncio.CancelledError:
            stop.set()
            try:await task
            except Exception:pass
            raise
        except DownloadFailure as e:
            self.specialization_failure=canonical_specialization(dict(failure("overlay_download_failed"),download_diagnostic=e.diagnostic))
        except Exception:
            self.specialization_failure=failure("overlay_download_failed")
    async def read_result(self):
        from native_alpha_probe import canonical
        await super().read_result()
        error=getattr(self,"specialization_failure",None)
        if error is not None and self.report["status"]=="passed" and "reference_overlay_sha256" in self.report and "specialization" not in self.report:
            self.report=canonical(dict(self.report,specialization=error))

class ProfilePrivateNativeAlphaProbe(SpecializationPrivateNativeAlphaProbe):
    """Optional independent profile, not a prerequisite for performance comparison."""
    async def fetch_optional(self):
        from native_alpha_stage_profile_fetch import fetch_profile
        from native_alpha_stage_profile import canonical as canonical_profile,failure
        self.profile_failure=None
        await super().fetch_optional()
        if self.overlay_failure is not None:return
        self.progress="Privates V11-Profilingpaket wird geprüft"
        stop=threading.Event()
        task=asyncio.create_task(asyncio.to_thread(fetch_profile,self.box.sync,self.root,stop))
        try:await asyncio.shield(task)
        except asyncio.CancelledError:
            stop.set()
            try:await task
            except Exception:pass
            raise
        except DownloadFailure as e:
            self.profile_failure=canonical_profile(dict(failure("overlay_download_failed"),download_diagnostic=e.diagnostic))
        except Exception:
            self.profile_failure=failure("overlay_download_failed")
    async def read_result(self):
        from native_alpha_probe import canonical
        await super().read_result()
        error=getattr(self,"profile_failure",None)
        if error is not None and self.report["status"]=="passed" and "reference_overlay_sha256" in self.report and "stage_profile" not in self.report:
            self.report=canonical(dict(self.report,stage_profile=error))
