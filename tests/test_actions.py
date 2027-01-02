import struct
from unittest import TestCase
from unittest.mock import Mock, patch, call
import highlight
import main


class ActionTests(TestCase):
    @patch("main.random.randint",return_value=15)
    def test_dps_wait_does_not_delay_urgent_actions(self,rand):
        rules=main.Rules([("9",90,"","","")],{"kick":[["G"]]})
        rules.observed={key:(1,0) for key in "796G"}
        rules.sent("dps","7",(0,0),0)
        self.assertIsNone(rules.decide(100,100,.451,"6",(0,0)))
        self.assertEqual(rules.decide(100,100,.466,"6",(0,0)),("dps","6"))
        self.assertEqual(rules.decide(30,100,.451,"6",(0,0)),("heal","9"))
        rules.cast_timing=main.CastTiming(1,1,.2,2,.1)
        self.assertEqual(rules.decide(100,100,.1,"6",(1,1)),("kick","G"))
        rand.assert_called_once_with(0,15)
        self.app.rules=rules
        with patch("main.time.monotonic",return_value=.451):
            self.assertIn(main.App.poll_ms(self.app),(14,15))

    @patch("keys.is_key_down",return_value=False)
    @patch("keys._vk_event")
    def test_hold_bounds(self,event,down):
        for ms in (28,50):
            elapsed=[]
            with patch("keys.random.randint",return_value=ms) as rand, \
                    patch("keys.time.monotonic",side_effect=lambda:sum(elapsed)), \
                    patch("keys.time.sleep",side_effect=elapsed.append):
                self.assertTrue(main.keys.send_binding("7",lambda:True))
                rand.assert_called_once_with(28,50)
                self.assertAlmostEqual(sum(elapsed),ms/1000)
                self.assertLessEqual(max(elapsed),.008)

    @patch("keys._vk_event")
    def test_end_during_hold(self,event):
        def down(vk):
            return vk==main.keys.STOP_VK and event.called
        with patch("keys.is_key_down",side_effect=down):
            main.App.update_hp(self.app)
        self.app.stop.assert_called_once()
        self.assertEqual(event.call_args_list,[call(48),call(48,True)])

    @patch("keys.is_key_down",return_value=False)
    @patch("keys._vk_event")
    def test_focus_lost_during_combo(self,event,down):
        self.assertTrue(main.keys.send_binding("CTRL+7",lambda:True,
            active=lambda:event.call_count<2))
        self.assertEqual(event.call_args_list,[call(17),call(55),call(55,True),call(17,True)])

    def test_marker(self):
        data = b"".join(struct.pack("<d8x",x) for x in
                        (*highlight.START,41,6,7,55,12345,41,highlight.END))
        (found,) = highlight.find_packets(1000, data)
        self.assertEqual(found.address,1000)
        self.assertEqual(highlight.decode(data,"<d",16),(41,6,7,55,12345))
        bad = bytearray(data)
        struct.pack_into("<d",bad,8*16,42)
        self.assertIsNone(highlight.decode(bad,"<d",16))

    def setUp(self):
        self.app = Mock()
        self.app.last = None
        self.app.buff_state={}
        self.app.rules = main.Rules([("0",90,"","","")])
        self.app.dry = False
        self.app.bar = Mock()
        self.app.dps.get.return_value = True
        self.app.source.maximum = 82080
        self.app.source.sample.return_value = 58908
        self.app.source.highlight.sample.return_value = "7"
        self.app.source.highlight.feedback={"0":(1,0),"7":(1,0)}
        self.app.source.highlight.resources=(-1,-1,set())
        self.app.source.highlight.status = "OK"
        self.app.game.focused.return_value = True
        self.app.last_block = 0

    @patch("keys.send_binding",return_value=True)
    def test_zero_heal(self,send):
        main.App.update_hp(self.app)
        self.assertEqual(send.call_args.args[0],"0")

    @patch("keys.send_binding")
    def test_dry(self,send):
        self.app.dry = True
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding",return_value=True)
    def test_rotation(self,send):
        self.app.source.sample.return_value = 82080
        main.App.update_hp(self.app)
        self.assertEqual(send.call_args.args[0],"7")

    @patch("keys.send_binding")
    def test_no_suggestion(self,send):
        self.app.source.sample.return_value = 82080
        self.app.source.highlight.sample.return_value = None
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding")
    def test_no_focus(self,send):
        self.app.game.focused.return_value = False
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding",return_value=False)
    def test_busy(self,send):
        main.App.update_hp(self.app)
        self.assertEqual(self.app.rules.next,0)

    @patch("keys.is_key_down",return_value=False)
    @patch("keys.user32.SendInput",return_value=1)
    def test_zero_windows_events(self,send,down):
        main.App.update_hp(self.app)
        events = [call.args[1][0].ki for call in send.call_args_list]
        self.assertEqual([(e.wScan,e.dwFlags) for e in events],[(11,8),(11,10)])


    @patch("keys.is_key_down",return_value=False)
    @patch("keys.user32.SendInput",return_value=1)
    def test_dps_while_hp_changes(self,send,down):
        self.app.source.sample.side_effect=[81000,81200]
        main.App.update_hp(self.app)
        self.assertEqual(send.call_count,2)

    @patch("keys.is_key_down",return_value=False)
    @patch("keys.user32.SendInput",return_value=1)
    def test_cancel_dps_if_low_hp(self,send,down):
        self.app.source.sample.side_effect=[81000,35000]
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding")
    def test_heal_paused_out_of_combat(self,send):
        self.app.source.highlight.status = "Вне боя"
        self.app.source.highlight.sample.return_value = None
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding",return_value=True)
    def test_heal_allowed_without_hostile_target(self,send):
        self.app.source.highlight.status = "Нет враждебной цели"
        self.app.source.highlight.sample.return_value = None
        main.App.update_hp(self.app)
        self.assertEqual(send.call_args.args[0],"0")

    @patch("keys.send_binding",return_value=True)
    def test_heal_skips_in_game_cd_and_gcd(self,send):
        self.app.source.highlight.feedback = {"0": (2, 0),"7":(1,0)}
        main.App.update_hp(self.app)
        self.assertEqual(send.call_args.args[0],"7")

        send.reset_mock()
        self.app.rules = main.Rules([("0",90,"","","")])
        self.app.source.highlight.feedback = {"0": (3, 0)}
        self.app.source.highlight.sample.return_value = None
        main.App.update_hp(self.app)
        send.assert_not_called()

    @patch("keys.send_binding",return_value=True)
    def test_heal_ignores_target_out_of_range(self,send):
        self.app.source.highlight.feedback = {"0": (5, 0)}
        main.App.update_hp(self.app)
        self.assertEqual(send.call_args.args[0],"0")

    def test_heal_auto_cd_and_talent_reset(self):
        rules = main.Rules([("Z",90,"","","")])
        rules.observed={"Z":(1,0)}
        self.assertEqual(rules.choose(50,100,10),"Z")
        rules.sent("heal","Z",(0,0),10)
        self.assertIsNone(rules.choose(50,100,10.25))
        rules.observe(12,{"Z":(2,3)},(0,0),Mock())
        self.assertIsNone(rules.choose(50,100,12))
        rules.observed={"Z":(1,3)}
        self.assertEqual(rules.choose(50,100,12.5),"Z")

    @patch("keys.is_key_down",return_value=False)
    @patch("keys.user32.SendInput")
    def test_buff_lost_before_send(self,send,down):
        self.app.rules=main.Rules([("0",90,"","","123")])
        signal=self.app.source.highlight
        def sample(game):
            signal.resources=(0,0,{123} if signal.sample.call_count==1 else set())
        signal.sample.side_effect=sample
        main.App.update_hp(self.app)
        send.assert_not_called()
        self.assertTrue(any("123" in c.args[0] for c in self.app.note.call_args_list))

    @patch("keys.send_binding")
    @patch("main.time.monotonic")
    def test_missing_packets_never_send_or_warn_in_background(self,clock,send):
        a=self.app
        a.offline_since=None
        a.source.highlight.feedback=None
        for when,focused in [(1,True),(1.1,True),(5,False),(9,False),(10,True),(10.8,True)]:
            clock.return_value=when
            a.game.focused.return_value=focused
            main.App.update_hp(a)
        warnings=[c for c in a.explain.call_args_list if "/thp" in str(c)]
        self.assertEqual(len(warnings),1)
        send.assert_not_called()
