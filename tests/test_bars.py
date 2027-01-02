import ctypes
import struct
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch
import keys
import highlight
from main import Rules

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


@unittest.skipUnless(LuaRuntime, "Lua fixture requires lupa")
class BarTests(unittest.TestCase):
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
            UnitCastingInfo=no
            UnitChannelInfo=no
            C_AssistedCombat={GetNextCastSpell=function() return 321 end}
            GetActionInfo=function() return "spell",321 end
            function GetBindingKey(cmd)
                if cmd == expected then return binding,backup end
                return "SHIFT-R"
            end
            ActionButton1={IsVisible=yes,action=1}
        """)
        self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
        self.g = self.lua.globals()

    def test_status_uses_loaded_manifest_and_never_shows_negative_resource(self):
        self.lua.execute("""
            C_AddOns={GetAddOnMetadata=function(name,key)
                if name=="TestoHighlight" and key=="Version" then return "9.9.9-test" end
            end}
            rows={}; function print(...) table.insert(rows,{...}) end
            TestoHighlightPacket[108]=0; TestoHighlightPacket[109]=1
            SlashCmdList.TESTOHIGHLIGHT("")
        """)
        self.assertIn("9.9.9-test",self.g.rows[1][1])
        self.assertEqual((self.g.rows[2][2],self.g.rows[2][4]),("unavailable",0))

    def packet(self):
        self.g.update()
        data = b"".join(struct.pack("<d8x",self.g.TestoHighlightPacket[i]) for i in range(1,11))
        return highlight.decode(data,"<d",16)

    def test_diagnostic_packet(self):
        self.lua.execute('C_Spell={GetSpellName=function() return "Удар света" end}')
        signal = highlight.Highlight(0,"<d",16,0)
        def read(handle,address,buf,length,count):
            buf.raw = data[address:address+length]
            ctypes.cast(count,ctypes.POINTER(ctypes.c_size_t)).contents.value = length
            return True
        for setup, expected in [
            ("", "Нужна клавиша без модификаторов · Удар света · ID 321 · Панель 1 · слот 1"),
            ("ActionButton1.IsVisible=no", "Проверь стандартные панели и макросы · Удар света · ID 321"),
            ("C_ActionBar={FindSpellActionButtons=function() return {1} end}", "Панель скрыта · Удар света · ID 321 · Панель 1 · слот 1"),
            ("GetCurrentKeyBoardFocus=yes", "Активно поле ввода или чат"),
            ("GetCurrentKeyBoardFocus=no; IsMounted=yes", "Персонаж на транспорте"),
            ("IsMounted=no; UnitAffectingCombat=no", ""),
        ]:
            self.lua.execute(setup)
            self.g.update()
            data = b"".join(struct.pack("<d8x",self.g.TestoHighlightPacket[i]) for i in range(1,200))
            with patch("firestorm.read",read):
                self.assertIsNone(signal.sample(SimpleNamespace(handle=None)))
            self.assertEqual(signal.detail, expected)

    @patch("keys.time.monotonic",side_effect=iter(range(200)))
    @patch("keys.is_key_down",return_value=False)
    @patch("keys.user32.SendInput",return_value=1)
    def test_keys(self,send,down,clock):
        self.lua.execute("MultiBarBottomLeftButton4={IsVisible=yes,action=64}")
        self.g.expected="MULTIACTIONBAR1BUTTON4"
        for name in list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-=")+[f"F{i}" for i in range(1,13)]:
            with self.subTest(name=name):
                self.g.binding=name
                _,state,slot,key,_=self.packet()
                self.assertEqual((state,slot,highlight.KEY_NAMES[key]),(6,16,name))
                Rules([(name,90,"","","")])
                send.reset_mock()
                self.assertTrue(keys.send_binding(name,lambda:True))
                codes=[call.args[1][0].ki for call in send.call_args_list]
                self.assertEqual([k.wVk for k in codes],[keys.VK[name]]*2)
                self.assertTrue(codes[0].wScan)
                self.assertEqual([k.dwFlags for k in codes],[8,10])

    def test_bars_and_secondary(self):
        self.g.binding="CTRL-F"
        self.g.backup="F12"
        for bar, prefix in enumerate(("Action","MultiBarBottomLeft","MultiBarBottomRight",
                                      "MultiBarRight","MultiBarLeft","MultiBar5","MultiBar6","MultiBar7")):
            cmd = f"MULTIACTIONBAR{bar}BUTTON" if bar else "ACTIONBUTTON"
            self.g.expected=cmd+"12"
            self.lua.execute(prefix+"Button12={IsVisible=yes,action=12}")
            self.assertEqual(self.packet()[1:4],(6,12*(bar+1),112))
        self.g.backup="BUTTON4"
        self.assertEqual(self.packet()[1],5)

    def test_visible_glow_wins_over_duplicate(self):
        self.lua.execute("""
            ActionButton1={IsVisible=yes,action=1}
            MultiBarBottomLeftButton4={IsVisible=yes,action=64,AssistedCombatHighlightFrame={IsShown=yes}}
            function GetBindingKey(cmd)
                if cmd=="ACTIONBUTTON1" then return "1" end
                if cmd=="MULTIACTIONBAR1BUTTON4" then return "G" end
            end
            function GetActionInfo(a) return "spell",a==1 and 321 or 456 end
        """)
        self.assertEqual(self.packet()[1:4],(6,16,71))

    def test_native_action_slot_for_replaced_spell(self):
        self.lua.execute("""
            MultiBarBottomLeftButton12={IsVisible=yes,action=72}
            C_ActionBar={FindSpellActionButtons=function() return {72} end}
            function GetActionInfo() return "spell",999 end
        """)
        self.g.binding="F12"
        self.g.expected="MULTIACTIONBAR1BUTTON12"
        self.assertEqual(self.packet()[1:4],(6,24,112))

    def test_target_cast_transition_and_channel(self):
        self.lua.execute("""
            function UnitCastingInfo(unit)
                if unit=="target" then return "Cast",nil,nil,nil,nil,nil,nil,false end
            end
        """)
        def read():
            state=self.packet()[1]
            return divmod(state//16,4)
        serial,kind=read()
        self.assertEqual((serial,kind),(1,1))
        self.assertEqual(read(),(1,1))
        self.lua.execute("UnitCastingInfo=no")
        self.assertEqual(read(),(0,0))
        self.lua.execute("""
            function UnitChannelInfo(unit)
                if unit=="target" then return "Channel",nil,nil,nil,nil,nil,true end
            end
        """)
        self.assertEqual(read(),(2,2))
        self.lua.execute("function issecretvalue(x) return x==true end")
        self.assertEqual(read(),(2,3))
        self.lua.execute("UnitChannelInfo=no")
        self.assertEqual(read(),(0,0))
        self.lua.execute("function UnitCastingInfo(u) if u=='target' then return 'Web Bolt',nil,nil,nil,nil,nil,nil,true end end")
        self.assertEqual(read(),(3,3))

    def test_event_only_cast_and_dps_failure(self):
        self.lua.execute("""
            function CreateFrame()
                return {RegisterEvent=no,RegisterUnitEvent=no,SetScript=function(_,_,f) if not event then event=f else playerEvent=f end end}
            end
            now=1
            function GetTime() return now end
            C_AssistedCombat.GetNextCastSpell=function() error("no dps") end
        """)
        self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
        self.lua.execute("event(nil,'UNIT_SPELLCAST_START')")
        state=self.packet()[1]
        self.assertEqual((state%16,state//16),(9,0))
        for event in ("UNIT_SPELLCAST_INTERRUPTIBLE","UNIT_SPELLCAST_NOT_INTERRUPTIBLE",
                      "PLAYER_TARGET_CHANGED","UNIT_SPELLCAST_EMPOWER_START",
                      "UNIT_SPELLCAST_EMPOWER_STOP"):
            self.lua.execute(f"event(nil,'{event}')")
            self.assertEqual(self.packet()[1]//16,0)
        # The independent DPS API can fail while a real public target cast
        # remains visible; the cast status still comes from the direct query.
        self.lua.execute("""
            function UnitCastingInfo(unit)
                if unit=="target" then return "Actual",nil,nil,500,1500,nil,nil,false end
            end
        """)
        self.assertEqual(divmod(self.packet()[1]//16,4),(1,1))
        self.lua.execute("UnitCastingInfo=no; event(nil,'UNIT_SPELLCAST_STOP')")
        self.assertEqual(self.packet()[1]//16,0)

    def test_feedback_cooldown_range_and_events(self):
        self.lua.execute("""
            frames={}
            function CreateFrame()
               local f={RegisterEvent=no,RegisterUnitEvent=no}
               f.SetScript=function(self,_,fn) self.send=fn end
               table.insert(frames,f)
               return f
            end
            function GetTime() return 3 end
            function GetBindingKey() return "0","CTRL-F8" end
            function IsActionInRange() return false end
            C_Spell={GetSpellCooldown=function() return {duration=0,startTime=0} end}
        """)
        self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
        def read():
            self.g.update()
            packet=self.g.TestoHighlightPacket
            data=b"".join(struct.pack("<d8x",packet[i]) for i in range(1,175))
            self.assertIsNone(highlight.feedback_rows(data,"<d",16,packet[4]+1))
            return highlight.feedback_rows(data,"<d",16,packet[4])
        self.assertEqual(read(),{"0":(5,0),"CTRL+F8":(5,0)})
        self.lua.execute("""
            function IsActionInRange() return true end
            frames[2]:send('UNIT_SPELLCAST_FAILED','player','abc',321)
        """)
        self.assertEqual(read()["0"],(1,2))
        self.lua.execute("""
            frames[2]:send('UNIT_SPELLCAST_SUCCEEDED','player','abc',321)
            C_Spell.GetSpellCooldown=function() return {startTime=2,duration=15} end
        """)
        self.assertEqual(read()["0"],(2,5))
        self.lua.execute("function issecretvalue(v) return v==15 end")
        self.assertEqual(read()["0"],(0,5))
        self.lua.execute("C_Spell.GetSpellCooldown=function() return {isActive=true,duration=15} end")
        self.assertEqual(read()["0"],(2,5))
        self.lua.execute("C_Spell.GetSpellCooldown=function() return {isActive=false,duration=15} end")
        self.assertEqual(read()["0"],(1,5))

    def test_localized_names(self):
        self.lua.execute("""
            C_UnitAuras={GetAuraDataByIndex=function(u,i)
                if i==1 then return {spellId=132404,name="Shield Block"} end
                if i==2 then return {name="БЛОК ЩИТОМ"} end
                if i==3 then return {spellId=190456} end
            end}
            C_Spell={GetSpellName=function(id) if id==190456 then return "Ignore Pain" end end}
        """)
        self.g.update()
        pkt=self.g.TestoHighlightPacket
        data=b"".join(struct.pack("<d8x",pkt[i]) for i in range(1,175))
        self.assertEqual(pkt[11]%1000000,300032)
        self.assertFalse(highlight.extra_state(data,"<d",16)[0])
        for condition,choice in [("=shield   block","F"),("=Блок щитом","F"),
                                 ("=Ignore Pain","F"),("=Block",None),
                                 ("!=Shield Block@8",None),("!=Other","F")]:
            r=Rules([["F",100,"","",condition]])
            r.resources=highlight.resources(data,"<d",16)
            self.assertIn(132404,r.resources[2])
            r.names_complete=True
            r.observed={"F":(9,0)}
            self.assertEqual(r.choose(90,100,1),choice,condition)

    def test_named_hidden_and_legacy(self):
        self.lua.execute("""
            C_UnitAuras={GetAuraDataByIndex=function(u,i)
                if i==1 then return {spellId=11,name="Hidden"} end end}
            function issecretvalue(v) return v=="Hidden" end
        """)
        self.g.update()
        self.assertEqual(self.g.TestoHighlightPacket[11]%1000000,300031)
        r=Rules([["F",100,"","","!=Hidden@8"]])
        r.observed={"F":(9,0)}
        r.complete=True
        self.assertIsNone(r.choose(90,100,1))
        r.names_complete=False
        r.observe(1,r.observed,(0,0),print)
        self.assertEqual(r.choose(90,100,1),"F")
        r.observe(2,{"F":(9,3)},(0,0),print)
        self.assertIsNone(r.choose(90,100,9))
        self.assertEqual(r.choose(90,100,10),"F")

    def test_public_resources(self):
        self.lua.execute("""
        function UnitPower(u,id) return id==0 and 450 or 3 end
        function UnitPowerMax() return 1000 end
        C_UnitAuras={GetAuraDataByIndex=function(u,i) if i<=2 then return {spellId=100+i} end end}
        function issecretvalue(v) return v==101 end
        """)
        self.g.update()
        data=b"".join(struct.pack("<d8x",self.g.TestoHighlightPacket[i]) for i in range(1,175))
        self.assertEqual(highlight.resources(data,"<d",16),(45,3,{102}))

    def test_charge_and_resource_gate(self):
        self.lua.execute("""
            function GetBindingKey() return "G" end
            C_Spell={GetSpellCooldown=function() return {isActive=false} end,
                     GetSpellCharges=function() return {currentCharges=charges} end,
                     IsSpellUsable=function() return usable end}
        """)
        for charges,usable,flags in [(0,True,2),(1,True,1),(1,False,0)]:
            self.g.charges,self.g.usable=charges,usable
            self.g.update()
            self.assertEqual((int(self.g.TestoHighlightPacket[12])>>20)&7,flags)

    def test_profile_direct_and_expiry(self):
        self.lua.execute("TestoHighlightBuffIDs={912345,45678}")
        self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
        self.lua.execute("""
            function GetBindingKey() return "F" end
            function UnitPower(u,id) return 2 end
            C_Spell={GetSpellCooldown=function() return {isActive=false} end}
            C_UnitAuras={
                GetAuraDataByIndex=function() return nil end,
                GetPlayerAuraBySpellID=function(id)
                    if active and id==912345 then return {isHelpful=true,spellId=id} end
                end}
        """)
        rule=Rules([["F",80,"","",912345]])
        for active in [False,True,False]:
            self.g.active=active
            self.g.update()
            pkt=self.g.TestoHighlightPacket
            data=b"".join(struct.pack("<d8x",pkt[i]) for i in range(1,175))
            rule.observed=highlight.feedback_rows(data,"<d",16,pkt[4])
            rule.resources=highlight.resources(data,"<d",16)
            self.assertEqual(rule.choose(47570,90060,1),"F" if active else None)

    def test_aura_scan_skips_failed_entry_and_compacts(self):
        self.lua.execute("""
            C_UnitAuras={GetAuraDataByIndex=function(u,i)
                if i==1 then error("unavailable") end
                if i<=66 then return {spellId=i==66 and 912345 or 42} end
            end}
        """)
        self.g.update()
        self.assertEqual(self.g.TestoHighlightPacket[111],912345)

    def test_slot_only_aura_no_reload(self):
        self.lua.execute("""
            C_UnitAuras={
                GetAuraSlots=function() return nil,17 end,
                GetAuraDataBySlot=function(unit,slot)
                    if slot==17 then return {spellId=987654} end
                end}
        """)
        self.g.update()
        self.assertEqual(self.g.TestoHighlightPacket[110],987654)

    def test_saved_profiles_to_direct_lookup(self):
        import tempfile
        from profiles import export_buffs
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            path=folder/"Buffs.lua"
            path.write_text("TestoHighlightBuffIDs = {}")
            def profile(*ids):
                return {"rows":[["F","80","","",id] for id in ids]}
            configs=[profile("456","123",""),profile("456","678","bad()")]
            self.assertTrue(export_buffs(folder,configs))
            self.assertFalse(export_buffs(folder,configs[::-1]))
            self.lua.execute(path.read_text())
            self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
            self.lua.execute("""
                C_UnitAuras={GetPlayerAuraBySpellID=function(id)
                    return {spellId=id,isHelpful=true}
                end}
            """)
            def active():
                self.g.update()
                return {self.g.TestoHighlightPacket[i] for i in range(110,174)}-{0}
            self.assertEqual(active(),{123,456,678})
            export_buffs(folder,configs[1:])
            self.lua.execute(path.read_text())
            self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
            self.assertEqual(active(),{456,678})
            export_buffs(folder,[])
            self.lua.execute(path.read_text())
            self.lua.execute(Path("TestoHighlight/TestoHighlight.lua").read_text())
            self.assertEqual(active(),set())

    def test_hidden_aura_low_power_and_proc_rules(self):
        self.lua.execute("""
            function GetBindingKey() return "F" end
            function UnitPower(unit,id) return power end
            C_Spell={IsSpellUsable=function() return usable end,
                GetSpellCooldown=function() return {isActive=cd} end}
            C_SpellActivationOverlay={IsSpellOverlayed=function() return overlay end}
        """)
        for power,usable,cd,overlay,low,proc in [
            (2,True,False,False,True,False),(3,True,False,False,False,False),
            (5,True,False,True,False,True),(2,False,False,True,False,False),
            (2,None,False,False,False,False),(2,True,True,True,False,False),
            (None,True,False,False,False,False)]:
            self.g.power,self.g.usable,self.g.cd,self.g.overlay=power,usable,cd,overlay
            self.g.update()
            pkt=self.g.TestoHighlightPacket
            data=b"".join(struct.pack("<d8x",pkt[i]) for i in range(1,175))
            for h,b,expect in [("<3","",low),("","PROC",proc),("","327510",False)]:
                rule=Rules([["F",80,"",h,b]])
                rule.observed=highlight.feedback_rows(data,"<d",16,pkt[4])
                rule.resources=highlight.resources(data,"<d",16)
                self.assertEqual(rule.decide(66267,90060,1,None,(0,0)),("heal","F") if expect else None)
                self.assertIsNone(rule.decide(81000,90060,1,None,(0,0)))

    def test_stagger_and_partial_auras(self):
        self.lua.execute("""
            function UnitStagger() return amount end
            C_UnitAuras={GetAuraDataByIndex=function(u,i) if i==1 then return {spellId=123} end end}
            function issecretvalue(v) return hidden and (v==123 or v==12345) end
        """)
        self.g.amount=12345
        for hidden,expected in [(False,(True,12345)),(True,(False,None))]:
            self.g.hidden=hidden
            self.g.update()
            pkt=self.g.TestoHighlightPacket
            data=b"".join(struct.pack("<d8x",pkt[i]) for i in range(1,175))
            self.assertEqual(highlight.extra_state(data,"<d",16),expected)
