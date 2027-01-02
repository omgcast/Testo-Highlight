"""Install the bundled UI addon for the selected local WoW executable. Never executes it."""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

from delivery import ADDON, addon_files, export_addon


# Stock .toc/.lua SHA-256 pairs, in order, from the repository's earlier releases.
# CRLF and LF are equivalent for WoW; unknown local edits are never replaced.
_STOCK = {
    ("4ab404356bab4d4b865ab64d514e46b7952638e1ed7bf647ae94a1eb6e21c101",
     "6f122070c3ea6de397a4ed234f08c37a7aa804f0c1078bb9b4af93da4b2d60ee"),
    ("e1c98f8b470a2a67e1185709d1ba486d27966474b50f5c0164bf9669da05d7e6",
     "caba92cd796dbefefb3fbef8b22416dfb36cf9a2363ead00b01e20526cfd9b6d"),
    ("e1c98f8b470a2a67e1185709d1ba486d27966474b50f5c0164bf9669da05d7e6",
     "65d0337380a51f5b61d6c351d0b86f3d829e3e235e4243b434b4c9b1e371a991"),
    ("b9a8c834ce3612871758bd466c58e1bb46b5eb1e6d8ec49e00bf2fd58cc0bb0e",
     "f7e702d9ac1d92a590cef4e8a1df01a55c042abfacef64d2156e45f79928d9f7"),
    ("d2a7f687111f8e320664abdec9f997e3955734e3ad3b46d412db1593f0edfb37",
     "f7e702d9ac1d92a590cef4e8a1df01a55c042abfacef64d2156e45f79928d9f7"),
    # Verified stock v3.0.7 from the previous generated release ZIP.
    ("0158cacbddebfe2c64791e1b441590d444ce3a15f2cc5a6ce30f59223c02f264",
     "e3a992deb13a8b69178046d01ddc7c3f947d8ecdc64960f99906d3db85803b0b"),
    # Actual stock v3.0.6 checkout, normalized LF SHA-256 pair.
    ("d0124a313b31b4810a5d84019a902b3d6f086350698b83d8fc4aaefd649f6e7f",
     "3264936e8884246a0c7309fde41f9fc374f684ee8376592877a53e6d25e27460"),
    # Verified local release candidate preceding the 3.0.6 client-picker layout change.
    ("d0124a313b31b4810a5d84019a902b3d6f086350698b83d8fc4aaefd649f6e7f",
     "8f0dd2a7daf1b7981c87774c1bf050f30a6d0813a6e99098d7967ef9efe515f6"),
}
_CORE = (ADDON + ".toc", ADDON + ".lua")


class InstallerError(ValueError):
    """Stable, localizable reason for an intentionally refused installation."""


@dataclass(frozen=True)
class InstallResult:
    path: Path
    state: str


def _plain(path):
    """Reject reparse points before resolving or following any of their children."""
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise InstallerError("redirected_path")


def load_client_choice(home):
    """A local UI preference, never a profile setting or an instruction to access a game."""
    path = Path(home) / "client.local.json"
    try:
        _plain(path)
        if path.stat().st_size > 128 * 1024:
            return ""
        data = json.loads(path.read_text(encoding="utf-8"))
        value = data.get("executable") if isinstance(data, dict) else None
        if isinstance(value, str) and value and len(value) <= 32767 and chr(0) not in value:
            exe = Path(value)
            if _local_exe_name(exe):
                return str(exe)
    except (OSError, ValueError, RecursionError):
        pass
    return ""


