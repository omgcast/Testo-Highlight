"""Strict regressions for the 3.0.8 cast-control rework.

All dispatches are synthetic or mocked. GUI uses private temporary profiles,
no polling, and a transparent window so it cannot send input into the game.
"""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch, call
import tkinter as tk

import main
import profiles
from interrupts import CastTiming, ControlSettings


class HardSingleControl(unittest.TestCase):
    def make_rules(self, config=None):
        r=main.Rules([],{"kick":[["K"]],"stun":[["S"]],"aoe":[["A"]]},config)
        r.observed={key:(1,0) for key in "KSA"}
        return r

    def test_no_backup_even_for_legacy_or_explicit_retry_profiles(self):
        for config in (None,{"enabled":False,"single_action":False},
                       {"enabled":True,"minimum":0,"maximum":10,"single_action":False}):
            for observed in ((1,0),(0,2),(2,3)):
                with self.subTest(config=config,observed=observed):
                    r=self.make_rules(config)
                    cast=(15,1)
                    r.cast_timing=CastTiming(*cast,.2,12,100)
                    self.assertEqual(r.decide(100,100,100,None,cast),("kick","K"))
                    r.sent("kick","K",cast,100)
                    # A failed, successful, or missing acknowledgement can't
                    # trigger another control on the same serial.
                    for now in (100.1,100.56,100.71,101.1,102.1):
                        r.observe(now,{"K":observed,"S":(1,0),"A":(1,0)},cast,lambda _:None)
                        r.cast_timing=CastTiming(*cast,now-99.8,112-now,now)
                        self.assertIsNone(r.decide(100,100,now,None,cast))
                    # A kind change within the same serial is not a new cast.
                    locked=(15,2)
                    r.cast_timing=CastTiming(*locked,3,9,103)
                    self.assertIsNone(r.decide(100,100,103,None,locked))
                    new=(16,2)
                    r.cast_timing=CastTiming(*new,.2,9,104)
                    self.assertEqual(r.decide(100,100,104,None,new),("stun","S"))

    def test_unavailable_first_uses_one_alternative_not_two(self):
        r=self.make_rules()
        cast=(4,1)
        r.observed["K"]=(2,0)
        r.cast_timing=CastTiming(*cast,.2,8,0)
        self.assertEqual(r.decide(100,100,0,None,cast),("stun","S"))
        r.sent("stun","S",cast,0)
        r.observed["K"]=(1,0)
        for now in (0.6,1.1,2.1):
            r.observe(now,r.observed,cast,lambda _:None)
            r.cast_timing=CastTiming(*cast,now+.2,8-now,now)
            self.assertIsNone(r.decide(100,100,now,None,cast))

    def test_app_loop_dispatches_at_most_one_binding_per_serial(self):
        a=Mock()
        a.rules=self.make_rules()
        a.stop_sequence=0
        a.last=None
        a.last_block=0
        a.dry=False
        a.source.maximum=100
        a.source.sample.return_value=100
        a.dps.get.return_value=False
        a.game.focused.return_value=True
        signal=a.source.highlight
        signal.status="OK"
        signal.cast=(7,1)
        signal.feedback={"K":(1,0),"S":(1,0),"A":(1,0)}
        signal.resources=(0,0,set())
        signal.complete=True
        signal.names_complete=True
        signal.stagger=None
        signal.debuff_complete=None
        signal.debuff_names_complete=None
        signal.cast_timing=None
        signal.stop_sequence=0
        signal.sample.return_value=None
        with patch("main.time.monotonic") as clock, patch("keys.send_binding",return_value=True) as send:
            for now in (100,100.1,100.56,100.71,101.1):
                clock.return_value=now
                signal.cast_timing=CastTiming(*signal.cast,now-99.8,112-now,now)
                main.App.update_hp(a)
            self.assertEqual([entry.args[0] for entry in send.call_args_list],["K"])
            signal.cast=(8,2)
            clock.return_value=102
            signal.cast_timing=CastTiming(*signal.cast,.2,8,102)
            main.App.update_hp(a)
            self.assertEqual([entry.args[0] for entry in send.call_args_list],["K","S"])


    def test_stale_missing_and_replayed_telemetry_never_rearms_same_cast(self):
        r=self.make_rules()
        self.assertIsNone(r.decide(100,100,100,None,(70,1)))  # old addon
        r.cast_timing=CastTiming(70,1,.2,4,99)
        self.assertIsNone(r.decide(100,100,100,None,(70,1)))  # stale
        r.cast_timing=CastTiming(70,1,.2,4,100)
        self.assertEqual(r.decide(100,100,100,None,(70,1)),("kick","K"))
        r.sent("kick","K",(70,1),100)
        self.assertIsNone(r.decide(100,100,100.7,None,(0,0)))  # packet gap
        r.cast_timing=CastTiming(70,1,1.2,3,101)
        self.assertIsNone(r.decide(100,100,101,None,(70,1)))  # same serial
        r.cast_timing=CastTiming(69,1,.2,4,102)
        self.assertIsNone(r.decide(100,100,102,None,(69,1)))  # old serial replay
        r.cast_timing=CastTiming(71,1,.2,4,103)
        self.assertEqual(r.decide(100,100,103,None,(71,1)),("stun","S"))


