"""One-off review handoff for the qualified padded V11 candidate.

Uses the existing shadow LAB staging contract; no package build, fetch,
launcher, game path, privilege or production variant changes. Run with
PYTHONPATH pointing at the pinned LAB 0.4.64 source tree. The caller must
supply the existing verified base/current fixture packages, not game files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from native_alpha_candidate_contract import _stage_raw
from native_alpha_next_review import CURRENT, current_hashes
from native_alpha_comparison import require
from native_alpha_probe_package import digest

HOST = "a25b65d38466c0c763185a95177cf21a16ae17e4"
RUN = "48185499198"
ID = "pack_stem_tile_padded_800p"
DLL_SHA = "19730a729e600352c52f0da90bc54430c22584262789e972195b78de1797d07d"
DLL_SIZE = 27934720
ADAPTER_SHA = "d751192ad0f6dc8b2795adc852baa078eb56315d133f2ed227e06e07ef1b7065"
PLAN_SHA = "3fca264666fc9af7fbd0d0456ca2a7fa7faa3a43a464ac055d153ee75b6837d7"
ORIGINALS = {
    "build": (16228343416, 6737565, "496c2ead92cad0da2d083be784b3e075736b8d194ff7418be219ddb3922d3452"),
    "warp": (16229766557, 3287, "2fb4e82b6913202118103d0dd19301f67ec7d84242996b7b6fc0cef68f01bdde"),
    "qualification": (16228618486, 945, "b08356815a43210b5eefa687e968157545ee74ce9738b99e0b272308df976048"),
}


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _open(path, role):
    path = Path(path)
    _, length, sha = ORIGINALS[role]
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == length
            and digest(path) == sha, "padded original " + role)
    return zipfile.ZipFile(path)


def _json(z, name):
    require(z.namelist().count(name) == 1 and z.getinfo(name).file_size <= 65536,
            "receipt entry " + name)
    return json.loads(z.read(name).decode("utf-8-sig"))


def _scope(row):
    require(row["fixture_only"] is True and row["runtime_approved"] is False
            and row["physical_game_approved"] is False, "fixture scope")


def review_candidate(build, warp, qualification):
    """Bind the actual native binary to the already completed same-run evidence."""
    with _open(build, "build") as b, _open(warp, "warp") as w, _open(qualification, "qualification") as q:
        require(b.namelist().count("OptiScaler.dll") == 1 and b.getinfo("OptiScaler.dll").file_size == DLL_SIZE,
                "native entry")
        e = _json(b, "evidence.json")
        require(e["host_commit"] == HOST and e["actual_game_route"] is False and e["runtime_approved"] is False,
                "native scope")
        require(_hash(b.read("OptiScaler.dll")) == DLL_SHA and b.read("OptiScaler.sha256").decode().strip() == DLL_SHA,
                "native DLL")
        a = _json(b, "padded-adapter.json")
        _scope(a)
        require(_hash(b.read("padded-adapter.json")) == ADAPTER_SHA and a["logical"] == [853, 533]
                and a["allocation"] == [936, 584], "adapter")
        for name, sha in a["after"].items():
            require(b.namelist().count(name) == 1 and _hash(b.read(name)) == sha, "adapter source " + name)
        r = _json(w, "padded-report.json")
        _scope(r)
        require(r["status"] == "passed" and r["logical"] == [853, 533] and r["allocation"] == [936, 584]
                and r["output"] == [1280, 800] and r["padding_checks"] == {"bypass": [], "off": [91975]*3, "on": [91975]*3}
                and set(r["runs"]) == {"bypass", "off", "on"} and all(len(x) == 3 for x in r["runs"].values())
                and len(r["comparisons"]) == 3 and all(x["active_changed"] is True and x["control_bit_exact"] is True for x in r["comparisons"]),
                "padded render evidence")
        wr = _json(w, "warp-receipt.json")
        pad = wr["padded_adapter"]
        require(pad["adapter_sha256"] == ADAPTER_SHA and pad["report_sha256"] == _hash(w.read("padded-report.json"))
                and wr["fixture_sha256"] == r["fixture_sha256"] and pad["frames"] == 9 and pad["control_pairs"] == 3
                and pad["padding_checks"] == 6 and pad["pixels_per_check"] == 91975
                and pad["fixture_only"] is True and pad["runtime_approved"] is False, "padded receipt")
        final = _json(q, "qualification.json")
        _scope(final)
        require(final["status"] == "passed" and final["mode"] == "fresh-review"
                and final["physical_hardware_attested"] is False and len(final["variants"]) == 1, "qualification")
        row = final["variants"][0]
        native = row["native"]
        _scope(native)
        require(native["frames"] == 18 and native["exact_pairs"] == 9 and native["historical_shader_identity"] is False,
                "native comparison")
        require(len(row["warp"]) == 3 and {p["profile"] for p in row["warp"]} == {"800p", "900p", "glasses"}
                and wr in row["warp"], "three profile evidence")
        for item in [native, *row["warp"]]:
            require(item["run_id"] == RUN and item["revision"] == HOST and item["plan_sha256"] == PLAN_SHA
                    and item["dll_sha256"] == DLL_SHA and item["variant"] == "pack-stem-tile"
                    and item["runtime_approved"] is False, "same-run candidate")
        require(all(p["frames"] == 18 and p["exact_active_pairs"] == 3 and p["fixture_sha256"] == wr["fixture_sha256"]
                    for p in row["warp"]), "same fixture")
    return dict(schema="deckbild-padded-lab-review-handoff-v1", id=ID, host_revision=HOST,
                matrix_run=int(RUN), dll_sha256=DLL_SHA, dll_bytes=DLL_SIZE, adapter_sha256=ADAPTER_SHA,
                originals={k: dict(artifact=v[0], bytes=v[1], sha256=v[2]) for k,v in ORIGINALS.items()},
                logical=[853,533], allocation=[936,584], output=[1280,800], padded_fixture_frames=9,
                padded_control_pairs=3, padding_checks=6, reference_dll_sha256=CURRENT["candidate_dll_sha256"],
                caller_sha256=CURRENT["caller_sha256"], review_only=True, staged=False, fixture_only=True,
                device_handoff_verified=False, runtime_approved=False, physical_game_approved=False,
                publication_authorized=False)


def stage_padded_candidate(build, warp, qualification, base, current, target):
    """Materialize the verified binary only into a new isolated fixture slot."""
    receipt = review_candidate(build, warp, qualification)
    base, current, target = map(Path, (base, current, target))
    require(base.parent == current.parent == target.parent and target not in (base, current), "isolated target")
    pins = current_hashes(base)
    require(pins["dxgi.dll"] == receipt["reference_dll_sha256"] and pins["alpha-native-owner.exe"] == receipt["caller_sha256"],
            "reference/caller identity")
    with tempfile.TemporaryDirectory(prefix="padded-review-", dir=target.parent) as tmp:
        dll = Path(tmp)/"candidate.dll"
        with _open(build, "build") as z, z.open("OptiScaler.dll") as inp, dll.open("xb") as out:
            shutil.copyfileobj(inp, out, 1024*1024)
        _stage_raw(current, target, dll, pins, DLL_SHA, DLL_SIZE)
    receipt["staged"] = True
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("warp", type=Path)
    p.add_argument("qualification", type=Path)
    p.add_argument("base", type=Path)
    p.add_argument("current", type=Path)
    p.add_argument("target", type=Path)
    args = p.parse_args()
    print(json.dumps(stage_padded_candidate(args.build, args.warp, args.qualification, args.base, args.current, args.target),
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
