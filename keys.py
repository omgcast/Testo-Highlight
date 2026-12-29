import ctypes
import random
from contextlib import ExitStack
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t
INPUT_KEYBOARD = 1
TOGGLE_VK = 0x2D
STOP_VK = 0x23
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = wintypes.SHORT
def is_key_down(vk):
    return bool(user32.GetAsyncKeyState(int(vk)) & 0x8000)


def _send(inputs):
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        err = ctypes.get_last_error()
        hint = " (ACCESS_DENIED: запусти от администратора)" if err == 5 else ""
        raise OSError(f"SendInput failed: {sent}/{n}, winerr={err}{hint}")


VK = {
    "1": 0x31, "2": 0x32, "3": 0x33, "4": 0x34, "5": 0x35,
    "6": 0x36, "7": 0x37, "8": 0x38, "9": 0x39, "0": 0x30,
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74,
    "F6": 0x75, "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79,
    "F11": 0x7A, "F12": 0x7B,
    "SHIFT": 0x10, "CTRL": 0x11, "ALT": 0x12,
    "A": 0x41, "B": 0x42, "C": 0x43, "D": 0x44, "E": 0x45,
    "F": 0x46, "G": 0x47, "H": 0x48, "I": 0x49, "J": 0x4A,
    "K": 0x4B, "L": 0x4C, "M": 0x4D, "N": 0x4E, "O": 0x4F,
    "P": 0x50, "Q": 0x51, "R": 0x52, "S": 0x53, "T": 0x54,
    "U": 0x55, "V": 0x56, "W": 0x57, "X": 0x58, "Y": 0x59, "Z": 0x5A,
    "SPACE": 0x20, "TAB": 0x09, "ENTER": 0x0D, "ESC": 0x1B,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}


def _vk_event(vk, up=False):
    vk = int(vk)
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    _send([INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk, scan, flags, 0, 0))])


def parse_binding(binding):
    parts = [part.strip().upper() for part in binding.split("+")]
    mods = ("SHIFT", "CTRL", "ALT")
    if (any(p not in mods for p in parts[:-1]) or parts[-1] in mods
            or parts[-1] not in VK or len(set(parts)) != len(parts)):
        raise ValueError(f"Invalid binding: {binding}")
    return [VK[p] for p in parts]


def send_binding(binding, ready, hold_seconds=None, *, active=None):
    keys = parse_binding(binding)
    guards = (0x10, 0x11, 0x12, 0x5B, 0x5C, keys[-1])
    if active is None:
        active = lambda: not is_key_down(STOP_VK)
    if not active() or any(is_key_down(vk) for vk in guards):
        return False
    duration = random.randint(28, 50)/1000 if hold_seconds is None else max(0.02, float(hold_seconds))
    with ExitStack() as releases:
        for index, vk in enumerate(keys):
            if not ready() or not active():
                return False
            if any(is_key_down(key) for key in guards if key not in keys[:index]):
                return False
            _vk_event(vk)
            releases.callback(_vk_event, vk, True)
        deadline = time.monotonic() + duration
        while active():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.008, remaining))
    return True
