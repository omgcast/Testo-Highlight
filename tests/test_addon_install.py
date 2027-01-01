from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from addon_install import InstallerError, addon_parent, install_for_client, _identity as actual_identity
from delivery import ADDON, addon_files, VERSION

class ClientInstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Игры" / "_midnight_"
        self.root.mkdir(parents=True)
        self.exe = self.root / "WoW 12.0.7 - Firestorm.exe"
        self.exe.write_bytes(b"test placeholder; never executed")
        self.game = patch("addon_install._identity", return_value="12.0.7.68974").start()
        self.addCleanup(patch.stopall)
        self.parent = self.root / "Interface" / "AddOns"

    def test_correct_client_branch_and_create_missing_directories(self):
        (self.root.parent / "_retail_").mkdir()
        result=install_for_client(self.exe)
        self.assertEqual((result.path,result.state), (self.parent/ADDON,"installed"))
        for name,data in addon_files().items():
            self.assertEqual((result.path/name).read_bytes(),data)
        self.assertFalse((self.root.parent / "_retail_" / "Interface").exists())
        self.assertEqual(install_for_client(self.exe).state,"current")

    def test_real_wrong_executable_rejected_without_directories(self):
        self.game.side_effect=InstallerError("not_wow")
        with self.assertRaisesRegex(InstallerError,"not_wow"):
            install_for_client(self.exe)
        self.assertFalse(self.parent.exists())

    def test_windows_product_metadata_does_not_trust_filename(self):
        import sys
        # A renamed ordinary Windows binary must not pass the real PE check.
        with patch("addon_install._identity", wraps=actual_identity):
            with self.assertRaisesRegex(InstallerError,"not_wow"):
                addon_parent(Path(sys.executable).resolve())

    def test_wrong_patch_and_relative_and_launcher_inputs(self):
        self.game.return_value="12.0.5.100"
        with self.assertRaisesRegex(InstallerError,"unsupported_client"):
            addon_parent(self.exe)
        for name in ("WoW.exe",self.root/"missing.exe",self.root/"file.txt"):
            with self.assertRaisesRegex(InstallerError,"not_wow"):
                addon_parent(name)
        self.assertFalse(self.parent.exists())

    def test_stock_upgrade_preserves_other_addons_settings_custom_buffs(self):
        item=install_for_client(self.exe).path
        toc=item/(ADDON+".toc")
        toc.write_bytes(toc.read_bytes().replace(VERSION.encode(),b"3.0.4"))
        (item/"Buffs.lua").write_bytes(b"-- user buff IDs")
        (item/"notes.txt").write_text("mine")
        other=self.parent/"AnotherAddOn"; other.mkdir(); (other/"Other.lua").write_text("keep")
        wtf=self.root/"WTF"; wtf.mkdir(); (wtf/"config.wtf").write_text("keep")
        self.assertEqual(install_for_client(self.exe).state,"updated")
        self.assertEqual((item/"Buffs.lua").read_bytes(),b"-- user buff IDs")
        self.assertEqual((item/"notes.txt").read_text(),"mine")
        self.assertEqual((other/"Other.lua").read_text(),"keep")
        self.assertEqual((wtf/"config.wtf").read_text(),"keep")
        self.assertTrue(VERSION.encode() in toc.read_bytes())

    def test_custom_and_incomplete_copies_untouched(self):
        item=install_for_client(self.exe).path
        lua=item/(ADDON+".lua"); lua.write_bytes(b"-- customized by user")
        with self.assertRaisesRegex(InstallerError,"custom_addon"):
            install_for_client(self.exe)
        self.assertEqual(lua.read_bytes(),b"-- customized by user")
        lua.unlink()
        with self.assertRaisesRegex(InstallerError,"custom_addon"):
            install_for_client(self.exe)
        self.assertFalse(lua.exists())

    def test_rollback_after_later_write_failure(self):
        root=install_for_client(self.exe).path
        toc=root/(ADDON+".toc")
        original=toc.read_bytes().replace(VERSION.encode(),b"3.0.5")
        toc.write_bytes(original)
        (root/"Buffs.lua").unlink()
        with patch.object(Path,"rename",side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                install_for_client(self.exe)
        self.assertEqual(toc.read_bytes(),original)
        self.assertFalse((root/"Buffs.lua").exists())

    def test_refuses_junction(self):
        import subprocess
        outside=self.root.parent/"outside"; outside.mkdir()
        result=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(self.root/"Interface"),str(outside)],
                              capture_output=True)
        if result.returncode:
            self.skipTest("Cannot create a junction on this volume")
        with self.assertRaisesRegex(InstallerError,"redirected_path"):
            install_for_client(self.exe)
        self.assertEqual(list(outside.iterdir()),[])

    def make_app(self):
        from main import App
        import tkinter
        home=self.root.parent/"Application"
        home.mkdir(exist_ok=True)
        top=tkinter.Tk()
        top.withdraw()
        app=App(top,data_home=home,poll=False)
        self.addCleanup(app.close)
        return app

    def test_gui_selector_in_profiles_cancel_is_silent_and_install_logged(self):
        from tkinter import filedialog,messagebox
        a=self.make_app()
        self.assertIs(a.view.install_button.master.master,a.view.profile_panel)
        self.assertIs(a.names.master.master,a.view.profile_panel)
        self.assertIsNot(a.log.master,a.view.profile_panel)
        self.assertEqual(a.client_state,"none")
        with patch.object(filedialog,"askopenfilename",return_value=""):
            previous=list(a.history)
            a.view.install_button.invoke()
            self.assertEqual((a.client_exe,a.history),("",previous))
        with (patch.object(filedialog,"askopenfilename",return_value=str(self.exe)),
              patch.object(messagebox,"showinfo",side_effect=AssertionError("unexpected popup"))):
            a.view.install_button.invoke()
        self.assertEqual(a.view.client_path.get(),str(self.exe))
        self.assertEqual(a.view.client_status.get(),"AddOn installed")
        self.assertTrue(any(str(self.parent/ADDON) in msg for msg in a.history))
        self.assertTrue((self.parent/ADDON/(ADDON+".toc")).is_file())
        self.assertNotIn(str(self.exe),str(a.library.names))
        again=self.make_app()
        self.assertEqual((again.client_exe,again.client_state),(str(self.exe),"saved"))

    def test_gui_selection_survives_validation_error_language_and_profile_change(self):
        from tkinter import filedialog,messagebox
        a=self.make_app()
        with patch.object(filedialog,"askopenfilename",return_value=str(self.exe)):
            a.view.install_button.invoke()
            a.view.install_button.invoke()
        self.assertEqual(a.view.client_status.get(),"AddOn up to date")
        before=(a.data_home/"client.local.json").read_bytes()
        with (patch.object(filedialog,"askopenfilename",return_value=str(self.root/"invalid.exe")),
              patch.object(messagebox,"showerror") as error):
            a.view.install_button.invoke()
            error.assert_called_once()
        self.assertIn("Not a WoW client",a.history[-1])
        a.view.language.invoke()
        a.library.save("Example",dict(a.snapshot(),maximum="12345"))
        a.profile.set("Example")
        a.load_profile()
        self.assertEqual((a.view.client_path.get(),a.view.client_status.get()),(str(self.exe),"Аддон актуален"))
        self.assertEqual((a.data_home/"client.local.json").read_bytes(),before)

    def test_local_selection_malformed_is_not_used_and_save_failure_reported(self):
        from addon_install import load_client_choice
        from tkinter import filedialog
        import json
        a=self.make_app()
        slot=a.data_home/"client.local.json"
        for contents in ("broken",json.dumps(dict(executable="relative.exe")),
                         json.dumps(dict(executable=r"\\\\untrusted\\share\\client.exe"))):
            slot.write_text(contents,encoding="utf8")
            self.assertEqual(load_client_choice(a.data_home),"")
        with (patch.object(filedialog,"askopenfilename",return_value=str(self.exe)),
              patch("addon_install.save_client_choice",side_effect=PermissionError)):
            a.view.install_button.invoke()
        self.assertEqual(a.client_state,"installed")
        self.assertTrue(any("this session" in line for line in a.history))
