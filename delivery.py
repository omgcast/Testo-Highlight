"""Release contents and storage selection. No game, GUI, or network dependencies."""
from pathlib import Path
import os
import sys
import tempfile

VERSION = "3.0.8"
ADDON = "TestoHighlight"
SOURCE = Path(__file__).resolve().parent
CLEAN_BUFFS = b"TestoHighlightBuffIDs = {}\n"


def addon_files():
    base = SOURCE / ADDON
    toc = (base / (ADDON + ".toc")).read_bytes()
    entries = toc.decode("utf-8-sig").splitlines()
    if (f"## Version: {VERSION}" not in entries
            or [line.strip() for line in entries if line.strip() and not line.startswith("#")]
            != ["Buffs.lua", ADDON + ".lua"]):
        raise ValueError("AddOn manifest does not match this release")
    script = (base / (ADDON + ".lua")).read_bytes()
    if not script.strip():
        raise ValueError("Empty AddOn script")
    return {ADDON + ".toc": toc, ADDON + ".lua": script, "Buffs.lua": CLEAN_BUFFS}


def export_addon(parent):
    """Create a new AddOn atomically; never replace an existing installation."""
    parent = Path(parent)
    if not parent.is_dir():
        raise NotADirectoryError("Choose an existing destination folder.")
    target = parent / ADDON
    payload = addon_files()
    if target.exists() or target.is_symlink() or target.is_junction():
        if (target.is_dir() and not target.is_symlink() and not target.is_junction()
                and all((target / name).is_file() and not (target / name).is_symlink()
                        and (name == "Buffs.lua" or ((target / name).stat().st_size == len(data)
                            and (target / name).read_bytes() == data))
                        for name, data in payload.items())):
            return target
        raise FileExistsError("An existing AddOn was not changed. Export to an empty folder.")
    with tempfile.TemporaryDirectory(dir=parent) as stage:
        fresh = Path(stage) / ADDON
        fresh.mkdir()
        for name, data in payload.items():
            (fresh / name).write_bytes(data)
        fresh.rename(target)
    return target


def check_writable(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=folder) as probe:
        probe.write(b"ok")
        probe.flush()


def user_data_home(app_dir=None, frozen=None, local=None):
    app_dir = Path(app_dir) if app_dir is not None else Path(sys.executable).parent
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return SOURCE
    # Old portable installations retain their settings in place if writable.
    if (any((app_dir / name).is_file() for name in
            ("profiles/Default.json", "settings.json", "profiles.json"))
            or ((app_dir / "profiles").is_dir() and any((app_dir / "profiles").glob("*.json")))):
        try:
            check_writable(app_dir / "profiles")
            return app_dir
        except OSError:
            pass
    if local is None:
        local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    target = Path(local) / "Testo Highlight"
    check_writable(target / "profiles")
    return target
