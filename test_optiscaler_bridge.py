import importlib.util
import pathlib
import unittest
from render_bridge import valid_packet

BASE=pathlib.Path(__file__).parent
P=BASE/'experiments/optiscaler-bridge/instrument.py'
spec=importlib.util.spec_from_file_location('instrument',P)
instrument=importlib.util.module_from_spec(spec);spec.loader.exec_module(instrument)

class OptiScalerBridgeTests(unittest.TestCase):
    def test_instrument_exact_anchor(self):
        src=instrument.INCLUDE+'\n'+instrument.BEFORE
        updated=instrument.instrument(src)
        self.assertIn('DeckBildProbe::Observe',updated)
        self.assertIn('return FFX_API_RETURN_OK;',updated)
        self.assertRaises(ValueError,instrument.instrument,updated)
        self.assertRaises(ValueError,instrument.instrument,src+'\n'+instrument.BEFORE)
        self.assertRaises(ValueError,instrument.instrument,'other upstream')

    def test_dispatch_fields_are_not_display_fields(self):
        packet={'schema':1,'app_id':292030,'unix':100,'frame_id':2,
                'producer':'fsr_dispatch','api':'d3d12','frame_kind':'unknown',
                'render_width':960,'render_height':540,'upscale_width':1600,'upscale_height':900,
                'buffers':{'color':True,'depth':True,'motion':True,'exposure':False,'reactive':True},
                'pointer':123,'unknown':True}
        result=valid_packet(packet,292030,100)
        self.assertEqual(result['upscale_width'],1600)
        self.assertEqual(result['render_width'],960)
        self.assertTrue(result['buffers']['motion'])
        self.assertNotIn('output_width',result)
        self.assertNotIn('pointer',result)
        self.assertEqual(result['frame_kind'],'unknown')
        self.assertIsNone(valid_packet(packet,123,100))
        self.assertIsNone(valid_packet(packet,292030,130))
        self.assertNotIn('upscale_width',valid_packet(dict(packet,upscale_width=100000),292030,100))
