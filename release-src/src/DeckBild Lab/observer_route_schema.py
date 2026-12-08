"""Bounded aggregate observer evidence; never a renderer admission or raw-log export."""
import re
SCHEMA="deckbild-observer-route-v1"
POLLS=("polls","strict_process_polls","proxy_owned_polls","proxy_mapped_polls",
       "dx12_proxy_polls","ffx_proxy_polls","proxy_env_readable_polls",
       "proxy_appid_exact_polls","proxy_inspect_exact_polls","proxy_gate_exact_polls")
LOGS=("backend_marker_max","backend_valid_max","other_marker_max","malformed_max")
def empty(run):
    return {"schema":SCHEMA,"run_id":run,"log_read":False,
            **{k:0 for k in POLLS+LOGS}}
def canonical(r,run=None):
    if (type(r) is not dict or set(r)!={"schema","run_id","log_read",*POLLS,*LOGS}
        or r["schema"]!=SCHEMA or type(r["run_id"]) is not str
        or re.fullmatch(r"[a-f0-9]{32}",r["run_id"]) is None
        or (run is not None and r["run_id"]!=run) or type(r["log_read"]) is not bool
        or any(type(r[k]) is not int or not 0<=r[k]<=256 for k in POLLS)
        or any(type(r[k]) is not int or not 0<=r[k]<=16*1024*1024 for k in LOGS)):
        raise ValueError("observer_route_invalid")
    if not (all(r[k]<=r["polls"] for k in POLLS)
        and r["proxy_mapped_polls"]<=min(r["strict_process_polls"],r["proxy_owned_polls"])
        and all(r[k]<=r["proxy_mapped_polls"] for k in ("dx12_proxy_polls","ffx_proxy_polls","proxy_env_readable_polls"))
        and max(r["proxy_appid_exact_polls"],r["proxy_inspect_exact_polls"])<=r["proxy_env_readable_polls"]
        and r["proxy_gate_exact_polls"]<=min(r["proxy_appid_exact_polls"],r["proxy_inspect_exact_polls"])
        and r["backend_valid_max"]<=r["backend_marker_max"]
        and (r["log_read"] or not any(r[k] for k in LOGS))):
        raise ValueError("observer_route_invalid")
    return dict(r)
