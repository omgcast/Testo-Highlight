from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from delivery import ADDON, CLEAN_BUFFS, addon_files, export_addon, user_data_home


class DistributionTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        self.app = self.base / "Installed"
        self.app.mkdir()
        self.local = self.base / "Local"

    def home(self):
        return user_data_home(self.app, frozen=True, local=self.local)

    def test_new_install_or_invalid_adjacent_profiles_uses_user_folder(self):
        (self.app / "profiles").write_bytes(b"do not change")
        self.assertEqual(self.home(), self.local / "Testo Highlight")
        self.assertTrue((self.home() / "profiles").is_dir())
        self.assertEqual((self.app / "profiles").read_bytes(), b"do not change")

    def test_writable_old_profile_stays_in_place(self):
        profiles = self.app / "profiles"
        profiles.mkdir()
        cfg = profiles / "Default.json"
        cfg.write_bytes(b"{}")
        self.assertEqual(self.home(), self.app)
        self.assertEqual(cfg.read_bytes(), b"{}")
        self.assertFalse(self.local.exists())

    def test_blocked_legacy_storage_falls_back_without_changing_original(self):
        (self.app / "settings.json").write_bytes(b"{}")
        (self.app / "profiles").write_bytes(b"blocked")
        self.assertEqual(self.home(), self.local / "Testo Highlight")
        self.assertEqual((self.app / "settings.json").read_bytes(), b"{}")

    def test_unwritable_user_location_is_not_silently_accepted(self):
        self.local.write_bytes(b"blocked")
        with self.assertRaises(OSError):
            self.home()

    def test_export_only_public_payload_never_overwrites_custom_buffs(self):
        self.assertEqual(set(addon_files()), {"Buffs.lua", ADDON + ".toc", ADDON + ".lua"})
        target = export_addon(self.app)
        buffs = target / "Buffs.lua"
        self.assertEqual(buffs.read_bytes(), CLEAN_BUFFS)
        buffs.write_bytes(b"-- existing customization")
        self.assertEqual(export_addon(self.app), target)
        self.assertEqual(buffs.read_bytes(), b"-- existing customization")

    def test_export_older_install_left_untouched(self):
        target = export_addon(self.app)
        src = target / (ADDON + ".lua")
        src.write_bytes(b"-- other version")
        with self.assertRaises(FileExistsError):
            export_addon(self.app)
        self.assertEqual(src.read_bytes(), b"-- other version")

    def test_offline_diagnosis_never_polls_or_uses_a_live_game(self):
        from launcher import diagnose
        from main import App
        with ExitStack() as scope:
            for method in ("tick", "find", "toggle"):
                scope.enter_context(patch.object(App, method, side_effect=AssertionError))
            scope.enter_context(patch("launcher.user_data_home", return_value=self.local))
            result = diagnose()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["game_connection"], "not tested; no input sent")
        self.assertFalse(any(self.local.rglob("*.json")))


class LatestBuildTests(unittest.TestCase):
    def test_do_not_replace_unknown_exe(self):
        from package_release import EXE, refresh_latest
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / EXE).write_bytes(b"private binary")
            binary = folder / "new.exe"
            binary.write_bytes(b"new build")
            self.assertFalse(refresh_latest(folder, binary, folder))
            self.assertEqual((folder / EXE).read_bytes(), b"private binary")

    def test_refresh_known_output_and_preserve_previous_archive(self):
        import zipfile
        from package_release import EXE, refresh_latest
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            binary = folder / "new.exe"
            binary.write_bytes(b"first build")
            self.assertTrue(refresh_latest(folder, binary, folder))
            archive = folder / "Testo-Highlight-0.1-Win64.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(EXE, b"first build")
            binary.write_bytes(b"second build")
            self.assertTrue(refresh_latest(folder, binary, folder))
            self.assertEqual((folder / EXE).read_bytes(), b"second build")
            with zipfile.ZipFile(archive) as z:
                self.assertEqual(z.read(EXE), b"first build")
