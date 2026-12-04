"""Direct game-input metadata independent of backend receipt or GPU verification."""
import asyncio
from direct_input_schema import canonical,require
async def receipt(bridge,run,finalized):
    if not finalized:return {"direct_input_status":"not_finalized"}
    try:
        r=await asyncio.wait_for(bridge.request(run,"direct_input_snapshot"),8)
        require(type(r) is dict and set(r)=={"evidence"})
        e=canonical(r["evidence"],run)
        return {"direct_input_status":"reported" if e["rows"] else "empty","direct_input_evidence":e}
    except asyncio.TimeoutError:return {"direct_input_status":"timeout"}
    except OSError:return {"direct_input_status":"host_unavailable"}
    except (ValueError,TypeError,KeyError):return {"direct_input_status":"invalid_receipt"}
def validate_fields(data,run=None):
    if "direct_input_status" not in data:
        require("direct_input_evidence" not in data);return
    s=data["direct_input_status"]
    require(s in ("reported","empty","timeout","host_unavailable","invalid_receipt","not_finalized"))
    require((s in ("reported","empty"))==("direct_input_evidence" in data))
    if s in ("reported","empty"):
        e=data["direct_input_evidence"]
        require(type(e) is dict)
        e=canonical(e,e.get("run_id") if run is None else run)
        require((s=="reported")==bool(e["rows"]))
