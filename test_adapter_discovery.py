import tempfile,unittest,json,hashlib
from pathlib import Path
from adapter_discovery import inspect_witcher

class AdapterDiscoveryTests(unittest.TestCase):
    def library(self,root,name='The Witcher 3'):
        apps=root/'steamapps';apps.mkdir(parents=True,exist_ok=True)
        (apps/'appmanifest_292030.acf').write_text('"AppState"\n{\n"appid" "292030"\n"installdir" "'+name+'"\n}\n')
        target=apps/'common'/name/'bin/x64_dx12';target.mkdir(parents=True)
        (target/'witcher3.exe').touch()
        return target
    def test_external_library_and_proxy(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);root=home/'.local/share/Steam';apps=root/'steamapps';apps.mkdir(parents=True)
            external=home/'sd card';target=self.library(external)
            (apps/'libraryfolders.vdf').write_text('"libraryfolders"\n{\n"1"\n{\n"path" "'+str(external)+'"\n}\n}\n')
            (target/'dxgi.dll').touch()
            self.assertEqual(inspect_witcher(home)['targets'][0]['state'],'proxy_present')
            (target/'ReShade.ini').touch()
            result=inspect_witcher(home);self.assertEqual(result['targets'][0]['state'],'reshade_candidate')
            self.assertNotIn(str(home),str(result))
    def test_managed_addon(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);target=self.library(home/'.local/share/Steam')
            binary=target/'DeckBildLabMetadata.addon64'
            binary.write_bytes(b'ours')
            self.assertFalse(inspect_witcher(home)['targets'][0]['addon_managed'])
            (target/'.deckbild-lab-addon.json').write_text(json.dumps({'schema':1,'name':binary.name,'sha256':hashlib.sha256(b'ours').hexdigest()}))
            self.assertTrue(inspect_witcher(home)['targets'][0]['addon_managed'])
            binary.write_bytes(b'changed')
            self.assertFalse(inspect_witcher(home)['targets'][0]['addon_managed'])
    def test_ambiguity_and_missing(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);self.assertEqual(inspect_witcher(home)['state'],'not_found')
            self.assertEqual(inspect_witcher(None)['state'],'home_unavailable')
            self.library(home/'.local/share/Steam');self.library(home/'.steam/steam')
            self.assertEqual(inspect_witcher(home)['state'],'ambiguous')
    def test_manifest_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);apps=home/'.local/share/Steam/steamapps';apps.mkdir(parents=True)
            (apps/'appmanifest_292030.acf').write_text('"appid" "292030"\n"installdir" "../other"\n')
            self.assertEqual(inspect_witcher(home)['state'],'not_found')
