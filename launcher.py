"""The same entry point is used by Windows Explorer, Diagnostics.cmd and CI."""
import json
from pathlib import Path
import platform
import struct
import sys
import tempfile

from delivery import VERSION, addon_files, check_writable, export_addon, user_data_home


def error_info(exc):
    # Keep usernames, game paths and profile contents out of the sharable report.
    return {"ok": False, "type": type(exc).__name__, "winerror": getattr(exc, "winerror", None),
            "errno": getattr(exc, "errno", None)}


def diagnose():
    results = {}
    def check(name, function):
        try:
            results[name] = {"ok": True, "detail": function()}
        except Exception as exc:
            results[name] = error_info(exc)

    def check_storage():
        home = user_data_home()
        check_writable(home / "profiles")
        return "writable; existing settings not opened"

    def check_gui():
        import tkinter as tk
        from main import App
        from profiles import Library, DEFAULT
        with tempfile.TemporaryDirectory() as td:
            root = tk.Tk()
            root.withdraw()
            try:
                app = App(root, data_home=Path(td), poll=False)
                root.update_idletasks()
                if not app.view or app.game is not None or app.library.error:
                    raise RuntimeError("Startup or isolated profile initialization failed")
                app.library.save_copy("Self test", DEFAULT.copy())
                reopened = Library(td)
                if reopened.error or reopened.current != "Self test" or "Self test" not in reopened.names:
                    raise RuntimeError("Profile save/read-back failed")
                return "dashboard and profile round-trip OK (Tk " + root.tk.call("info", "patchlevel") + ")"
            finally:
                root.destroy()
    check("addon_payload", lambda: sorted(addon_files()))
    check("profile_storage", check_storage)
    check("offline_startup", check_gui)
    return {"version": VERSION, "os": platform.system(), "os_release": platform.release(),
            "os_build": platform.version(), "process_bits": struct.calcsize("P") * 8,
            "frozen": bool(getattr(sys, "frozen", False)), "checks": results,
            "game_connection": "not tested; no input sent", "ok": all(x["ok"] for x in results.values())}


def save_report(path, report):
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(args=None):
    args = sys.argv[1:] if args is None else list(args)
    try:
        if args and args[0]=="--preview-ui" and len(args)<=2:
            # Isolated visual QA using the frozen app's real dashboard.
            # No polling, game connection, physical input, updater, or user settings.
            import tkinter as tk
            from main import App

            class PreviewApp(App):
                def find(self):
                    pass

                def toggle(self, dry=False):
                    pass

            with tempfile.TemporaryDirectory() as td:
                root=tk.Tk()
                app=PreviewApp(root,data_home=Path(td),poll=False)
                app.library.lang="ru"
                app.redraw()
                root.title("Testo Highlight v"+VERSION+" - UI preview")
                app.info.set("UI preview: no game connection or input")
                root.geometry("900x1000+20+20")
                if len(args)==2:
                    from preview_capture import capture
                    def snapshot():
                        try:
                            capture(root,Path(args[1]))
                        finally:
                            app.close()
                    root.after(750,snapshot)
                else:
                    root.after(90000,app.close)
                root.mainloop()
            return 0
        if args == ["--smoke"]:
            return 0 if diagnose()["ok"] else 1
        if len(args) == 2 and args[0] == "--diagnose":
            report = diagnose()
            save_report(args[1], report)
            return 0 if report["ok"] else 1
        if args == ["--apply-update"] and getattr(sys, "frozen", False):
            from updater import apply_staged_update
            try:
                apply_staged_update(sys.executable)
            except Exception as exc:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None,
                    "Update failed: " + str(exc) + ". Previous files or recovery backup retained.",
                    "Testo Highlight", 0x10)
                return 1
            return 0
        if len(args) == 2 and args[0] == "--export-addon":
            export_addon(args[1])
            return 0
        if len(args) == 2 and args[0] == "--install-addon":
            from addon_install import install_for_client
            install_for_client(args[1])
            return 0
        if args:
            return 2
        import tkinter as tk
        from main import App
        home = user_data_home()
        root = tk.Tk()
        app = App(root, data_home=home)
        if getattr(sys, "frozen", False):
            from updater import attach_update_ui
            attach_update_ui(root, app)
        root.mainloop()
        return 0
    except Exception as exc:
        if not args:
            import ctypes
            code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
            ctypes.windll.user32.MessageBoxW(None,
                "Could not start Testo Highlight: " + type(exc).__name__ + (f" ({code})" if code else "")
                + ".\nRun Diagnostics.cmd from the release ZIP for an offline report.",
                "Testo Highlight", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(run())
