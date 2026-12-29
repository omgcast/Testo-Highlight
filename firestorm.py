"""Read-only HP measurements for the local Firestorm client."""
import ctypes as c
from ctypes import wintypes as w
import os
import struct
import highlight
import time

CLIENT_NAMES = {os.path.normcase(name) for name in ("WoW 12.0.7 - Firestorm.exe", "WoW.exe")}
k = c.WinDLL("kernel32", use_last_error=True)
u = c.WinDLL("user32", use_last_error=True)
size = c.c_size_t
ptr = c.c_void_p


def fn(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f


class Region(c.Structure):
    _fields_ = [("base", size), ("alloc", size), ("initial", w.DWORD),
                ("partition", w.WORD), ("length", size), ("state", w.DWORD),
                ("protect", w.DWORD), ("kind", w.DWORD)]


open_process = fn(k, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
close = fn(k, "CloseHandle", w.BOOL, w.HANDLE)
query = fn(k, "VirtualQueryEx", size, w.HANDLE, ptr, c.POINTER(Region), size)
read = fn(k, "ReadProcessMemory", w.BOOL, w.HANDLE, ptr, ptr, size, c.POINTER(size))
path_of = fn(k, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, w.LPDWORD)
pid_of = fn(u, "GetWindowThreadProcessId", w.DWORD, w.HWND, w.LPDWORD)
foreground = fn(u, "GetForegroundWindow", w.HWND)
callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
windows = fn(u, "EnumWindows", w.BOOL, callback, w.LPARAM)
title = fn(u, "GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)


def window_pid(hwnd):
    pid = w.DWORD()
    pid_of(hwnd, c.byref(pid))
    return pid.value


class Firestorm:
    def __init__(self):
        self.handle = None
        candidates = set()

        @callback
        def visit(hwnd, _):
            name = c.create_unicode_buffer(256)
            title(hwnd, name, len(name))
            if name.value == "World of Warcraft":
                candidates.add(window_pid(hwnd))
            return True

        windows(visit, 0)
        for pid in candidates:
            handle = open_process(0x0400 | 0x0010, False, pid)
            if not handle:
                raise c.WinError(c.get_last_error())
            path = c.create_unicode_buffer(32768)
            n = w.DWORD(len(path))
            if (path_of(handle, 0, path, c.byref(n))
                    and os.path.normcase(os.path.basename(path.value)) in CLIENT_NAMES):
                self.folder = os.path.dirname(path.value)
                self.pid, self.handle = pid, handle
                break
            close(handle)
        if not self.handle:
            raise RuntimeError("Открой Firestorm и войди персонажем в мир")

    def focused(self):
        return window_pid(foreground()) == self.pid

    def close(self):
        if self.handle:
            close(self.handle)
            self.handle = None

    def hp(self, address):
        value = w.DWORD()
        n = size()
        if read(self.handle, address, c.byref(value), 4, c.byref(n)) and n.value == 4:
            return value.value
        return None

    def full_health(self, maximum, cancel):
        if not 1000 <= maximum <= 100_000_000:
            raise ValueError("Проверь максимальное HP")
        target = struct.pack("<I", maximum)
        region = Region()
        pos = 0
        matches = []
        self.packets = []
        tail = b''
        previous_end = 0
        while True:
            if cancel.is_set():
                return []
            found = query(self.handle, pos, c.byref(region), c.sizeof(region))
            if cancel.is_set():
                return []
            if not found:
                break
            pos = region.base + region.length
            if (region.state, region.kind, region.protect) != (0x1000, 0x20000, 4):
                continue
            for start in range(region.base, pos, 1024*1024):
                if cancel.is_set():
                    return []
                length = min(pos-start, 1024*1024)
                buf = c.create_string_buffer(length)
                n = size()
                ok = read(self.handle, start, buf, length, c.byref(n))
                if cancel.is_set():
                    return []
                if not ok or not n.value:
                    continue
                data = buf.raw[:n.value]
                if previous_end != start:
                    tail = b''
                self.packets.extend(highlight.find_packets(start-len(tail), tail+data))
                tail = data[-296:]
                previous_end = start + len(data)
                offset = data.find(target)
                while offset >= 0:
                    if offset % 4 == 0:
                        matches.append(start + offset)
                        if len(matches) > 20000:
                            raise RuntimeError("Слишком много совпадений HP")
                    offset = data.find(target, offset+1)
        return matches

    def locate(self, maximum, cancel):
        matches = set(self.full_health(maximum, cancel))
        if cancel.is_set():
            raise RuntimeError("Подключение отменено")
        triples = [(x-600,x-8,x) for x in matches if x-600 in matches and x-8 in matches]
        if len(triples) != 1:
            raise RuntimeError(f"Групп HP найдено {len(triples)}. Уточни максимум и повтори при полном HP.")
        source = Health(triples[0], maximum)
        for _ in range(3):
            if cancel.wait(.05):
                raise RuntimeError("Подключение отменено")
            if source.sample(self) is None or source.maximum != maximum:
                raise RuntimeError("HP меняется. Повтори подключение через секунду.")
        if self.packets:
            time.sleep(.15)
            live = []
            for candidate in self.packets:
                candidate.sample(self)
                if candidate.updated is not None:
                    live.append(candidate)
            if len(live) == 1:
                source.highlight = live[0]
        return source


class Health:
    def __init__(self, addresses, maximum):
        self.addresses = addresses
        self.maximum = maximum
        self.mismatches = 0
        self.desync = 0
        self.desync_ticks = 0
        self.last_pair = None

        self.highlight = None
        self.pending = None
        self.confirmations = 0

    def sample(self, game):
        first, second, maximum = (game.hp(x) for x in self.addresses)
        if first is None or second is None or maximum is None:
            raise RuntimeError("HP недоступно. Повтори поиск")
        if (not 1000 <= maximum <= 100_000_000
                or not 0 <= first <= maximum
                or not 0 <= second <= maximum):
            self.mismatches += 1
            self.desync = 0
            self.desync_ticks = 0
            self.last_pair = None
            self.confirmations = 0
            if self.mismatches >= 25:
                raise RuntimeError("Данные HP расходятся. Повтори поиск")
            return None
        self.mismatches = 0
        if maximum != self.maximum:
            if first != second:
                self.desync += 1
                self.desync_ticks += 1
                self.confirmations = 0
                if self.desync >= 120:
                    raise RuntimeError("Данные HP расходятся. Повтори поиск")
                return None
            if maximum != self.pending:
                self.pending, self.confirmations = maximum, 0
            self.confirmations += 1
            if self.confirmations < 5:
                return None
            self.maximum = maximum
        self.pending, self.confirmations = None, 0
        if first != second:
            self.desync_ticks += 1
            pair = (first, second)
            if pair != self.last_pair:
                self.desync = 1
                self.last_pair = pair
            else:
                self.desync += 1
            if self.desync_ticks <= 2:
                return None
            if self.desync >= 120:
                raise RuntimeError("Данные HP расходятся. Повтори поиск")
            return min(first, second)
        self.desync = 0
        self.desync_ticks = 0
        self.last_pair = None
        return first
