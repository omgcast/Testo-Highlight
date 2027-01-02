import json
import tempfile
import unittest
from pathlib import Path
from main import Rules
from interrupts import CastTiming
from profiles import Library,DEFAULT,write_json


class Combat(unittest.TestCase):
    def setUp(self):
        self.r=Rules([("9",90,"","","")],{"kick":[["G"]],"stun":[["F"]]})
        self.r.observed={key:(1,0) for key in "96GF"}

    def act(self,t,hp=63500,cast=(0,0),suggestion="6"):
        self.r.cast_timing=CastTiming(*cast,.2,2,t) if cast[0] else None
        d=self.r.decide(hp,63500,t,suggestion,cast)
        if d:
            self.r.sent(*d,cast,t,simulate=True)
            return d[0]

    def test_tank_dummy(self):
        self.assertEqual([self.act(i,46457) for i in range(6)],["heal","dps"]*3)

    def test_no_ready(self):
        for flag in (0,2,3,6,7):
            self.r.observed={key:(flag,0) for key in "96GF"}
            self.assertIsNone(self.act(1,10000,(1,1)))
        self.r.observed={}
        self.assertIsNone(self.act(2,10000,(2,1)))

    def test_critical(self):
        self.assertEqual(self.act(0,18000),"heal")
        self.r.observed["9"]=(2,0)
        self.assertEqual(self.act(1,18000),"dps")

    def test_one_action_per_cast(self):
        self.assertEqual(self.act(0),"dps")
        self.assertEqual(self.act(.1,cast=(1,1)),"kick")
        self.assertIsNone(self.act(.3,cast=(1,1)))
        self.r.observed["G"]=(2,0)
        self.assertEqual(self.act(2,cast=(2,1)),"stun")
        self.r.observed["F"]=(2,0)
        self.assertEqual(self.act(4,cast=(3,1)),"dps")
        self.r.observed["G"]=(1,0)
        self.assertEqual(self.act(17,cast=(4,1)),"kick")

    def test_conditions(self):
        self.r=Rules([("9",80,30,3,""),("9",60,"","",123)])
        self.r.observed={"9":(1,0)}
        for m,h,b,expected in [(29,3,set(),None),(30,2,set(),None),(30,3,set(),"9"),
                               (-1,5,set(),None),(0,0,{123},"9"),(80,5,{123},"9")]:
            self.r.resources=m,h,b
            self.assertEqual(self.r.choose(55,100,0),expected)

    def test_conflict(self):
        with self.assertRaises(ValueError):
            Rules([("9",90,"","","")],{"kick":[["9"]]})


class Migration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)

    def test_clean(self):
        lib=Library(self.dir)
        self.assertEqual((lib.theme,lib.lang),("dark","en"))
        self.assertTrue((self.dir/"profiles/Default.json").is_file())
        cfg=dict(DEFAULT,controls={"kick":[["F9"]],"stun":[["Z"]]})
        lib.save("Holy",cfg)
        lib=Library(self.dir)
        self.assertEqual(lib.names["Holy"],cfg)
        self.assertEqual(lib.current,"Holy")
        self.assertFalse(list(self.dir.glob("*.json")))
        with self.assertRaises(ValueError):
            lib.save("../x",cfg)

    def test_migrate_and_reopen(self):
        write_json(self.dir/"settings.json",dict(DEFAULT,maximum=63500))
        write_json(self.dir/"profiles.json",dict(current="Holy",lang="ru",theme="pink",profiles={"Holy":DEFAULT}))
        for i in range(2):
            lib=Library(self.dir)
            self.assertEqual((lib.lang,lib.theme),("ru","pink"))
            self.assertEqual(lib.names["Holy"]["maximum"],"")
            self.assertEqual(lib.names[lib.current]["maximum"],63500)
            self.assertFalse(list(self.dir.glob("*.json")))
            self.assertTrue((self.dir/"profiles/legacy/settings.json").exists())

    def test_old_profile_units(self):
        folder=self.dir/"profiles"
        folder.mkdir()
        old=dict(rows=[["0","82","1200"]],gcd="900",maximum=63500,dps=True,
                 controls={"kick":["G","15"],"stun":["Y","60"]})
        write_json(folder/"Default.json",old)
        for _ in range(2):
            lib=Library(self.dir)
            self.assertEqual(lib.names["Default"],DEFAULT)
            cfg=lib.names["Default backup"]
            self.assertNotIn("gcd",cfg)
            self.assertEqual(cfg["rows"],[["0","82","","",""]])
            self.assertEqual(cfg["controls"]["kick"],[["G"]])
        self.assertEqual(json.loads((folder/"legacy-pre-2.5/Default.json").read_text()),old)


