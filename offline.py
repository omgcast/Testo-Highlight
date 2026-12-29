"""Local profile editor. Build without the live adapters."""
import sys
import tkinter as tk
from main import App


class ProfileEditor(App):
    offline=True

    def tick(self):
        pass

    def sync_buffs(self):
        pass

    def find(self):
        pass

    def toggle(self,dry=False):
        pass

    def update_hp(self):
        pass


if __name__=="__main__":
    root=tk.Tk()
    root.withdraw()
    editor=ProfileEditor(root)
    if "--smoke" in sys.argv:
        root.update_idletasks()
        assert not editor.search.winfo_manager()
        assert not editor.button.master.winfo_manager()
        assert not {"keys","firestorm","highlight"}.intersection(sys.modules)
        editor.snapshot()
        editor.close()
    else:
        root.deiconify()
        root.mainloop()
