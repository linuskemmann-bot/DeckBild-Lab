"""Measured presentation budget stays separate from isolated GPU model cost."""
import unittest
from unittest.mock import patch

from pacing_analysis import analyze


def receipt(p95=23, hardware=True):
    window = {"offset_s": 30, "n": 1500, "mean_ms": 19.8, "over33": 20,
              "p95_ms_upper_bin": p95, "over50": 2,
              "hardware": {"gpu_busy_pct": 99.3, "gpu_clock_mhz": 1500}}
    model = {"model": "w12_f2", "model_sha256": "a" * 64,
             "metrics": {"owned_buffer_image_allocation_bytes": 58820112}}
    return {"stages": {
        "environment": {"data": {"requested_profile": {"scale": "stock"},
                                 "native_route": {"state": "mapped_game", "api": "dx12"},
                                 "observer_preflight": {"abi_match": True, "sdk_exact": False, "game_qualified": False}}},
        "gameplay": {"status": "partial", "data": {"observation_status": "missing", "segments": [{"windows": [window]}]}},
        "hardware": {"status": "passed" if hardware else "blocked",
                     "data": {"schema": 2, "complete": True, "runs": [model, model],
                              "summary": {"w12_f2": {"total": {"worst_run_p95_ms": 2.8}}}} if hardware else None},
        "fsr": {"status": "blocked", "data": None}}}


class PacingTests(unittest.TestCase):
    def test_saturated_gpu_never_becomes_claimed_headroom(self):
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            result = analyze(receipt())
        self.assertEqual(result["windows"][0]["gpu_busy_pct_mean"], 99.3)
        self.assertEqual(result["windows"][0]["presentation_p95_margin_ms"]["40"], 2.0)
        self.assertLess(result["windows"][0]["presentation_p95_margin_ms"]["50"], 0)
        self.assertEqual(result["isolated_models"][0]["isolated_total_p95_ms"], 2.8)
        self.assertEqual(result["benchmark_comparability"], "different_weights_or_missing_benchmark")
        self.assertNotIn("available_gpu_ms", result["windows"][0])
        self.assertEqual(result["observer_status"], "missing")
        self.assertEqual(result["input_route"]["state"], "native_route_unobserved")
        self.assertIs(result["input_route"]["ffx_export_abi_match"], True)
        self.assertIs(result["input_route"]["pinned_sdk_binary_match"], False)

    def test_legacy_window_and_blocked_hardware_have_explicit_missing_values(self):
        source = receipt(hardware=False)
        window = source["stages"]["gameplay"]["data"]["segments"][0]["windows"][0]
        window.pop("p95_ms_upper_bin");window.pop("over33")
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            result = analyze(source)
        self.assertEqual(result["isolated_models"], [])
        self.assertIsNone(result["windows"][0]["presentation_p95_margin_ms"]["40"])

    def test_instrumented_route_is_not_reported_missing(self):
        source = receipt(hardware=False)
        source["stages"]["gameplay"]["data"]["observation_status"] = "partial"
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            self.assertEqual(analyze(source)["input_route"]["state"], "game_data_reported")

    def test_isolated_fsr_cost_never_claims_game_qualification(self):
        source = receipt()
        source["stages"]["fsr"] = {"status": "passed", "data": {
            "status": "passed", "physical_device_reported": True, "actual_game_route": False,
            "model_sha256": "b" * 64,
            "timing": {"status": "passed", "cases": [{"output_extent": [1280, 800],
                "modes": {"same-on": [{"model_ticks": n, "frequency": 1000000} for n in (4000, 5000, 6000)]}}]}}}
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            result = analyze(source)
        self.assertEqual(result["isolated_fsr_model_stages"][0]["isolated_model_stage_p95_ms"], 6)
        self.assertFalse(result["isolated_fsr_model_stages"][0]["actual_game_route"])
        self.assertEqual(result["benchmark_comparability"], "different_weights_or_missing_benchmark")
        source["stages"]["fsr"]["data"]["model_sha256"] = "a" * 64
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            self.assertEqual(analyze(source)["benchmark_comparability"], "same_weights_different_fixture")
        source["stages"]["fsr"]["data"]["physical_device_reported"] = False
        with patch("pacing_analysis.canonical", side_effect=lambda r: r):
            self.assertEqual(analyze(source)["isolated_fsr_model_stages"], [])


if __name__ == "__main__":
    unittest.main()
