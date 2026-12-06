"""Download in existing trusted LAB supervisor; execute only via non-root probe worker."""
import asyncio,os,tempfile,threading
from pathlib import Path
from native_alpha_probe import NativeAlphaProbe
from native_alpha_contents_fetch import fetch_any as fetch,DownloadFailure
class PrivateNativeAlphaProbe(NativeAlphaProbe):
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
