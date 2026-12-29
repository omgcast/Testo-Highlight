import ctypes
from threading import Event
import unittest
from unittest.mock import Mock, call, patch
import firestorm
import main
from firestorm import Health


class TestClientDiscovery(unittest.TestCase):
    def test_client_names(self):
        def enumerate_window(visit, flags):
            visit(1, flags)

        def window_title(hwnd, buffer, length):
            buffer.value = "World of Warcraft"

        def process_path(handle, flags, buffer, length):
            buffer.value = "C:\\Games\\Firestorm\\" + name
            return True

        with patch("firestorm.windows", enumerate_window), patch("firestorm.title", window_title), \
                patch("firestorm.window_pid", return_value=42), patch("firestorm.open_process", return_value=7), \
                patch("firestorm.path_of", process_path), patch("firestorm.close") as close:
            for name in ("WoW.exe", "WOW.EXE", "WoW 12.0.7 - Firestorm.exe"):
                with self.subTest(name=name):
                    game = firestorm.Firestorm()
                    self.assertEqual(game.pid, 42)
                    self.assertEqual(game.folder, r"C:\Games\Firestorm")
                    game.close()
            name = "OtherWoW.exe"
            close.reset_mock()
            with self.assertRaises(RuntimeError):
                firestorm.Firestorm()
            close.assert_called_once_with(7)


class TestScan(unittest.TestCase):
    def setUp(self):
        self.game = firestorm.Firestorm.__new__(firestorm.Firestorm)
        self.game.handle = None
        self.cancel = Event()

    def region(self, handle, pos, out, length):
        if pos >= 8:
            return 0
        region = ctypes.cast(out, ctypes.POINTER(firestorm.Region)).contents
        region.base, region.length = pos, 4
        region.state, region.kind, region.protect = 0x1000, 0x20000, 4
        return length

    @patch("firestorm.highlight.find_packets", return_value=[])
    def test_short_read_does_not_pad_hp_or_bridge_gap(self, packets):
        def read(handle, start, buf, length, count):
            data = b"\xe8\x03" if start == 0 else b"\xe8\x03\x00\x00"
            buf.raw = data
            ctypes.cast(count, ctypes.POINTER(firestorm.size)).contents.value = len(data)
            return True

        with patch("firestorm.query", self.region), patch("firestorm.read", read):
            self.assertEqual(self.game.full_health(1000, self.cancel), [4])
        self.assertEqual(packets.call_args_list,
                         [call(0, b"\xe8\x03"), call(4, b"\xe8\x03\x00\x00")])

    def test_cancel_during_query_discards_earlier_matches(self):
        def query(handle, pos, out, length):
            if pos:
                self.cancel.set()
                return 0
            return self.region(handle, pos, out, length)

        def read(handle, start, buf, length, count):
            buf.raw = b"\xe8\x03\x00\x00"
            ctypes.cast(count, ctypes.POINTER(firestorm.size)).contents.value = 4
            return True

        with patch("firestorm.query", query), patch("firestorm.read", read):
            self.assertEqual(self.game.full_health(1000, self.cancel), [])

    def test_duplicate_addresses_count_once(self):
        self.game.packets = []
        self.game.full_health = Mock(return_value=[400, 992, 1000, 1000])
        self.game.hp = Mock(return_value=1000)
        source = self.game.locate(1000, self.cancel)
        self.assertEqual(source.addresses, (400, 992, 1000))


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

    def test_max_requires_consecutive_confirmations(self):
        for maximum in [82080] * 4 + [82081] + [82080] * 4:
            self.assertIsNone(self.sample([maximum] * 3))
            self.assertEqual(self.source.maximum, 80400)
        self.assertEqual(self.sample([82080] * 3), 82080)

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
        self.assertIsNone(self.sample([75000, 79000, 80400]))
        self.assertIsNone(self.sample([75000, 79000, 80400]))
        self.assertEqual(self.sample([75000, 79000, 80400]), 75000)
        for hp in range(74000, 40000, -1000):
            self.assertEqual(self.sample([hp, hp + 3000, 80400]), hp)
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
