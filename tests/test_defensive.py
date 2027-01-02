import unittest

import conditions as c


class DefensiveConditions(unittest.TestCase):
    def test_old_rules_unchanged(self):
        self.assertIsNone(c.parse(""))
        self.assertEqual(c.parse("123"), 123)
        self.assertEqual(c.parse("!123"), -123)
        self.assertEqual(c.parse("PROC"), "PROC")
        self.assertEqual(c.parse("S20+PROC"), "S20+PROC")
        self.assertEqual(c.parse("=Example Buff"), c.name_token("example buff"))
        self.assertEqual(c.parse("!=Example Buff"), -c.name_token("example buff"))
        self.assertEqual(c.split_estimate("!123@8"), ("!123", 8))

    def test_separate_aura_kinds(self):
        helpful=c.parse("25771")
        harmful=c.parse("D25771")
        helpful_name=c.parse("=Forbearance")
        harmful_name=c.parse("D=Forbearance")
        self.assertEqual(harmful,c.debuff_token(helpful))
        self.assertEqual(harmful_name,c.debuff_token(helpful_name))
        self.assertEqual(c.parse("!d25771"),-harmful)
        self.assertEqual(c.parse("!d=Forbearance"),-harmful_name)
        self.assertNotEqual(helpful,harmful)
        self.assertNotEqual(helpful_name,harmful_name)
        self.assertTrue(c.is_debuff(-harmful))
        self.assertFalse(c.is_debuff(helpful))
        self.assertTrue(c.is_named(harmful_name))
        self.assertFalse(c.is_named(harmful))
        self.assertEqual(c.numeric_id(-harmful),25771)
        self.assertIsNone(c.numeric_id(harmful_name))

    def test_absence_is_fail_closed(self):
        condition=c.parse("!D25771")
        for complete in (None,False):
            self.assertFalse(c.matches(condition,1,set(),complete,None,100))
        self.assertTrue(c.matches(condition,1,{25771},True,None,100))
        self.assertFalse(c.matches(condition,1,{c.parse("D25771")},True,None,100))

    def test_positive_presence_needs_exact_harmful_evidence(self):
        condition=c.parse("D=Forbearance")
        self.assertFalse(c.matches(condition,1,{c.name_token("Forbearance")},True,None,100))
        self.assertTrue(c.matches(condition,1,{condition},False,None,100))

    def test_completeness_is_per_kind_and_identifier(self):
        self.assertIs(c.completeness(c.parse("!D25771"),True,True,None,False),None)
        self.assertIs(c.completeness(c.parse("!D=Forbearance"),True,True,None,False),False)
        self.assertIs(c.completeness(c.parse("!25771"),True,False,None,None),True)
        self.assertIs(c.completeness(c.parse("!=Example Buff"),True,False,None,None),False)

    def test_invalid_conditions(self):
        for value in ("D0","!D2147483648","D","D=","!D=","D@1","D=bad@name","!D25771@30","!D=Forbearance@30"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                raw,_=c.split_estimate(value)
                c.parse(raw)


class DefensiveRuleIntegration(unittest.TestCase):
    def test_hp_and_forbearance_absence(self):
        from main import Rules
        r=Rules([["F",70,"","","!D25771"],["G",30,"","","!D25771"]])
        r.observed={"F":(1,0),"G":(1,0)}
        r.complete=True
        r.resources=(0,0,set())
        self.assertIsNone(r.choose(50,100,0))  # Old addon: harmful state unknown
        r.debuff_complete=False
        self.assertIsNone(r.choose(50,100,0))
        r.debuff_complete=True
        self.assertIsNone(r.choose(71,100,0))  # Health above threshold
        self.assertEqual(r.choose(70,100,0),"F")
        r.resources=(0,0,{25771})  # Helpful token is a different aura kind
        self.assertEqual(r.choose(30,100,0),"F")
        r.resources=(0,0,{c.parse("D25771")})
        self.assertIsNone(r.choose(20,100,0))  # Forbearance blocks both actions

    def test_harmful_name_completeness_separate(self):
        from main import Rules
        r=Rules([["F",80,"","","!D=Воздержанность"]])
        r.observed={"F":(1,0)}
        r.names_complete=True
        r.debuff_complete=True
        r.resources=(0,0,set())
        self.assertIsNone(r.choose(50,100,0))  # No harmful names capability
        r.debuff_names_complete=True
        self.assertEqual(r.choose(50,100,0),"F")
        r.resources=(0,0,{c.name_token("Воздержанность",debuff=True)})
        self.assertIsNone(r.choose(50,100,0))

    def test_harmful_presence_combines_hp(self):
        from main import Rules
        r=Rules([["F",50,"","","D25771"]])
        r.observed={"F":(1,0)}
        r.debuff_complete=False
        r.resources=(0,0,{c.parse("D25771")})
        self.assertIsNone(r.choose(51,100,0))
        self.assertEqual(r.choose(50,100,0),"F")

    def test_shared_negative_debuff_not_repeated_while_pending(self):
        from main import Rules
        r=Rules([["F",70,"","","!D25771"],["G",80,"","","!D25771"]])
        r.observed={"F":(1,0),"G":(1,0)}
        r.debuff_complete=True
        r.resources=(0,0,set())
        self.assertEqual(r.choose(40,100,0),"F")
        r.sent("heal","F",(0,0),0)
        self.assertIsNone(r.choose(40,100,0.5))



class StopCommand(unittest.TestCase):
    def setUp(self):
        from unittest.mock import Mock
        from main import Rules
        self.app=Mock()
        self.app.stop_sequence=None
        self.app.rules=Rules([["0",90,"","",""]])
        self.app.stop.side_effect=lambda:setattr(self.app,"rules",None)

    def test_baseline_and_new_stop_only(self):
        from main import App, Rules
        from types import SimpleNamespace
        a=self.app
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=4)))
        self.assertIsNotNone(a.rules)
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=4)))
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=None)))
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=-1)))
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=True)))
        self.assertTrue(App.observe_stop(a,SimpleNamespace(stop_sequence=5)))
        self.assertIsNone(a.rules)
        a.stop.assert_called_once()
        a.rules=Rules([])
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=5)))
        self.assertFalse(App.observe_stop(a,SimpleNamespace(stop_sequence=0))) # addon reload
        self.assertIsNotNone(a.rules)
        self.assertTrue(App.observe_stop(a,SimpleNamespace(stop_sequence=1)))
        self.assertIsNone(a.rules)

    def test_stop_from_fresh_packet_prevents_dispatch(self):
        from main import App
        from unittest.mock import patch
        a=self.app
        a.stop_sequence=0
        a.last=None
        a.dry=False
        a.source.maximum=100
        a.source.sample.return_value=80
        a.dps.get.return_value=False
        a.game.focused.return_value=True
        signal=a.source.highlight
        signal.status="OK"
        signal.cast=(0,0)
        signal.feedback={"0":(1,0)}
        signal.resources=(0,0,set())
        signal.complete=True
        signal.names_complete=True
        signal.stagger=None
        signal.debuff_complete=None
        signal.debuff_names_complete=None
        signal.cast_timing=None
        signal.stop_sequence=1
        signal.sample.return_value=None
        with patch("keys.send_binding") as send:
            App.update_hp(a)
        self.assertIsNone(a.rules)
        send.assert_not_called()

    def test_stop_during_ready_resample_cancels_selected_action(self):
        from main import App
        from unittest.mock import patch
        a=self.app
        a.stop_sequence=0
        a.last=None
        a.last_block=0
        a.dry=False
        a.source.maximum=100
        a.source.sample.return_value=80
        a.dps.get.return_value=False
        a.game.focused.return_value=True
        signal=a.source.highlight
        signal.status="OK"
        signal.cast=(0,0)
        signal.feedback={"0":(1,0)}
        signal.resources=(0,0,set())
        signal.complete=True
        signal.names_complete=True
        signal.stagger=None
        signal.debuff_complete=None
        signal.debuff_names_complete=None
        signal.cast_timing=None
        signal.stop_sequence=0
        def sample(game):
            if signal.sample.call_count>1:
                signal.stop_sequence=1
            return None
        signal.sample.side_effect=sample
        rules=a.rules
        with patch("keys.is_key_down",return_value=False), patch("keys._vk_event") as event:
            App.update_hp(a)
        self.assertIsNone(a.rules)
        event.assert_not_called()
        self.assertFalse(rules.pending)



class DefenceProfileCompatibility(unittest.TestCase):
    def test_export_numeric_harmful_and_legacy_ids(self):
        from profiles import buff_ids
        cfg={"rows":[["F",50,"","","!D25771"],
                     ["G",35,"","","!D25771"],
                     ["H",45,"","","D=Forbearance"],
                     ["J",65,"","","!123@8"],
                     ["K",100,"","","=Example Buff"],
                     ["L",100,"","","S20+PROC"],
                     ["Z",90,"","","D0"]]}
        self.assertEqual(buff_ids([cfg]),[123,25771])
