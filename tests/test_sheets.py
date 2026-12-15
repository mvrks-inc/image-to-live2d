"""Smoke tests for multi-stage hand selection and playback validation."""
import json
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch
from make_motion import make_motion
import check_sheets
from rigpack import score
from check_sheets import PEAKS,sequence,same_art


class TransitionTests(TestCase):
    def test_transparent_margin(self):
        dot=b'\x20\x44\x11\x98'
        blank=bytes(4)
        art=dot+blank
        block=blank*5+art+blank*5
        self.assertEqual(same_art((2,1,art),(4,3,block)),dict(x=1,y=1,width=4,height=3))
        same_art((2,1,art),(2,3,blank*2+art+blank*2))
        for bad in [dot+block[4:],block[:-4]+dot,blank*6+art+blank*4,
                    blank*5+b'\x21'+block[21:],blank*5+b'\x20\x44\x11\x88'+block[24:]]:
            with self.assertRaises(ValueError):
                same_art((2,1,art),(4,3,bad))
        for dims in [(2,1),(1,1),(2,2),(3,1)]:
            with self.assertRaises(ValueError):
                same_art((2,1,art),(*dims,blank*dims[0]*dims[1]))

    def test_signs_ignore_clip_fade(self):
        ids = {"ParamSignL", "ParamSignR", "ParamAngleX"}
        poses = [{"t":t, "ParamSignL":x, "ParamSignR":x, "ParamAngleX":x}
                 for t,x in [(0,0), (.1,8), (.9,8), (1,0)]]
        with patch("make_motion.rig_info", return_value=(ids, {}, set(), set())):
            motion = make_motion(None, {"poses":poses}, None)
        self.assertGreater(motion["Meta"]["FadeOutTime"], 0)
        for curve in motion["Curves"]:
            if curve["Id"]=="ParamAngleX":
                self.assertNotIn("FadeOutTime",curve)
                self.assertNotIn("FadeInTime",curve)
            else:
                self.assertEqual(curve["Segments"][2::3],[2]*3)
                self.assertEqual((curve["FadeInTime"], curve["FadeOutTime"]),(0,0))

    def test_library(self):
        bank=json.loads((Path(check_sheets.__file__).resolve().parents[1]/"assets/hands/poses.json").read_text())
        for tag,peak in PEAKS.items():
            active=["rest"]*{"wave":76,"excited":84,"emphasize":59}[tag]
            grip=[]
            for item in bank["actions"][tag]["shapes"]:
                if "variant" not in item:
                    continue
                self.assertIn(item["variant"],bank["library"])
                for frame in range(item["frame"],item["through"]+1):
                    self.assertEqual(active[frame],"rest")
                    active[frame]=item["variant"]
                if item.get("grip"):
                    grip=[score._grip(i,item["frame"],item["through"],len(active)) for i in range(len(active)+1)]
            self.assertEqual(len(sequence(active,"rest",peak,grip)),5 if tag=="wave" else 3)

    def test_continuous_grip_needs_both_sides_of_each_switch(self):
        grip=[score._grip(i,13,42,60) for i in range(61)]
        for delay in (0,1):
            path=["P" if 13+delay<=i<=42+delay else "N" for i in range(60)]
            self.assertEqual(len(sequence(path,"N","P",grip)),3)
            for missing in (12,13,42,43):
                broken=grip.copy()
                broken[missing]=0
                with self.assertRaises(ValueError):
                    sequence(path,"N","P",broken)
            with self.assertRaises(ValueError):
                sequence(path,"N","P",[round(v) for v in grip])

    def test_abrupt(self):
        for path in ["NPPPN","NSSPPN","NSPPSSN","NSSPPSN","NSSPPS","NSSNNSSN","NSSPPNSSN"]:
            with self.assertRaises(ValueError):
                sequence(path,"N","P")


if __name__=="__main__":
    main()
