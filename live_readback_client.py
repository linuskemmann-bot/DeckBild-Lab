"""Fence-retired aggregate GPU readback, independent of legacy backend observation."""
import asyncio
from live_readback_schema import canonical,require
async def receipt(bridge,run,finalized):
    if not finalized:return {"live_readback_status":"not_finalized"}
    try:
        r=await asyncio.wait_for(bridge.request(run,"live_readback_snapshot"),8)
        require(type(r) is dict and set(r)=={"evidence"})
        e=canonical(r["evidence"],run)
        return {"live_readback_status":"reported" if e["rows"] else "empty","live_readback_evidence":e}
    except asyncio.TimeoutError:return {"live_readback_status":"timeout"}
    except OSError:return {"live_readback_status":"host_unavailable"}
    except (ValueError,TypeError,KeyError):return {"live_readback_status":"invalid_receipt"}
def validate_fields(data,run=None):
    if "live_readback_status" not in data:
        require("live_readback_evidence" not in data);return
    s=data["live_readback_status"]
    require(s in ("reported","empty","timeout","host_unavailable","invalid_receipt","not_finalized"))
    require((s in ("reported","empty"))==("live_readback_evidence" in data))
    if s in ("reported","empty"):
        e=data["live_readback_evidence"]
        require(type(e) is dict)
        e=canonical(e,e.get("run_id") if run is None else run)
        require((s=="reported")==bool(e["rows"]))
