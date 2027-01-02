"""User-facing settings and legacy profile regression, isolated from game input."""
import tempfile
import unittest
import tkinter as tk
from pathlib import Path
from unittest.mock import Mock, patch

import main
import profiles
from interrupts import ControlSettings


class SettingsUi(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=tk.Tk()
        self.root.withdraw()
        self.app=main.App(self.root,data_home=Path(directory.name),poll=False)
        self.addCleanup(self.app.close)

    def test_legacy_round_trip_unchanged(self):
        a=self.app
        self.assertEqual(a.snapshot(),profiles.DEFAULT)
        config=dict(profiles.DEFAULT,maximum=82080,rows=[["F","50","","","!D25771"]])
        a.library.save_copy("Paladin",config)
        a.profile.set("Paladin")
        a.load_profile()
        self.assertEqual(a.snapshot(),config)
        self.assertEqual(profiles.buff_ids([config]),[25771])
        self.assertEqual(a.view.mode("!D25771"),("!D","25771"))
        self.assertIn("Debuff absent",a.view.summary(a.rows[0]))

    def test_new_settings_save_and_reload(self):
        a=self.app
        config=dict(profiles.DEFAULT,maximum=82080,
                    controls={"kick":[["G"]],"stun":[["F"]],"aoe":[["X"],["Y"]]},
                    control_timing=ControlSettings.from_config({
                        "enabled":True,"minimum":.5,"maximum":.9,
                        "priority":["aoe","kick","stun"],"single_action":True}).to_config())
        a.library.save_copy("Control",config)
        a.profile.set("Control")
        a.load_profile()
        self.assertEqual(a.snapshot(),config)
        self.root.update_idletasks()
        fields=a.view.cast_widgets
        self.assertEqual(set(fields),{"enabled","minimum","maximum","margin","mode","priority","single_action","aoe","validate"})
        self.assertTrue(fields["minimum"].winfo_manager())
        self.assertTrue(fields["aoe"].winfo_manager())
        self.assertEqual(a.snapshot(),config)
        # Edit through controller-owned controls, survive language redraw and then save.
        a.timing_fields["minimum"].set("0,6")
        a.timing_fields["maximum"].set("1,1")
        a.aoe_text.set("X, Y, Z")
        a.appearance(None)
        self.assertEqual(a.snapshot()["control_timing"]["minimum"],.6)
        self.assertEqual(a.snapshot()["control_timing"]["maximum"],1.1)
        self.assertEqual(a.snapshot()["controls"]["aoe"],[["X"],["Y"],["Z"]])
        config=a.snapshot()
        a.save_profile()
        a.load_profile()
        self.assertEqual(a.snapshot(),config)
        self.assertEqual(a.library.names["Control"],config)

    def test_duplicate_area_binding_rejected(self):
        a=self.app
        cfg=dict(profiles.DEFAULT,controls={"kick":[["G"]],"stun":[],"aoe":[["G"]]})
        with self.assertRaises(ValueError):
            a.checked(cfg)


    def test_stop_resume_retains_real_cast_guard(self):
        a=self.app
        a.source=Mock(maximum=82080,highlight=Mock(feedback={}))
        a.toggle(False)
        self.assertIsNotNone(a.rules)
        a.rules.serial=123
        a.rules.handled=123
        a.stop()
        self.assertEqual(a.cast_guard,(123,123))
        a.toggle(True)
        self.assertEqual((a.rules.serial,a.rules.handled),(123,123))
        # Dry-run activity must not erase the real-live dispatch history.
        a.rules.serial,a.rules.handled=124,124
        a.stop()
        self.assertEqual(a.cast_guard,(123,123))
        a.toggle(False)
        self.assertEqual((a.rules.serial,a.rules.handled),(123,123))
        a.stop()
        a.maximum.set("82080")
        with patch("main.firestorm.Firestorm",side_effect=RuntimeError("Offline test")):
            a.find()
        self.assertEqual(a.cast_guard,(0,None))
