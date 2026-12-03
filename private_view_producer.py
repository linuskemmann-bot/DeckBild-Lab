"""Research-only private-view metadata session adapter.

The host owns the staged directory and the process lifecycle. No launcher,
installer or production bridge registration is provided. A trusted caller
must supply a verified owned PID and explicit, revocable authorization.
"""
import os
from pathlib import Path
from native_session_host import HostSession,Conflict
from private_runtime_identity import capture,still_owned
from native_render_evidence import canonical

class PrivateProducer:
    def __init__(self,view,visible,hashes,owned_pid,authorized,proc=Path("/proc"),host_namespace=None):
        self.view=Path(view);self.visible=Path(visible);self.hashes=dict(hashes)
        if not callable(owned_pid) or not callable(authorized):
            raise ValueError("trusted host callbacks required")
        self.owned_pid=owned_pid;self.authorized=authorized
        self.proc=Path(proc);self.host_namespace=host_namespace
        self.session=None;self.identity=None
    def guard(self):
        try:
            return (self.identity is not None and self.authorized() is True
                    and self.owned_pid()==self.identity.pid
                    and still_owned(self.identity,self.view,self.visible,self.hashes,self.proc,self.host_namespace))
        except (OSError,ValueError,TypeError,RuntimeError):return False
    def begin(self,run,selection):
        if self.session is not None:return None
        if type(selection) is not dict or selection.get("app_id")!=292030 or selection.get("scale")!="stock":
            return None
        s=None
        try:
            if self.authorized() is not True:return None
            self.identity=capture(self.owned_pid(),self.view,self.visible,self.hashes,self.proc,self.host_namespace)
            if not self.guard():self.identity=None;return None
            s=HostSession(self.view,run,os.geteuid(),self.guard)
            s.__enter__();s.begin(True)
            self.session=s;return s
        except (OSError,ValueError,TypeError,Conflict,RuntimeError):
            if s is not None:
                try:
                    if s.marker_identity is not None:s.revoke()
                except (OSError,ValueError,Conflict):
                    # Retain exact owned session for explicit cleanup retry.
                    self.session=s
                    return None
                s.__exit__(None,None,None)
            self.identity=None;return None
    def freeze(self,lease):
        if lease is not self.session or lease is None:raise Conflict("wrong private lease")
        # A lost process identity or revoked consent never authorizes a report.
        # Revocation still removes the exact marker owned by this session.
        if not self.guard():
            lease.revoke()
            raise Conflict("private identity lost")
        return canonical(lease.stop(),lease.run)
    def close(self,lease):
        if self.session is None:return True
        if lease is not self.session:return False
        # Does not depend on continued consent or the child still running.
        # Failed cleanup keeps the session and prevents unsafe scratch removal.
        try:
            lease.revoke();lease.__exit__(None,None,None)
        except (OSError,ValueError,Conflict):return False
        self.session=None;self.identity=None
        return True
    def cleanup_pending(self):
        return self.session is not None
    def retry_cleanup(self):
        return self.close(self.session)
