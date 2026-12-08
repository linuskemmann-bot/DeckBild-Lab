"""Exact diagnostic candidate admission check using the unmodified updater validator.
No installation, release creation, credentials or runtime approval.
"""
import hashlib,json,sys,zipfile
from pathlib import Path
p=Path(sys.argv[1]).resolve();updater=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(updater))
from direct_updater.package_validation import validate_package,MAX_DOWNLOAD,MAX_EXPANDED
from direct_updater.security import assess_security
from direct_updater.github_releases import compatible_releases
assert 0<p.stat().st_size<=MAX_DOWNLOAD
base=Path(sys.argv[3]).resolve()
old=validate_package(base,"DeckBild Lab","0.4.63",expected_root="DeckBild Lab",expected_package_name="deckbild-lab")
new=validate_package(p,"DeckBild Lab","0.4.64",expected_root="DeckBild Lab",expected_package_name="deckbild-lab")
assert old["root"]==new["root"]=="DeckBild Lab"
assert old["package_name"]==new["package_name"]=="deckbild-lab"
assert new["expanded_size"]<=MAX_EXPANDED
for k in ("flags","root_requested","has_python_backend","external_binaries"):
    assert old["security"][k]==new["security"][k],k
digest=hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
url="https://github.com/linuskemmann-bot/DeckBild-Lab/releases/download/v0.4.64/DeckBild-Lab-0.4.64.zip"
r={"id":"v0.4.64","tag_name":"v0.4.64","draft":False,"prerelease":False,"assets":[
    {"id":"DeckBild-Lab-0.4.64.zip","name":"DeckBild-Lab-0.4.64.zip","browser_download_url":url,"digest":"sha256:"+digest,"size":p.stat().st_size}]}
choices,ambiguous=compatible_releases({"name":"DeckBild Lab"},[r])
assert choices and not ambiguous
assert choices[0][2]["name"]=="DeckBild-Lab-0.4.64.zip"
with zipfile.ZipFile(p) as z:
    assert not any(n.endswith(("hardware-review.zip","fused-overlay.zip","fused-dxgi.dll","specialization-overlay.zip","specialized-dxgi.dll","pack-stem-overlay.zip","pack-stem-dxgi.dll","residual-tile-overlay.zip","tiled-dxgi.dll","specialized-profile-overlay.zip","timing-dxgi.dll","timing-alpha-native-owner.exe","review-candidate.dll","candidate.dll")) for n in z.namelist())
    assert "DeckBild Lab/native_alpha_private_fetch.py" in z.namelist()
    assert "DeckBild Lab/native_alpha_private_probe.py" in z.namelist()
    assert "DeckBild Lab/native_alpha_overlay_fetch.py" in z.namelist()
    assert "DeckBild Lab/native_alpha_comparison.py" in z.namelist()
    assert "DeckBild Lab/native_alpha_candidate_contract.py" in z.namelist()
assessment=assess_security(new["security"],old["security"],True)
# Do not hide or suppress updater security review; report the findings.
report={"status":"passed","runtime_approved":False,"installed":False,"published":False,
        "package_sha256":digest,"package_bytes":p.stat().st_size,"expanded_bytes":new["expanded_size"],
        "minimum_staging_free_bytes":p.stat().st_size+MAX_EXPANDED+64*1024*1024,
        "manifest_privileges_unchanged":True,"external_binary_manifest_unchanged":True,
        "requires_acknowledgment":assessment["requires_acknowledgment"],"findings":assessment["findings"],
        "capability_changes":assessment["capability_changes"]}
print("NATIVE_ALPHA_UPDATER_PREFLIGHT_PASS",json.dumps(report,allow_nan=False))
Path(sys.argv[4]).write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
