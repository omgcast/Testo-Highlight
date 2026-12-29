import unittest
from unittest.mock import Mock, patch
import main
from firestorm import Health


class TestHP(unittest.TestCase):
    def setUp(self):
        self.source = Health((0, 1, 2), 80400)
        self.game = Mock()

    def sample(self, row):
        self.game.hp.side_effect = row.__getitem__
        return self.source.sample(self.game)

    def test_live_sequence(self):
        self.assertEqual(self.sample([80400]*3), 80400)
        self.assertIsNone(self.sample([62524, 80400, 80400]))
        for hp in (71462, 72668, 73874, 75080, 76286, 77492, 78698, 79904, 80400):
            self.assertEqual(self.sample([hp,hp,80400]), hp)

    def test_max_changed(self):
        for _ in range(4):
            self.assertIsNone(self.sample([82080]*3))
        self.assertEqual(self.sample([82080]*3),82080)
        self.assertEqual(self.source.maximum,82080)
        for _ in range(4):
            self.assertIsNone(self.sample([56000,56000,80400]))
        self.assertEqual(self.sample([56000,56000,80400]),56000)
        self.assertEqual(self.source.maximum,80400)

    def test_lost(self):
        with self.assertRaises(RuntimeError):
            self.sample([None,None,None])

    def test_stale(self):
        with self.assertRaises(RuntimeError):
            for _ in range(120):
                self.sample([62000,80000,80400])

    def test_corrupt_bounds(self):
        with self.assertRaises(RuntimeError):
            for _ in range(25):
                self.sample([90000,80000,80400])

    def test_live_combat_desync_does_not_crash(self):
        self.assertEqual(self.sample([80400, 80400, 80400]), 80400)
        # First two identical tear frames pause briefly.
        self.assertIsNone(self.sample([75000, 79000, 80400]))
        self.assertIsNone(self.sample([75000, 79000, 80400]))
        # Sustained valid-range desync returns the conservative lower HP.
        self.assertEqual(self.sample([75000, 79000, 80400]), 75000)
        # Changing values during active tanking keep returning min(first, second) without crashing.
        for hp in range(74000, 40000, -1000):
            self.assertEqual(self.sample([hp, hp + 3000, 80400]), hp)
        # Sync restores normal reading.
        self.assertEqual(self.sample([50000, 50000, 80400]), 50000)

    def test_order(self):
        rules = main.Rules([("7",55,"","",""),("8",80,"","","")])
        rules.observed={"7":(1,0),"8":(1,0)}
        self.assertIsNone(rules.choose(0,80400,0))
        self.assertIsNone(rules.choose(80400,80400,0))
        first = rules.choose(40000,80400,0)
        self.assertEqual(first[0],"7")
        rules.sent("heal",first,(0,0),0)
        self.assertIsNone(rules.decide(40000,80400,.2,None,(0,0)))
        self.assertEqual(rules.choose(40000,80400,.91)[0],"8")

    @patch("keys._vk_event")
    @patch("keys.is_key_down",return_value=False)
    def test_focus(self, down, event):
        self.assertFalse(main.keys.send_binding("7",lambda:False))
        event.assert_not_called()

    def test_empty(self):
        self.assertFalse(main.Rules([("",55,"","","")]).rows)


if __name__ == "__main__":
    unittest.main()