class ProfileMigration(unittest.TestCase):
    def test_legacy_profiles_keep_other_fields_and_explicit_retry_becomes_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            lib=profiles.Library(folder)
            old=dict(profiles.DEFAULT, maximum=220000, dps=True,
                     rows=[["F","80","","","!D25771"],["Z","25","","","PROC"]],
                     controls={"kick":[["K"]],"stun":[["G"]],"aoe":[["M"],["N"]]})
            explicit=copy.deepcopy(old)
            explicit["control_timing"]={"enabled":True,"minimum":.6,"maximum":.9,
                                        "margin":.2,"priority":["aoe","kick","stun"],
                                        "mode":"interruptible","single_action":False}
            profiles.write_json(lib.file("Old"),old)
            profiles.write_json(lib.file("Retry"),explicit)
            before=lib.file("Old").read_bytes()
            reopened=profiles.Library(folder)
            self.assertEqual(reopened.names["Old"],old)
            self.assertEqual(reopened.file("Old").read_bytes(),before)
            expected=copy.deepcopy(explicit)
            expected["control_timing"]["single_action"]=True
            self.assertEqual(reopened.names["Retry"],expected)
            self.assertEqual(profiles.read_json(reopened.file("Retry")),expected)
            self.assertTrue(ControlSettings.from_config().single_action)


class VisibleCastFields(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=tk.Tk()
        self.root.withdraw()
        self.root.tk.call("tk","scaling",96/72)
        self.root.attributes("-alpha",0.0)
        self.app=main.App(self.root,data_home=Path(directory.name),poll=False)
        self.addCleanup(self.app.close)
        self.app.library.save_copy("Regression",dict(profiles.DEFAULT,maximum=82080,
            rows=[["F","70","","","!D25771"]],
            controls={"kick":[["K"]],"stun":[["S"]],"aoe":[["A"]]}))
        self.app.profile.set("Regression")
        self.app.load_profile()

    @staticmethod
    def bounds(widget):
        return (widget.winfo_rootx(),widget.winfo_rooty(),
                widget.winfo_rootx()+widget.winfo_width(),
                widget.winfo_rooty()+widget.winfo_height())

    def test_all_cast_fields_and_labels_visible_at_900x1000_en_ru(self):
        a=self.app
        expected={"enabled","minimum","maximum","margin","mode","priority",
                  "single_action","aoe","validate"}
        self.root.geometry("900x1000+0+0")
        self.root.deiconify()
        try:
            for lang in ("en","ru"):
                if a.library.lang!=lang:
                    a.appearance(None)
                self.root.geometry("900x1000+0+0")
                a.view.page_canvas.xview_moveto(0)
                a.view.page_canvas.yview_moveto(0)
                self.root.update_idletasks()
                self.root.update()
                fields=a.view.cast_widgets
                self.assertEqual(set(fields),expected)
                canvas=a.view.page_canvas
                cx,cy,cx2,cy2=self.bounds(canvas)
                observed={}
                rows=set()
                for key,w in fields.items():
                    with self.subTest(lang=lang,key=key):
                        self.assertTrue(w.winfo_ismapped())
                        x,y,x2,y2=self.bounds(w)
                        observed[key]=(x,y,x2,y2)
                        self.assertGreaterEqual(x,cx)
                        self.assertGreaterEqual(y,cy)
                        self.assertLessEqual(x2,cx2)
                        self.assertLessEqual(y2,cy2)
                        self.assertGreater(w.winfo_width(),15)
                        self.assertGreater(w.winfo_height(),15)
                        rows.add(w.master)
                for row in rows:
                    sibling_rects=[]
                    for widget in row.winfo_children():
                        if not widget.winfo_ismapped():
                            continue
                        x,y,x2,y2=self.bounds(widget)
                        self.assertLessEqual(x2,cx2)
                        self.assertLessEqual(y2,cy2)
                        # Labels must show their entire requested text width.
                        if isinstance(widget,tk.Label):
                            self.assertGreaterEqual(widget.winfo_width(),widget.winfo_reqwidth()-1)
                        for other,(ox,oy,ox2,oy2) in sibling_rects:
                            self.assertFalse(x<ox2 and ox<x2 and y<oy2 and oy<y2,
                                (lang,str(widget),str(other),self.bounds(widget),(ox,oy,ox2,oy2)))
                        sibling_rects.append((widget,(x,y,x2,y2)))
                label_texts=[]
                for row in rows:
                    for w in row.winfo_children():
                        if isinstance(w,(tk.Label,tk.Checkbutton)):
                            label_texts.append(str(w.cget("text")).lower())
                for required in (("cast","from","until","margin","type","priority","aoe")
                                 if lang=="en" else ("каст","от","до","запас","тип","приоритет","аое")):
                    self.assertTrue(any(required in text for text in label_texts),(lang,required,label_texts))
                self.assertEqual(str(fields["single_action"]["state"]),"disabled")
                self.assertTrue(a.timing_fields["single_action"].get())
        finally:
            self.root.withdraw()

    def test_widget_edits_survive_redraw_and_profile_reload(self):
        a=self.app
        fields=a.view.cast_widgets
        fields["enabled"].invoke()
        for key,value in (("minimum","0,45"),("maximum","1.2"),("margin","0.16"),("aoe","A, M")):
            fields[key].delete(0,"end")
            fields[key].insert(0,value)
        fields["mode"].current(1)
        fields["mode"].event_generate("<<ComboboxSelected>>")
        fields["priority"].current(4)
        fields["priority"].event_generate("<<ComboboxSelected>>")
        self.root.update_idletasks()
        before=a.snapshot()
        self.assertTrue(before["control_timing"]["enabled"])
        self.assertEqual(before["control_timing"]["minimum"],.45)
        self.assertEqual(before["control_timing"]["maximum"],1.2)
        self.assertEqual(before["control_timing"]["margin"],.16)
        self.assertEqual(before["control_timing"]["mode"],"interruptible")
        self.assertEqual(before["controls"]["aoe"],[["A"],["M"]])
        a.appearance(None)
        self.assertEqual(a.snapshot(),before)
        a.save_profile()
        a.load_profile()
        self.assertEqual(a.snapshot(),before)