class MultiControl(unittest.TestCase):
    def test_priority_per_cast(self):
        rule=Rules([],{"kick":[["G"],["H"]],"stun":[["F"],["X"]]})
        rule.observed={k:(1,0) for k in "GHFX"}
        for n,kind,key in [(1,1,"G"),(2,1,"H"),(3,3,"F"),(4,2,"X"),(5,1,None),(17,1,"G")]:
            if n==17: rule.observed["G"]=(1,0)
            rule.cast_timing=CastTiming(n,kind,.2,2,n)
            choice=rule.decide(100,100,n,None,(n,kind))
            if key:
                self.assertEqual(choice[1],key)
                rule.sent(*choice,(n,kind),n,simulate=True)
                rule.observed[key]=(2,0)
                self.assertIsNone(rule.decide(100,100,n+.1,None,(n,kind)))
            else:
                self.assertIsNone(choice)

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.r=Rules([("Z",90,"","","")],{"kick":[["0"]],"stun":[["3"],["4"]]})
        self.messages=[]
    def step(self,t,serial,feedback=None):
        cast=(serial,1 if serial else 0)
        self.r.cast_timing=CastTiming(*cast,.2,2,t) if serial else None
        self.r.observe(t,{"0":(1,0),"3":(1,0),"4":(1,0),**(feedback or {})},cast,self.messages.append)
        action=self.r.decide(117920,117920,t,None,cast)
        if action:
            self.r.sent(*action,cast,t)
            return action[1]
    def test_missing_ack_never_retries_same_cast(self):
        self.assertEqual(self.step(0,1),"0")
        self.assertIsNone(self.step(.4,1))
        self.assertIsNone(self.step(.56,1))
        self.assertIsNone(self.step(1.2,1))
        self.assertIsNone(self.step(2,1))
        self.assertEqual(self.step(3,2),"0")
        self.assertIn("0",self.r.pending)
    def test_real_cd_and_reset(self):
        self.assertEqual(self.step(0,1),"0")
        self.step(.1,0,{"0":(2,3)})
        self.assertNotIn("0",self.r.pending)
        self.assertEqual(self.step(1,2,{"0":(2,3)}),"3")
        self.assertEqual(self.step(3,3,{"0":(1,3)}),"0")
    def test_failed_and_range(self):
        self.assertEqual(self.step(0,1,{"0":(4,0)}),"3")
        self.step(.1,1,{"3":(0,2)})
        self.assertIsNone(self.step(.3,1,{"0":(4,0),"3":(0,2)}))
        self.assertIsNone(self.step(.8,1,{"0":(4,0),"3":(0,2)}))
        self.assertEqual(self.r.failures["3"],1)
        self.assertEqual(self.step(1,2,{"0":(4,0),"3":(0,2)}),"4")
    def test_target_gone(self):
        self.step(0,1)
        self.assertIsNone(self.step(.7,0))
        self.assertEqual(self.step(1,2),"3")
    def test_late_event(self):
        self.step(0,1)
        self.step(.6,0)
        self.step(.8,0,{"0":(0,3)})
        self.assertNotIn("0",self.r.pending)
    def test_global_waits(self):
        self.assertIsNone(self.step(0,1,{"0":(2,0),"3":(3,0),"4":(3,0)}))
        self.assertEqual(self.step(.05,1,{"0":(2,0),"3":(1,0)}),"3")
    def test_recorded_replay(self):
        self.assertEqual(self.step(100.55,52),"0")
        self.assertIsNone(self.step(101.11,52))
        self.step(102.06,0)
        self.assertEqual(self.step(107.71,53),"0")
        self.step(108.11,0)
        self.assertEqual(self.step(114.38,54),"0")
        self.assertIsNone(self.step(114.47,55))
        self.step(114.68,0)
        self.assertEqual(self.step(122.64,56),"0")
        self.step(124.15,0)
        self.assertEqual(self.step(127.85,57),"3")

    def test_backoff(self):
        for kind in ("heal","dps","kick","stun"):
            r=Rules([])
            r.observed={"G":(1,0)}
            now=0
            for delay in (2,4,8,16,16):
                r.sent(kind,"G",(1,1),now)
                r.observe(now+.71,{"G":(1,0)},(0,0),self.messages.append)
                self.assertFalse(r.ready("G",now+delay-.1))
                now+=delay
                self.assertTrue(r.ready("G",now))

class Conditions(unittest.TestCase):
    def test_absence(self):
        r=Rules([["F",100,"","","!123"]])
        r.observed={"F":(1,0)}
        self.assertIsNone(r.choose(99,100,0))
        r.complete=True
        self.assertEqual(r.choose(99,100,0),"F")
        r.resources=(100,0,{123})
        self.assertIsNone(r.choose(99,100,0))

    def test_stagger(self):
        r=Rules([["F",100,"","","S20+PROC"]])
        r.observed={"F":(25,0)}
        self.assertIsNone(r.choose(100,100,0))
        r.stagger=20
        self.assertEqual(r.choose(100,100,0),"F")
        r.observed={"F":(9,0)}
        self.assertIsNone(r.choose(100,100,0))

    def test_replay_paladin(self):
        r=Rules([["F",80,"","","327510"],["F",80,"","","PROC"],["F",80,"","<3",""]])
        for hp,holy in [(78772,1),(66620,0),(71731,0),(63816,1),(47221,1),(16753,0)]:
            r.observed={"F":(25,0)}
            r.resources=(-1,holy,{404464})
            self.assertEqual(r.choose(hp,103569,0),"F")
            self.assertIn("#2 HP≤80% PROC",r.match)
