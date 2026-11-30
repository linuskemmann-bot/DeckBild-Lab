import unittest
from launch_plan import plan_launch
B='/home/deck/DeckBild Lab/render-bridge.json'
class LaunchPlanTests(unittest.TestCase):
    def test_empty(self):
        r=plan_launch('',B);self.assertEqual(r['state'],'ready')
        self.assertIn('%command%',r['options'])
    def test_preservation_and_idempotence(self):
        old='WINEDLLOVERRIDES="dxgi=n,b"  FSR_MODE=4 %command% -dx12'
        r=plan_launch(old,B);self.assertEqual(r['state'],'ready')
        self.assertTrue(r['options'].endswith(old))
        self.assertEqual(plan_launch(r['options'],B)['state'],'unchanged')
        removed=plan_launch(r['options'],B,'remove')
        self.assertEqual(removed['options'].strip(),old)
    def test_complex_commands_blocked(self):
        for v in ['gamemoderun %command%','%command%; echo x','%command% %command%','FOO=$(x) %command%','%command% | tee x','%command% --foo=$HOME','FOO="x$HOME" %command%','FOO=x%command%','"%command%"','FOO=x']:
            self.assertEqual(plan_launch(v,B)['state'],'unsupported',v)
    def test_conflict(self):
        self.assertEqual(plan_launch('DECKBILD_LAB_BRIDGE=/other %command%',B)['state'],'conflict')
        self.assertEqual(plan_launch('DECKBILD_LAB_BRIDGE=/a DECKBILD_LAB_BRIDGE=/b %command%',B)['state'],'conflict')
    def test_noop_remove(self):
        self.assertEqual(plan_launch('  %command%  ',B,'remove')['options'],'  %command%  ')
