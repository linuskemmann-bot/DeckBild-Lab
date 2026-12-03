"""Read-only pacing analysis of a validated fixed Lab receipt.

Presentation frametimes and isolated model costs are deliberately kept separate:
neither GPU utilization nor a display FPS cap proves executable GPU headroom.
"""
import argparse
import json
import math
import statistics
from pathlib import Path

from fixed_report import canonical

TARGET_FPS = (30, 40, 45, 50, 60)


def input_route(environment, game):
    """Describe evidence and the missing gate without declaring binary compatibility."""
    route = environment.get("native_route") or {}
    preflight = environment.get("observer_preflight") or {}
    profile = environment.get("requested_profile") or {}
    observation = game.get("observation_status", "missing")
    native = game.get("native_evidence_status", "not_advertised")
    if observation in ("passed", "partial") or native == "reported":
        state = "game_data_reported"
    elif profile.get("scale") == "stock" and route.get("state") == "mapped_game":
        state = "native_route_unobserved"
    elif observation == "missing":
        state = "observer_missing"
    else:
        state = "unknown"
    return {
        "state": state,
        "selected_scale": profile.get("scale", "unknown"),
        "native_route": route.get("state", "unknown"),
        "native_api": route.get("api", "unknown"),
        "ffx_export_abi_match": preflight.get("abi_match"),
        "pinned_sdk_binary_match": preflight.get("sdk_exact"),
        "qualified_game_observer": preflight.get("game_qualified", False),
        "observation_status": observation,
        "native_evidence_status": native,
        "limits": "Matching exports or differing file hashes do not establish resource layout, runtime ABI compatibility, depth/motion availability, or permission to replace a game library."
    }


def fsr_isolated_cost(fsr):
    """Use only timestamped, physical-device model-on fixture samples."""
    if fsr.get("status") != "passed" or fsr.get("physical_device_reported") is not True or fsr.get("actual_game_route") is not False:
        return []
    timing = fsr.get("timing") or {}
    if timing.get("status") != "passed":
        return []
    result = []
    for case in timing.get("cases", []):
        rows = case["modes"]["same-on"]
        costs = sorted(1000 * r["model_ticks"] / r["frequency"] for r in rows)
        result.append({"output_extent": case["output_extent"], "sample_count": len(costs),
                       "model_sha256": fsr["model_sha256"],
                       "timed_scope": "model_pack_and_processing_in_d3d12_fsr_fixture",
                       "isolated_model_stage_median_ms": round(statistics.median(costs), 4),
                       "isolated_model_stage_p95_ms": round(costs[math.ceil(.95 * len(costs)) - 1], 4),
                       "actual_game_route": False})
    return result


def analyze(raw):
    report = canonical(raw)
    game = report["stages"]["gameplay"]["data"] or {}
    hw = report["stages"]["hardware"]["data"] or {}
    fsr = report["stages"]["fsr"]["data"] or {}
    environment = report["stages"]["environment"]["data"] or {}
    windows = []
    for segment_index, segment in enumerate(game.get("segments", [])):
        for row in segment.get("windows", []):
            if row["n"] < 300 or row["mean_ms"] is None:
                continue
            p95 = row.get("p95_ms_upper_bin")
            windows.append({
                "segment_index": segment_index,
                "offset_s": row["offset_s"],
                "samples": row["n"],
                "presentation_mean_ms": row["mean_ms"],
                "presentation_p95_upper_ms": p95,
                "over_33ms": row.get("over33"),
                "over_50ms": row["over50"],
                "gpu_busy_pct_mean": row["hardware"].get("gpu_busy_pct"),
                "gpu_clock_mhz_mean": row["hardware"].get("gpu_clock_mhz"),
                "presentation_p95_margin_ms": {
                    str(fps): round(1000 / fps - p95, 2) if p95 is not None else None
                    for fps in TARGET_FPS
                },
            })
    models = []
    if hw.get("schema") == 2 and hw.get("complete") is True:
        for name, row in hw["summary"].items():
            repeats = [v for v in hw["runs"] if v["model"] == name]
            models.append({"model": name, "output_extent": [1280, 800],
                           "model_sha256": repeats[0]["model_sha256"],
                           "timed_scope": "standalone_architecture_total_vulkan_fixture",
                           "isolated_total_p95_ms": row["total"]["worst_run_p95_ms"],
                           "allocation_bytes_max": max(v["metrics"]["owned_buffer_image_allocation_bytes"] for v in repeats)})
    fsr_stages = fsr_isolated_cost(fsr)
    same_weights = bool(models and fsr_stages and any(
        a["model_sha256"] == b["model_sha256"] for a in models for b in fsr_stages))
    return {"schema": "pacing-analysis-v1", "source": "validated_fixed_measurement",
            "gameplay_status": report["stages"]["gameplay"]["status"],
            "observer_status": game.get("observation_status", "missing"),
            "input_route": input_route(environment, game),
            "window_count": len(windows), "windows": windows,
            "hardware_status": report["stages"]["hardware"]["status"],
            "isolated_models": models,
            "fsr_status": report["stages"]["fsr"]["status"],
            "isolated_fsr_model_stages": fsr_stages,
            "benchmark_comparability": "same_weights_different_fixture" if same_weights else
                "different_weights_or_missing_benchmark",
            "interpretation": "Presentation p95 margins are time-to-display-target only. They are not spare GPU time, native FPS, or an active Realism qualification. Isolated model times must not be added to or subtracted from gameplay values without in-game GPU timestamps and matching geometry."}


def main():
    parser = argparse.ArgumentParser(description="Inspect fixed Lab receipt without changing game settings")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.report.stat().st_size > 1024 * 1024:
        parser.error("report too large")
    print(json.dumps(analyze(json.loads(args.report.read_text())), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
