"""GUI regression tests use a private configuration directory and no game input."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import main
from messages import translate


class DashboardTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings=Path(folder.name)/"profiles"/"Default.json"
        self.enterContext(patch.object(main,"HOME",self.settings.parent.parent))
        self.enterContext(patch("keys.is_key_down",return_value=False))
        self.enterContext(patch("keys.send_binding",side_effect=AssertionError))
        self.root=main.tk.Tk()
        self.root.withdraw()
        # Pin logical (96-DPI) geometry so runner display scaling cannot change row counts.
        self.root.tk.call("tk","scaling",96/72)
        self.app=main.App(self.root)
        self.addCleanup(self.app.close)
        self.assertEqual(self.app.snapshot(),main.DEFAULT)
        self.app.library.save("Working",dict(main.DEFAULT,maximum=82080,rows=[["0","90","","",""]],controls={"kick":[[""]],"stun":[[""]]}))
        self.app.profile.set("Working")
        self.app.load_profile()

    def test_named_profile(self):
        a=self.app
        for text,mode in [("=Shield Block","id"),("!=Блок щитом@8","!")]:
            a.rows[0][4].set(text)
            a.save_profile()
            a.load_profile()
            self.assertEqual(a.snapshot()["rows"][0][4],text)
            self.assertEqual(a.view.mode(text)[0],mode)
            self.assertIn(text.split("=")[1].split("@")[0],a.view.summary(a.rows[0]))

    def test_edit_and_restore(self):
        a=self.app
        for i in range(6):
            a.view.change("add")
            a.rows[-1][0].set(f"F{i+1}")
        a.view.change(-1,1)
        a.view.change("remove",2)
        a.rows[0][1].set("35")
        a.dps.set(False)
        a.rows[0][3].set("3")
        a.profile.set("Соло")
        cfg=a.snapshot()
        a.save_profile()
        a.view.change("remove",0)
        a.profile.set("Другой")
        a.save_profile()
        a.profile.set("Соло")
        a.load_profile()
        self.assertEqual(cfg,a.snapshot())
        self.assertEqual(len(a.view.cells),6)
        self.assertEqual(cfg["rows"][0],["F1","35","","3",""])
        self.assertEqual(main.Library(self.settings.parent.parent).names["Соло"],cfg)

    def test_language_and_theme(self):
        a=self.app
        a.rows[0][1].set("64")
        a.note("Профиль сохранён · Тест")
        self.assertEqual(a.library.theme,"dark")
        self.assertEqual(a.library.lang,"en")
        a.view.language.invoke()
        a.view.language.invoke()
        self.assertIn("Profile saved · Тест",a.log.get("end"))
        for theme in ["dark","pink","light"]:
            a.appearance(theme)
            self.assertEqual(a.rows[0][1].get(),"64")
            self.assertEqual(a.view.language["text"],"RU")
            self.assertIn("Restore",a.info.get())
            self.assertEqual(main.Library(self.settings.parent.parent).theme,theme)
        self.assertEqual(main.Library(self.settings.parent.parent).lang,"en")
        self.assertEqual(translate("ВВОД включён · общий КД 0.8 с","en"),"LIVE · global cooldown 0.8 s")

    def test_invalid_profile_does_not_overwrite(self):
        a=self.app
        a.save_profile()
        original=self.settings.read_bytes()
        a.rows[0][1].set("250")
        a.save_profile()
        self.assertEqual(self.settings.read_bytes(),original)
        a.rows[0][1].set("35")
        a.rows[0][3].set("6")
        a.save_profile()
        self.assertEqual(self.settings.read_bytes(),original)
        a.load_profile()
        self.assertEqual(len(a.rows),1)

    def test_redraw_running(self):
        a=self.app
        a.source=Mock(maximum=82080,highlight=Mock(feedback={}))
        a.toggle(True)
        a.appearance("light")
        self.assertEqual(a.view.cells[0][0]["state"],"disabled")
        self.assertIn("Dry run",a.view.status["text"])
        a.stop()
        self.assertEqual(a.view.cells[0][0]["state"],"normal")

    @patch.object(main.tk.Tk,"winfo_screenheight",return_value=1080)
    def test_control_add_remove(self,_screen_height):
        a=self.app
        for name in ("kick","stun"):
            for _ in range(3):
                a.view.edit_control(name)
            a.view.edit_control(name,1)
        a.controls["kick"][0][0].set("G")
        a.controls["kick"][1][0].set("F6")
        a.controls["stun"][0][0].set("Z")
        self.assertEqual(a.view.lists["stun"].yview(),(0.,1.))
        a.save_profile()
        a.view.edit_control("kick",0)
        a.load_profile()
        self.assertEqual(len(a.controls["kick"]),3)
        self.assertEqual(a.controls["kick"][1][0].get(),"F6")
        self.assertEqual(len(a.controls["stun"][0]),1)

    @patch.object(main.tk.Tk,"winfo_screenheight",return_value=1080)
    def test_four_stuns_fit(self,_screen_height):
        a=self.app
        for i in range(3):
            a.view.edit_control("stun")
        self.root.update_idletasks()
        self.assertEqual(a.view.lists["stun"].yview(),(0.,1.))
        self.assertLess(self.root.winfo_reqheight(),self.root.winfo_screenheight())

    @patch.object(main.tk.Tk,"winfo_screenheight",return_value=768)
    @patch.object(main.tk.Tk,"winfo_screenwidth",return_value=1024)
    def test_four_stuns_scroll_on_small_screen(self,_screen_width,_screen_height):
        a=self.app
        for _ in range(3):
            a.view.edit_control("stun")
        self.root.update_idletasks()
        canvas=a.view.lists["stun"]
        # A shorter viewport can show only a pair of controls at once.
        # Verify the other pair is reachable, not hidden outside the window.
        self.assertLess(self.root.winfo_reqheight(),768)
        self.assertLess(self.root.winfo_reqwidth(),1024)
        self.assertEqual(a.view.bars["stun"].winfo_manager(),"pack")
        combos={}
        for item in canvas.find_all():
            if canvas.type(item)=="window":
                widget=canvas.nametowidget(canvas.itemcget(item,"window"))
                if isinstance(widget,main.dashboard.ttk.Combobox):
                    combos[item]=widget
        self.assertEqual(len(combos),4)

        def visible_controls():
            low,high=canvas.canvasy(0),canvas.canvasy(float(canvas["height"]))
            return {item for item in combos if low<=canvas.bbox(item)[1]
                    and canvas.bbox(item)[3]<=high}

        canvas.yview_moveto(0)
        self.root.update_idletasks()
        first=visible_controls()
        self.assertEqual(canvas.yview()[0],0.)
        self.assertEqual(len(first),2)
        canvas.yview_moveto(1)
        self.root.update_idletasks()
        last=visible_controls()
        self.assertEqual(canvas.yview()[1],1.)
        self.assertEqual(len(last),2)
        self.assertEqual(first|last,set(combos))
        self.assertFalse(first&last)
        canvas.yview_moveto(0)
        self.root.update_idletasks()
        self.assertEqual(visible_controls(),first)

    def test_save_as(self):
        a=self.app
        a.save_profile()
        original=a.library.names["Default"].copy()
        a.rows[0][4].set("327510")
        with patch("main.simpledialog.askstring",return_value="Paladin"):
            a.save_as()
        self.assertEqual(a.profile.get(),"Paladin")
        a.rows[0][4].set("123")
        for name in ("paladin","Default",None,"../bad"):
            with patch("main.simpledialog.askstring",return_value=name):
                a.save_as()
        lib=main.Library(self.settings.parent.parent)
        self.assertEqual(lib.names["Default"],original)
        self.assertEqual(lib.current,"Paladin")
        self.assertEqual(lib.names["Paladin"]["rows"][0][4],"327510")

    def test_editor(self):
        a=self.app
        a.view.editor(a.rows[0])
        top=next(w for w in self.root.winfo_children() if isinstance(w,main.tk.Toplevel))
        combo=top.winfo_children()[0]
        combo.current(1)
        combo.event_generate("<<ComboboxSelected>>")
        self.root.update_idletasks()
        def visit(w):
            yield w
            for child in w.winfo_children():
                yield from visit(child)
        next(w for w in visit(top) if isinstance(w,main.tk.Button) and w["text"]=="Apply").invoke()
        self.assertEqual(a.snapshot()["rows"][0][-1],"PROC")
        self.assertIn("activation",a.view.summary(a.rows[0]))

    def test_log_dedupe(self):
        for i in range(100):
            self.app.explain(1,"PROC OFF")
        self.assertEqual((self.settings.parent.parent/"logs/Testo Highlight.log").read_text(encoding="utf8").count("PROC OFF"),1)
