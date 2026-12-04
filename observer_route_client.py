"""Optional independent, fail-closed route evidence receipt; no promotion of gameplay status."""
import asyncio
from observer_route_schema import canonical
async def receipt(bridge,run,finalized):
    if not finalized:return {"observer_route_status":"not_finalized"}
    try:
        r=await asyncio.wait_for(bridge.request(run,"route_snapshot"),8)
        if type(r) is not dict or set(r)!={"evidence"}:raise ValueError("observer_route_invalid")
        e=canonical(r["evidence"],run)
        return {"observer_route_status":"reported" if e["polls"] or e["log_read"] else "empty","observer_route_evidence":e}
    except asyncio.TimeoutError:return {"observer_route_status":"timeout"}
    except OSError:return {"observer_route_status":"host_unavailable"}
    except (ValueError,TypeError,KeyError):return {"observer_route_status":"invalid_receipt"}
def validate_fields(data,run=None):
    if "observer_route_status" not in data:
        if "observer_route_evidence" in data:raise ValueError("observer_route_invalid")
        return
    s=data["observer_route_status"]
    if s not in ("reported","empty","timeout","host_unavailable","invalid_receipt","not_finalized"):
        raise ValueError("observer_route_invalid")
    if (s in ("reported","empty"))!=("observer_route_evidence" in data):
        raise ValueError("observer_route_invalid")
    if s in ("reported","empty"):
        e=canonical(data["observer_route_evidence"],run)
        if (s=="reported")!=bool(e["polls"] or e["log_read"]):raise ValueError("observer_route_invalid")
