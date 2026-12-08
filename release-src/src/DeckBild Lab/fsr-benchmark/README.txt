Standalone DeckBild FSR compatibility experiment. NOT an installer, game plugin, performance benchmark or DLSS 5 replacement.
On Windows with AMD hardware and Python 3.10+:
  python standalone-fsr-test.py --fetch-sdk --out test-results
On SteamOS desktop with Python 3.10+ and an installed Proton:
  python3 standalone-fsr-test.py --fetch-sdk --proton "/absolute/path/to/Proton/proton" --out test-results
Specify --steam-root if your Steam root differs. The runner creates a separate Proton prefix in the new output directory, never touches game prefixes or installs a plugin. Fetch mode downloads two official AMD SDK binaries at the pinned revision and verifies SHA256. Alternatively supply --sdk-dir for the exact files. No AMD binaries are bundled.
The six-frame 96x64 -> 192x128 test checks hardware-reported AMD adapter identity, real FSR 3.1.6, same-list vs two-list output and true bypass parity on the same device. No GPU performance, live game, HUD or visual-quality approval; Proton/Steam Deck compatibility is not yet demonstrated. If a test fails, report.json and logs remain local. No automatic upload.
