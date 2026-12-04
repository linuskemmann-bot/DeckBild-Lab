import unittest,tempfile
from unittest.mock import patch
from pathlib import Path
from namespace_wine_fixture import diagnostic,sandbox,environment

class WineRouteTests(unittest.TestCase):
    def test_diagnostics_are_finite(self):
        self.assertEqual(diagnostic(b"bwrap: Creating new namespace failed: Operation not permitted"),"namespace_denied")
        self.assertEqual(diagnostic(b"wine: could not load kernel32.dll"),"wine_loader")
        self.assertEqual(diagnostic(b"/home/private/arbitrary"),"no_marker")
        self.assertEqual(diagnostic(b"anything",True),"ok")
    def test_mount_only_is_not_strict(self):
        with patch("namespace_wine_fixture.server_socket_mount",return_value=["--bind","/runtime/private","/run/user/1001"]):
            a=sandbox("/usr/bin/bwrap",Path("/game"),Path("/view"),Path("/runtime"),"mount_only")
            b=sandbox("/usr/bin/bwrap",Path("/game"),Path("/view"),Path("/runtime"),"strict")
        self.assertIn("--unshare-user",a)
        self.assertNotIn("--unshare-net",a)
        self.assertIn("--unshare-net",b)
        self.assertIn("--unshare-pid",b)
        self.assertIn("--ro-bind",a)
        self.assertEqual(a[a.index("/runtime/private")-1:a.index("/runtime/private")+2],["--bind","/runtime/private","/run/user/1001"])
        self.assertNotIn("/run/user",a)
        self.assertEqual(a[-6:],["--bind","/view","/game","--chdir","/game","--"])
    def test_prefix_and_caches_are_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=environment(root)
            for k in ("HOME","WINEPREFIX","XDG_RUNTIME_DIR","XDG_CACHE_HOME","XDG_CONFIG_HOME","XDG_DATA_HOME"):
                self.assertTrue(Path(e[k])==root or root in Path(e[k]).parents)
            self.assertNotIn("DISPLAY",e)
