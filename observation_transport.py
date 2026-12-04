"""Bounded retry of read-only final observation; no profile mutation or new run."""
import asyncio
from observation_sync import encode

SOURCES={"legacy","final_log","retained_checkpoint"}
CACHES={"unknown","saved","write_failed"}
RETRY={"bridge_failed","observation_collect_failed","observation_journal_failed","bridge_probe_failed",
       "observer_profile_read_failed","observer_game_lookup_failed","observer_patch_check_failed"}
def canonical(t):
    if (type(t) is not dict or set(t)!={"source","cache","attempts"} or
        t["source"] not in SOURCES or t["cache"] not in CACHES or
        type(t["attempts"]) is not int or not 1<=t["attempts"]<=2 or
        ((t["source"]=="legacy")!=(t["cache"]=="unknown"))):
        raise ValueError("observation_invalid_receipt")
    return t

async def final_receipt(bridge,run,ended):
    for attempt in (1,2):
        try:
            r=await bridge.request(run,"collect" if ended else "snapshot")
        except (OSError,asyncio.TimeoutError):
            if attempt==1:continue
            raise
        except ValueError as e:
            if attempt==1 and str(e) in RETRY:continue
            raise
        if type(r) is not dict or "report" not in r:
            raise ValueError("observation_invalid_receipt")
        if ("observation_source" in r)!=("observation_cache" in r):
            raise ValueError("observation_invalid_receipt")
        t=canonical({"source":r.get("observation_source","legacy"),
                     "cache":r.get("observation_cache","unknown"),"attempts":attempt})
        try:encode(r["report"])
        except (ValueError,TypeError,KeyError):raise ValueError("observation_invalid_receipt") from None
        return r["report"],t