def save_client_choice(home, executable):
    """Save only an explicitly confirmed installation; never follow a redirected settings file."""
    path = Path(home) / "client.local.json"
    _plain(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False,
                                         mode="w", encoding="utf-8") as f:
            tmp = Path(f.name)
            json.dump({"executable": str(Path(executable))}, f, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _identity(exe):
    """Read the PE version resource as data, without loading a chosen EXE."""
    if os.name != "nt":
        raise InstallerError("not_wow")
    v = ctypes.WinDLL("version", use_last_error=True)
    size = v.GetFileVersionInfoSizeW
    size.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD))
    size.restype = wintypes.DWORD
    read = v.GetFileVersionInfoW
    read.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID)
    read.restype = wintypes.BOOL
    query = v.VerQueryValueW
    query.argtypes = (wintypes.LPCVOID, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                      ctypes.POINTER(wintypes.UINT))
    query.restype = wintypes.BOOL
    n = size(str(exe), None)
    if not 0 < n <= 4 * 1024 * 1024:
        raise InstallerError("not_wow")
    data = ctypes.create_string_buffer(n)
    if not read(str(exe), 0, n, data):
        raise InstallerError("not_wow")
    def value(key):
        pointer, length = ctypes.c_void_p(), wintypes.UINT()
        if not query(data, key, ctypes.byref(pointer), ctypes.byref(length)) or not pointer.value:
            return None, 0
        return pointer, length.value
    translations, length = value(r"\VarFileInfo\Translation")
    if translations and 4 <= length <= 1024 and length % 4 == 0:
        pairs = ctypes.cast(translations, ctypes.POINTER(ctypes.c_ushort))
        for i in range(0, length // 2, 2):
            prefix = rf"\StringFileInfo\{pairs[i]:04x}{pairs[i+1]:04x}"
            def string(field):
                ptr, count = value(prefix + "\\" + field)
                return ctypes.wstring_at(ptr, count).rstrip("\x00").strip() if ptr and 0 < count <= 4096 else ""
            product, name = string("ProductName"), string("OriginalFilename")
            if product.casefold() == "world of warcraft" and name.casefold() == "wow.exe":
                return string("FileVersion")
    raise InstallerError("not_wow")


def _local_exe_name(exe):
    return (exe.is_absolute() and ".." not in exe.parts and exe.suffix.casefold() == ".exe"
            and (os.name != "nt" or (len(exe.drive) == 2 and exe.drive[0].isalpha()
                                      and exe.drive[1] == ":" and
                                      all(":" not in part for part in exe.parts[1:]))))


def addon_parent(executable):
    exe = Path(executable)
    if not _local_exe_name(exe):
        raise InstallerError("not_wow")
    _plain(exe)
    if not exe.is_file():
        raise InstallerError("not_wow")
    version = _identity(exe).split(".")
    if version[:3] != ["12", "0", "7"]:
        raise InstallerError("unsupported_client")
    return exe.parent / "Interface" / "AddOns"


def _fingerprint(contents):
    return tuple(hashlib.sha256(contents[name].replace(b"\r\n", b"\n")).hexdigest()
                 for name in _CORE)


def _contents(path):
    _plain(path)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
        raise InstallerError("custom_addon")
    return path.read_bytes()


def install_for_client(executable):
    parent = addon_parent(executable)
    target = parent / ADDON
    _plain(target)
    payload = addon_files()  # verify bundle before creating directories
    parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        return InstallResult(export_addon(parent), "installed")
    if not target.is_dir():
        raise InstallerError("custom_addon")
    before = {name: _contents(target / name) for name in _CORE}
    buffs = target / "Buffs.lua"
    _plain(buffs)
    if buffs.exists() and not buffs.is_file():
        raise InstallerError("custom_addon")
    if any(data is None for data in before.values()):
        raise InstallerError("custom_addon")
    actual, desired = _fingerprint(before), _fingerprint(payload)
    # A previously interrupted install can also contain a mix of stock versions.
    # Each individual replaceable file still has to match its own trusted hash.
    if any(actual[i] != desired[i] and all(actual[i] != stock[i] for stock in _STOCK)
           for i in range(len(_CORE))):
        raise InstallerError("custom_addon")
    changes = {name: payload[name] for i, name in enumerate(_CORE) if actual[i] != desired[i]}
    if not buffs.exists():
        changes["Buffs.lua"] = payload["Buffs.lua"]
        before["Buffs.lua"] = None
    if not changes:
        return InstallResult(target, "current")
    # Only our known files are replaceable. Stage on the same volume, then
    # atomically replace individual files; restore earlier ones on failure.
    with tempfile.TemporaryDirectory(dir=parent, prefix=".testohighlight-") as td:
        stage = Path(td)
        for name, data in changes.items():
            (stage / name).write_bytes(data)
            if before[name] is not None:
                (stage / (name + ".old")).write_bytes(before[name])
        done = []
        try:
            for name in changes:
                path = target / name
                if _contents(path) != before[name]:
                    raise InstallerError("changed_during_install")
                if before[name] is None:
                    (stage / name).rename(path)  # Windows refuses a concurrent creation
                else:
                    (stage / name).replace(path)
                done.append(name)
        except Exception:
            for name in reversed(done):
                path = target / name
                if _contents(path) == changes[name]:
                    if before[name] is None:
                        path.unlink()
                    else:
                        (stage / (name + ".old")).replace(path)
            raise
    return InstallResult(target, "updated")
