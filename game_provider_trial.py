"""Offline exact-game FFX trial. Never edits the game or qualifies a live hook.

Run the isolated provider fixture against copied DLLs on a supported Windows
host. The result is a prerequisite for, not proof of, a game observer.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from qualify_ffx_forwarder import qualify
from native_dispatch_receipt import parse

LOADER = "amd_fidelityfx_loader_dx12.dll"
PROVIDER = "amd_fidelityfx_upscaler_dx12.dll"
ORIGINAL = "DeckBildNativeOriginal.dll"
RUN = "b" * 32
VERSION = re.compile(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,3}\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
COMPAT = re.compile(r"3\.1\.(0|[1-9][0-9]{0,2})\Z")
STAGES = {"launch","adapter","shader","loader","query","dispatch","compare","output","complete",
          "identity","output_missing","output_mismatch","receipt_missing","receipt_invalid","worker_exception","supervisor_interrupted","unknown"}
class TrialError(ValueError):
    def __init__(self, mode, stage, outer=None, child=None):
        super().__init__("isolated provider failed" if stage!="output_mismatch" else "forwarded output mismatch")
        self.diagnostic={"mode":mode,"stage":stage,"outer_exit":outer,"child_exit":child}

def launch_diagnostic(mode, raw, rc, actual):
    markers=re.findall(rb"(?m)^provider_stage=([a-z_]+)\r?$",raw)
    stage=markers[-1].decode("ascii") if markers else "launch"
    if stage not in STAGES:stage="unknown"
    return TrialError(mode,stage,rc,actual)

def output_version(folder):
    files=list(folder.glob("output-*.bin"))
    if len(files)!=1:raise TrialError("direct","output_missing")
    name=files[0].name[len("output-"):-len(".bin")]
    if not COMPAT.fullmatch(name):raise TrialError("direct","query")
    return name


def checked_file(path, expected):
    path = Path(path)
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or not 0 < s.st_size < 256 * 1024 * 1024:
        raise ValueError("unsafe trial input")
    if not isinstance(expected, str) or not HEX.fullmatch(expected):
        raise ValueError("missing exact file identity")
    data = path.read_bytes()
    if len(data) != s.st_size or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("trial input changed")
    if path.lstat().st_ino != s.st_ino or path.lstat().st_mtime_ns != s.st_mtime_ns:
        raise ValueError("trial input changed")
    return data


def trial(game, candidate, fixture, shader, hashes, version, run=None, temp_parent=None):
    if not isinstance(version, str) or not (version=="auto" or VERSION.fullmatch(version)):
        raise ValueError("unsupported version label")
    if set(hashes) != {LOADER, PROVIDER, "candidate"}:
        raise ValueError("missing exact file identity")
    game = Path(game)
    loader = checked_file(game / LOADER, hashes[LOADER])
    provider = checked_file(game / PROVIDER, hashes[PROVIDER])
    proxy = checked_file(candidate, hashes["candidate"])
    surface = qualify(game / LOADER, candidate)
    if surface["original_sha256"] != hashes[LOADER] or surface["candidate_sha256"] != hashes["candidate"]:
        raise ValueError("export surface changed")
    if run is None:
        def run(exe, shader_path, dll, prefix, env):
            return subprocess.run([str(exe), str(shader_path), str(dll), str(prefix)],
                                  cwd=str(prefix.parent), env=env, timeout=90,
                                  capture_output=True, check=False).returncode
    with tempfile.TemporaryDirectory(prefix=".deckbild-game-provider-", dir=temp_parent) as temp:
        root = Path(temp)
        direct, forwarded = root / "direct", root / "forwarded"
        direct.mkdir(); forwarded.mkdir()
        (direct / LOADER).write_bytes(loader)
        (direct / PROVIDER).write_bytes(provider)
        (forwarded / LOADER).write_bytes(proxy)
        (forwarded / ORIGINAL).write_bytes(loader)
        (forwarded / PROVIDER).write_bytes(provider)
        (forwarded / ".deckbild-native-session").write_text(RUN + "\n", encoding="ascii")
        env = dict(os.environ, DECKBILD_PROVIDER_VERSION=version,
                   DECKBILD_PHYSICAL_D3D12="1", DECKBILD_SESSION_FIXTURE="1",
                   DECKBILD_METADATA_ONLY="1")
        for folder in (direct, forwarded):
            if run(fixture, shader, folder / LOADER, folder / "output", env) != 0:
                raise TrialError(folder.name,"launch")
            if folder==direct and version=="auto":
                version=output_version(direct)
                env["DECKBILD_PROVIDER_VERSION"]=version
        def read_output(folder):
            p=folder / ("output-" + version + ".bin")
            if not p.is_file() or p.is_symlink() or not 0<p.stat().st_size<=4*1024*1024:
                raise TrialError(folder.name,"output_missing")
            return p.read_bytes()
        a,b=read_output(direct),read_output(forwarded)
        if a != b:raise TrialError("compare","output_mismatch")
        receipt = forwarded / (".deckbild-native-" + RUN + ".jsonl")
        if not receipt.is_file() or receipt.is_symlink():raise TrialError("forwarded","receipt_missing")
        try:
            if receipt.stat().st_size>64*1536:raise ValueError("receipt size")
            rows = parse(receipt.read_bytes(), RUN)
        except (OSError,ValueError,TypeError,KeyError):raise TrialError("forwarded","receipt_invalid") from None
        if not rows or any(row["provider_rc"] != 0 for row in rows):
            raise TrialError("forwarded","receipt_invalid")
        return {"schema": "exact-game-provider-isolated-trial-v1", "version": version,
                "loader_sha256": hashes[LOADER], "provider_sha256": hashes[PROVIDER],
                "candidate_sha256": hashes["candidate"], "dispatch_samples": len(rows),
                "output_equal": True, "scope": "copied_game_binaries_isolated_physical_d3d12",
                "game_qualified": False}


def deck_trial(game, candidate, fixture, shader, hashes, version, route, home, idle=lambda: True):
    """Use an already qualified Proton route and its separate prefix, never the game prefix.

    The route comes from the existing FSR preflight; this does not initiate a
    game launch or alter its Steam profile. Output/logs stay in a private temp
    directory under home and are discarded after the bounded comparison.
    """
    from fsr_launch_matrix import full_launch, win
    base, steam, exe, strategy, probe, environment = route
    def run(fixture_path, shader_path, dll, prefix, extra):
        if not idle():
            raise ValueError("game running or insufficient memory")
        env = environment.copy()
        env.update({k: extra[k] for k in ("DECKBILD_PROVIDER_VERSION", "DECKBILD_PHYSICAL_D3D12", "DECKBILD_SESSION_FIXTURE", "DECKBILD_METADATA_ONLY")})
        rc, raw, actual = full_launch(base, steam, exe, strategy, probe, env,
                                    [win(fixture_path), win(shader_path), win(dll), win(prefix)],
                                    prefix.parent / "launch.log")
        if not idle():raise ValueError("game running or insufficient memory")
        if rc!=0 or actual!=0:raise launch_diagnostic(prefix.parent.name,raw,rc,actual)
        return 0
    return trial(game, candidate, fixture, shader, hashes, version, run, Path(home))


def main():
    import argparse
    p = argparse.ArgumentParser(description="Isolated physical D3D12 provider parity; game files remain untouched")
    for name in ("game", "candidate", "fixture", "shader", "hashes"):
        p.add_argument(name, type=Path)
    p.add_argument("--version", required=True)
    a = p.parse_args()
    print(json.dumps(trial(a.game, a.candidate, a.fixture, a.shader,
                           json.loads(a.hashes.read_text()), a.version), sort_keys=True))


if __name__ == "__main__":
    main()
