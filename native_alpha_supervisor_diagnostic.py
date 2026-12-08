"""Bounded failure evidence for the native worker supervisor. Never export stderr."""
import re
PHASES={"user_guard","spawn","startup","preflight","control","probe","comparison","stream","invalid_receipt","child_exit","no_report","timeout","cleanup"}
REASONS={"unknown","permission","missing_file","import","python_exception","killed","exit_nonzero","invalid_receipt","no_report","timeout","spawn","user_guard","cleanup"}
STAGES={"user_guard","spawn","startup","preflight","control","probe","comparison"}
KEYS={"phase","last_stage","reason","exit_code","worker_entered","stderr_seen"}
def canonical(d):
    if type(d) is not dict or set(d)!=KEYS:raise ValueError("supervisor diagnostic schema")
    if d["phase"] not in PHASES or d["last_stage"] not in STAGES or d["reason"] not in REASONS:raise ValueError("supervisor diagnostic value")
    rc=d["exit_code"]
    if rc is not None and (type(rc) is not int or not -2147483648<=rc<=4294967295):raise ValueError("supervisor exit")
    if any(type(d[k]) is not bool for k in ("worker_entered","stderr_seen")):raise ValueError("supervisor flags")
    return dict(d)
class StderrSignals:
    """Drain without retaining raw lines, paths or arbitrary text."""
    def __init__(self):self.seen=False;self.reason="unknown";self.tail=b""
    def feed(self,data):
        if not data:return
        self.seen=True
        raw=self.tail+data
        self.tail=raw[-128:]
        for marker,reason in ((b"ModuleNotFoundError:","import"),(b"ImportError:","import"),(b"PermissionError:","permission"),(b"FileNotFoundError:","missing_file"),(b"can't open file","missing_file"),(b"Traceback (most recent call last):","python_exception")):
            if marker in raw:
                if self.reason in ("unknown","python_exception"):self.reason=reason
                if reason!="python_exception":break
    def clear(self):self.tail=b""
def summarize(phase,rc,entered,signals,reason=None,last_stage="startup"):
    if reason is None:
        if phase in ("invalid_receipt","no_report","timeout","spawn","user_guard","cleanup"):reason=phase
        elif rc is not None and rc<0:reason="killed"
        elif signals.reason!="unknown":reason=signals.reason
        elif rc:reason="exit_nonzero"
        else:reason="unknown"
    return canonical(dict(phase=phase,last_stage=last_stage,reason=reason,exit_code=rc,worker_entered=entered,stderr_seen=signals.seen))
