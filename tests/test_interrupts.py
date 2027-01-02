import struct
from pathlib import Path
import unittest

import highlight
from interrupts import CastTiming, ControlSettings

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ControlSettings.from_config(dict(enabled=True, minimum="0,5",
                                                     maximum="0.9", margin=.10))
        self.cast = (17, 1)

    def timing(self, age=.6, remaining=.7, latency=.08, sampled_at=100):
        return CastTiming(*self.cast, age, remaining, sampled_at, latency)

    def test_legacy_profiles_immediate_only_with_verified_cast(self):
        cfg = ControlSettings.from_config()
        self.assertFalse(cfg.enabled)
        self.assertFalse(cfg.allows(100, self.cast))
        self.assertTrue(cfg.allows(100, self.cast, self.timing(age=.01)))
        self.assertFalse(cfg.allows(100,self.cast,self.timing(remaining=.01)))
        self.assertEqual(cfg.groups(2), ("stun", "aoe"))
        self.assertEqual(ControlSettings.from_config(cfg.to_config()), cfg)
        self.assertTrue(cfg.single_action)
        self.assertTrue(ControlSettings.from_config({"single_action":False}).single_action)

    def test_in_window_before_after_and_stale(self):
        self.assertFalse(self.cfg.allows(100, self.cast, self.timing(age=.49)))
        self.assertTrue(self.cfg.allows(100.02, self.cast, self.timing(age=.49)))
        self.assertTrue(self.cfg.allows(100, self.cast, self.timing(age=.90)))
        self.assertFalse(self.cfg.allows(100.02, self.cast, self.timing(age=.90)))
        self.assertFalse(self.cfg.allows(100.26, self.cast, self.timing()))
        self.assertFalse(self.cfg.allows(99, self.cast, self.timing()))

    def test_deadline_latency_and_missing_times(self):
        self.assertFalse(self.cfg.allows(100, self.cast, self.timing(remaining=.17)))
        self.assertTrue(self.cfg.allows(100, self.cast, self.timing(remaining=.19)))
        self.assertFalse(self.cfg.allows(100.05,self.cast,self.timing(remaining=.2)))
        self.assertFalse(self.cfg.allows(100, self.cast, self.timing(remaining=0)))
        self.assertFalse(self.cfg.allows(100, self.cast, None))
        self.assertFalse(self.cfg.allows(100, (18,1), self.timing()))
        self.assertFalse(self.cfg.allows(100, (0,0), self.timing()))
        self.assertTrue(self.cfg.allows(100,self.cast,self.timing(latency=None)))

    def test_priority_and_known_interruptible_only(self):
        cfg = ControlSettings.from_config(dict(priority=["aoe","stun","kick"]))
        self.assertEqual(cfg.groups(1), ("aoe", "stun", "kick"))
        self.assertEqual(cfg.groups(2), ("aoe", "stun"))
        self.assertEqual(cfg.groups(3), ("aoe", "stun"))
        cfg = ControlSettings.from_config(dict(mode="interruptible"))
        self.assertEqual(cfg.groups(1), ("kick", "stun", "aoe"))
        for kind in (0,2,3):
            self.assertEqual(cfg.groups(kind), ())
            self.assertFalse(cfg.allows(100,(17,kind)))

    def test_invalid_config(self):
        for invalid in (
            dict(minimum=.9,maximum=.5),dict(minimum=-1),dict(maximum=61),
            dict(minimum="nan"),dict(maximum="inf"),dict(margin=6),dict(margin=-1),
            dict(mode="invalid"),dict(enabled="false"),dict(single_action=1),
            dict(priority=["kick","kick"]),dict(priority=["missing"]),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ControlSettings.from_config(invalid)


import ctypes
from types import SimpleNamespace
from unittest.mock import patch
from main import Rules


class RuleIntegrationTests(unittest.TestCase):
    def test_timed_priority_ready_range_and_single_dispatch(self):
        r=Rules([],{"kick":[["K"]],"stun":[["S"]],"aoe":[["A"]]},
                dict(enabled=True, minimum=.5, maximum=3, margin=.1,
                     priority=["aoe","kick","stun"]))
        r.observed={"A":(5,0),"K":(3,0),"S":(1,0)}
        cast=(1,1)
        self.assertIsNone(r.decide(100,100,100,None,cast))
        r.cast_timing=CastTiming(*cast,.4,2,100)
        self.assertIsNone(r.decide(100,100,100,None,cast))
        r.cast_timing=CastTiming(*cast,.6,2,100.2)
        self.assertEqual(r.decide(100,100,100.2,None,cast),("stun","S"))
        r.sent("stun","S",cast,100.2)
        r.observed["K"]=(1,0)
        r.observed["A"]=(1,0)
        r.cast_timing=CastTiming(*cast,1.3,1.3,100.9)
        self.assertIsNone(r.decide(100,100,100.9,None,cast))
        new=(2,1)
        r.cast_timing=CastTiming(*new,.6,2,101.1)
        self.assertEqual(r.decide(100,100,101.1,None,new),("aoe","A"))
        self.assertIsNone(r.decide(100,100,101.1,None,(0,0)))

    def test_strict_filter_with_hidden_or_locked_cast(self):
        r=Rules([],{"kick":[["K"]],"stun":[["S"]],"aoe":[["A"]]},
                dict(mode="interruptible"))
        r.observed={"A":(1,0),"K":(1,0),"S":(1,0)}
        for serial,kind in ((1,2),(2,3),(3,0)):
            r.cast_timing=CastTiming(serial,kind,.2,2,serial)
            self.assertIsNone(r.decide(100,100,serial,None,(serial,kind)))
        r.cast_timing=CastTiming(4,1,.2,2,4)
        self.assertEqual(r.decide(100,100,4,None,(4,1)),("kick","K"))



    def test_legacy_false_setting_never_repeats_confirmed_or_failed_dispatch(self):
        for response in ("confirmed", "rejected", "missing"):
            with self.subTest(response=response):
                r=Rules([],{"kick":[["K"]],"stun":[["S"]],"aoe":[["A"]]},
                        {"single_action":False})
                cast=(42,1)
                r.observed={"K":(1,0),"S":(1,0),"A":(1,0)}
                r.cast_timing=CastTiming(*cast,.1,3,10)
                self.assertEqual(r.decide(100,100,10,None,cast),("kick","K"))
                r.sent("kick","K",cast,10)
                feedback={"K":(2,3) if response=="confirmed" else
                          (1,2) if response=="rejected" else (1,0),
                          "S":(1,0),"A":(1,0)}
                for now in (10.1,10.6,10.9,11.1):
                    r.observe(now,feedback,cast,lambda message:None)
                    r.cast_timing=CastTiming(*cast,.2,2,now)
                    self.assertIsNone(r.decide(100,100,now,None,cast))
                # A brief unavailable observation does not reset a dispatch.
                r.cast_timing=None
                self.assertIsNone(r.decide(100,100,11.2,None,(0,0)))
                r.cast_timing=CastTiming(*cast,.2,2,11.3)
                self.assertIsNone(r.decide(100,100,11.3,None,cast))
                new=(43,1)
                r.observed["K"]=(2,0)
                r.cast_timing=CastTiming(*new,.2,2,12)
                self.assertEqual(r.decide(100,100,12,None,new),("stun","S"))

    def test_missing_expired_and_replayed_casts_are_not_actionable(self):
        r=Rules([],{"kick":[["K"]],"stun":[["S"]]})
        r.observed={"K":(1,0),"S":(1,0)}
        cast=(100,1)
        for timing in (None, CastTiming(*cast,.8,0,5),
                       CastTiming(*cast,.1,1,4.5),
                       CastTiming(99,1,.1,2,5)):
            r.cast_timing=timing
            self.assertIsNone(r.decide(100,100,5,None,cast))
        r.cast_timing=CastTiming(*cast,.1,2,5)
        self.assertEqual(r.decide(100,100,5,None,cast),("kick","K"))
        r.sent("kick","K",cast,5,simulate=True)
        newer=(101,1)
        r.cast_timing=CastTiming(*newer,.1,2,6)
        self.assertEqual(r.decide(100,100,6,None,newer),("kick","K"))
        r.sent("kick","K",newer,6,simulate=True)
        r.cast_timing=CastTiming(*cast,.1,2,7.2)
        self.assertIsNone(r.decide(100,100,7.2,None,cast))
        self.assertEqual(r.serial,101)

    def test_serial_wrap_accepts_genuine_new_cast(self):
        r=Rules([],{"kick":[["K"]]})
        r.observed={"K":(1,0)}
        for serial,now in ((1000000,5),(1,7)):
            cast=(serial,1)
            r.cast_timing=CastTiming(*cast,.1,2,now)
            self.assertEqual(r.decide(100,100,now,None,cast),("kick","K"))
            r.sent("kick","K",cast,now,simulate=True)



def extension(age=601,remaining=351,latency=61,seq=2,flags=3,tick=41,tokens=()):
    tokens = list(tokens)
    values = [highlight.EXTENSION_MARKER,age,remaining,latency,seq,flags]
    values += tokens + [0]*(64-len(tokens)) + [tick]
    return b"".join(struct.pack("<d8x",v) for v in values)


class ProtocolTests(unittest.TestCase):
    def test_extension_data_and_bounds(self):
        typed = {highlight.DEBUFF_ID_BASE+25771,highlight.DEBUFF_NAME_BASE+123}
        data = extension(tokens=typed)
        timing,seq,ids,names,tokens = highlight.decode_extension(data,"<d",16,41,(7,1),100)
        self.assertEqual(timing,CastTiming(7,1,.6,.35,100,.06))
        self.assertEqual((seq,ids,names,tokens),(2,True,True,typed))
        old_timing,*_ = highlight.decode_extension(extension(age=0)," <d".strip(),16,41,(7,1),100)
        self.assertIsNone(old_timing)
        self.assertIsNone(highlight.decode_extension(data,"<d",16,42,(7,1),100))
        self.assertIsNone(highlight.decode_extension(data[:80],"<d",16,41,(7,1),100))
        for invalid in (extension(flags=4),extension(tokens=[25771]),extension(age=999999)):
            self.assertIsNone(highlight.decode_extension(invalid,"<d",16,41,(7,1),100))


    def test_highlight_reads_validated_extension_and_resets_stale(self):
        signal=highlight.Highlight(0,"<d",16,0)

        def packet(tick,extension_tick):
            fields=[*highlight.START,tick,16*(7*4+1)+3,0,0,0,tick,highlight.END]
            fields += [300032]+[0]*162+[tick]+[0]*25
            body=b"".join(struct.pack("<d8x",v) for v in fields)
            return body+extension(tick=extension_tick,
                                  tokens=[highlight.DEBUFF_ID_BASE+25771])

        def read_packet(data):
            def read(handle,address,buffer,length,count):
                segment=data[address:address+length]
                buffer.raw=segment
                ctypes.cast(count,ctypes.POINTER(ctypes.c_size_t)).contents.value=len(segment)
                return len(segment)==length
            with patch("firestorm.read", read), patch("highlight.time.monotonic",return_value=100):
                signal.sample(SimpleNamespace(handle=None))

        read_packet(packet(41,41))
        self.assertEqual(signal.cast,(7,1))
        self.assertEqual(signal.cast_timing,CastTiming(7,1,.6,.35,100,.06))
        self.assertEqual(signal.stop_sequence,2)
        self.assertTrue(signal.debuff_complete and signal.debuff_names_complete)
        self.assertIn(highlight.DEBUFF_ID_BASE+25771,signal.resources[2])
        read_packet(packet(42,41))
        self.assertIsNone(signal.cast_timing)
        self.assertIsNone(signal.stop_sequence)
        self.assertIsNone(signal.debuff_complete)
        self.assertIsNone(signal.debuff_names_complete)
        self.assertNotIn(highlight.DEBUFF_ID_BASE+25771,signal.resources[2])



@unittest.skipUnless(LuaRuntime, "Lua fixture requires lupa")
class LuaExtensionTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute("""
            function no() return false end
            function yes() return true end
            C_Timer={NewTicker=function(_,fn) update=fn end}
            SlashCmdList={}
            GetCurrentKeyBoardFocus=no
            GameMenuFrame={IsShown=no}
            UnitIsDeadOrGhost=no
            IsMounted=no
            UnitOnTaxi=no
            UnitAffectingCombat=yes
            UnitCanAttack=yes
            UnitChannelInfo=no
            now=10.6
            function GetTime() return now end
            function GetNetStats() return 0,0,50,65 end
            function UnitCastingInfo(unit)
                if unit=="target" then return "Cast",nil,nil,10000,11000,nil,nil,false end
            end
            C_AssistedCombat={GetNextCastSpell=function() return 0 end}
            C_UnitAuras={GetAuraDataByIndex=function(unit,i,filter)
                if filter=="HARMFUL" and i==1 then return {spellId=25771,name="Forbearance",isHarmful=true} end
            end}
        """)
        self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text(encoding="utf-8"))
        self.g=self.lua.globals()

    def read(self):
        self.g.update()
        p=self.g.TestoHighlightPacket
        cast=divmod(int(p[5])//16,4)
        data=b"".join(struct.pack("<d8x",p[i]) for i in range(200,271))
        return highlight.decode_extension(data,"<d",16,int(p[4]),cast,100)

    def test_public_cast_latency_stop_and_harmful(self):
        timing,seq,ids,names,tokens=self.read()
        self.assertAlmostEqual(timing.age,.6,places=2)
        self.assertAlmostEqual(timing.remaining,.4,places=2)
        self.assertEqual(timing.latency,.065)
        self.assertEqual(seq,0)
        self.assertTrue(ids and names)
        self.assertIn(highlight.DEBUFF_ID_BASE+25771,tokens)
        self.lua.execute('SlashCmdList.TESTOHIGHLIGHT("stop")')
        self.assertEqual(self.read()[1],1)
        self.lua.execute('SlashCmdList.TESTOHIGHLIGHTSTOP("")')
        self.assertEqual(self.read()[1],2)
        self.assertEqual(self.read()[1],2)

    def test_new_public_start_has_new_serial(self):
        before,*_=self.read()
        self.lua.execute("""
            now=11.1
            function UnitCastingInfo(unit)
                if unit=="target" then return "Another",nil,nil,11000,12000,nil,nil,false end
            end
        """)
        after,*_=self.read()
        self.assertNotEqual(before.serial,after.serial)
        self.assertAlmostEqual(after.age,.1,places=2)



    def test_expired_target_gap_and_same_cast_identity(self):
        self.lua.execute('originalCastingInfo=UnitCastingInfo')
        timing,*_=self.read()
        self.assertIsNotNone(timing)
        self.lua.execute('UnitCastingInfo=no')
        self.assertIsNone(self.read()[0])
        self.assertEqual(int(self.g.TestoHighlightPacket[5])//16,0)
        self.lua.execute('UnitCastingInfo=originalCastingInfo; now=10.7')
        again,*_=self.read()
        self.assertEqual(again.serial,timing.serial)
        self.lua.execute('now=11.01')
        self.assertIsNone(self.read()[0])
        self.assertEqual(int(self.g.TestoHighlightPacket[5])//16,0)



    def test_hidden_cast_times_and_debuff_completeness(self):
        self.lua.execute("""
        function issecretvalue(x) return x==10000 or x==25771 end
        """)
        timing,_,ids,names,tokens=self.read()
        self.assertIsNone(timing)
        self.assertFalse(ids)
        self.assertTrue(names)
        self.assertNotIn(highlight.DEBUFF_ID_BASE+25771,tokens)
