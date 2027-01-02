"""Read the fixed packet published by our TestoHighlight addon."""
import struct
import time
import ctypes as c
from interrupts import CastTiming

START = (72513941, 62948173, 35719247)
END = 91372651
KEY_NAMES = {ord(k): k for k in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-="}
KEY_NAMES.update({100+i: f"F{i}" for i in range(1,13)})
STATES = ("Загрузка", "Вне боя", "Нет враждебной цели", "Нет подсказки",
          "Нет способности на видимых панелях", "Привязка не поддерживается",
          "Готово", "Нет API", "Ввод заблокирован", "Данные недоступны", "Идёт каст")
LAYOUTS = [(fmt, stride) for fmt in ("<d","<q") for stride in (16, 8, 24, 32)]
REASONS = {
    1001: "Нужна клавиша без модификаторов",
    1002: "Панель скрыта",
    1003: "Ошибка чтения кнопки",
    1004: "Проверь стандартные панели и макросы",
    1010: "Активно поле ввода или чат",
    1011: "Открыто меню",
    1012: "Персонаж мёртв",
    1013: "Персонаж на транспорте",
    1014: "Полёт на такси",
    1015: "Ошибка проверки состояния игрока",
}


def diagnostic_name(game, signal, tick):
    import firestorm as fs
    stride = signal.stride
    buf = c.create_string_buffer(24*stride+8)
    n = fs.size()
    if not fs.read(game.handle, signal.address+174*stride, buf, len(buf), c.byref(n)) or n.value != len(buf):
        return ""
    words = [struct.unpack_from(signal.fmt, buf, i*stride)[0] for i in range(25)]
    if words.pop() != tick or not all(0 <= v < 2**32 and int(v) == v for v in words):
        return ""
    raw = struct.pack("<24I", *map(int, words)).split(b"\0", 1)[0]
    return " ".join(raw.decode("utf8", errors="ignore").split())


def decode(data, fmt, stride):
    values = [struct.unpack_from(fmt, data, i*stride)[0] for i in range(10)]
    if tuple(values[:3]) != START or values[-1] != END:
        return None
    if not all(0 <= x <= 2**40 and x == int(x) for x in values):
        return None
    tick, state, slot, key, spell, check = map(int,values[3:9])
    cast,base = divmod(state,16)
    if cast and (not cast%4 or not 1<=cast//4<=1000000):
        return None
    if tick != check or not tick or base >= len(STATES) or slot > 96:
        return None
    if base == 6 and (key not in KEY_NAMES or not slot or not spell):
        return None
    return tick, state, slot, key, spell


def extra_state(data,fmt,stride):
    value=struct.unpack_from(fmt,data,10*stride)[0]
    if value==280031:
        return False,None
    if not 0<=value<2**52 or value!=int(value):
        return None
    meta,version=divmod(int(value),1000000)
    if version not in (290031,300031,300032):
        return None
    amount,complete=divmod(meta,2)
    return bool(complete),amount-1 if amount else None


def feedback_rows(data,fmt,stride,tick):
    def field(index):
        return struct.unpack_from(fmt,data,index*stride)[0]
    if len(data)<173*stride+8 or extra_state(data,fmt,stride) is None or field(173)!=tick:
        return None
    result={}
    for i in range(11,107):
        v=field(i)
        if not 0<v<2**46 or v!=int(v):
            continue
        extra,packed=divmod(int(v),2**44)
        outcome,low=divmod(packed,2**23)
        flags,bindings=divmod(low,2**20)
        for code in divmod(bindings,1024):
            mods,key=divmod(code,128)
            if key not in KEY_NAMES:
                continue
            parts=[name for bit,name in ((1,"SHIFT"),(2,"CTRL"),(4,"ALT")) if mods&bit]
            result["+".join(parts+[KEY_NAMES[key]])]=(flags+8*extra,outcome)
    return result


def resources(data,fmt,stride):
    values=[struct.unpack_from(fmt,data,i*stride)[0] for i in range(107,173)]
    if not all((0<=x<=2**31 or 2**44<=x<2**45) and int(x)==x for x in values) or values[0]>101 or values[1]>101:
        return -1,-1,frozenset()
    return int(values[0])-1,int(values[1])-1,frozenset(int(x) for x in values[2:] if x)


def find_packets(start, data):
    for fmt in ("<d","<q"):
        marker = struct.pack(fmt, START[0])
        pos = data.find(marker)
        while pos >= 0:
            for typ, stride in LAYOUTS:
                if typ == fmt and pos+9*stride+8 <= len(data):
                    packet = decode(data[pos:pos+9*stride+8], fmt, stride)
                    if packet:
                        yield Highlight(start+pos,fmt,stride,packet[0])
            pos = data.find(marker,pos+1)


# Optional append-only addon extension. The original packet and version words
# stay unchanged for old clients. Accept the new data only as a complete tick.
EXTENSION_MARKER = 96420117
EXTENSION_OFFSET = 199
EXTENSION_WORDS = 71
DEBUFF_ID_BASE = 2**43
DEBUFF_NAME_BASE = 2**45


def decode_extension(data, fmt, stride, tick, cast, sampled_at):
    if len(data) < (EXTENSION_WORDS - 1) * stride + 8:
        return None
    values = [struct.unpack_from(fmt, data, i*stride)[0] for i in range(EXTENSION_WORDS)]
    if values[0] != EXTENSION_MARKER or values[-1] != tick:
        return None
    if not all(0 <= v < 2**46 and v == int(v) for v in values):
        return None
    _, age, remaining, latency, stop_sequence, flags, *tokens, _ = map(int, values)
    if not (age <= 120001 and remaining <= 120001 and latency <= 60001
            and stop_sequence <= 2**31-1 and flags <= 3):
        return None
    if any(token and not (
        DEBUFF_ID_BASE < token < DEBUFF_ID_BASE + 2**31
        or DEBUFF_NAME_BASE <= token < DEBUFF_NAME_BASE + 2**44
    ) for token in tokens):
        return None
    timing = None
    if cast[0] and age and remaining:
        timing = CastTiming(cast[0], cast[1], (age-1)/1000, (remaining-1)/1000,
                            sampled_at, (latency-1)/1000 if latency else None)
    return timing, stop_sequence, bool(flags & 1), bool(flags & 2), frozenset(filter(None, tokens))


def read_extension(game, signal, tick):
    import firestorm as fs
    width = (EXTENSION_WORDS - 1) * signal.stride + 8
    buf = c.create_string_buffer(width)
    n = fs.size()
    # Legacy addons do not contain this segment; a failed read or absent
    # marker is simply an unavailable capability, never inferred telemetry.
    try:
        ok = fs.read(game.handle, signal.address + EXTENSION_OFFSET * signal.stride,
                     buf, width, c.byref(n))
    except (OSError, ValueError, TypeError):
        return None
    if not ok or n.value != width:
        return None
    return decode_extension(buf.raw, signal.fmt, signal.stride, tick,
                            signal.cast, signal.updated)


class Highlight:
    def __init__(self,address,fmt,stride,tick):
        self.address, self.fmt, self.stride = address,fmt,stride
        self.tick = tick
        self.updated = None
        self.feedback = None
        self.complete,self.stagger=False,None
        self.names_complete=None
        self.resources = (-1,-1,frozenset())
        self.status = "Жду аддон"
        self.spell = 0
        self.cast = (0,0)
        self.cast_timing = None
        self.stop_sequence = None
        self.debuff_complete = self.debuff_names_complete = None

    def sample(self,game):
        import firestorm as fs
        self.detail = ""
        self.feedback=None
        buf = c.create_string_buffer(173*self.stride+8)
        n = fs.size()
        self.cast = (0,0)
        self.cast_timing = None
        self.stop_sequence = None
        self.debuff_complete = self.debuff_names_complete = None
        self.status = "Нет связи с аддоном"
        if not fs.read(game.handle,self.address,buf,len(buf),c.byref(n)) or n.value != len(buf):
            return
        packet = decode(buf.raw,self.fmt,self.stride)
        if not packet:
            return
        tick,state,slot,key,spell = packet
        now = time.monotonic()
        if tick < self.tick:
            return
        if tick > self.tick:
            self.updated = now
            self.tick = tick
        if self.updated is None or now-self.updated > .25:
            return
        self.feedback=feedback_rows(buf.raw,self.fmt,self.stride,tick)
        if self.feedback is None:
            return
        self.complete,self.stagger=extra_state(buf.raw,self.fmt,self.stride)
        version=int(struct.unpack_from(self.fmt,buf.raw,10*self.stride)[0])%1000000
        self.names_complete={300031:False,300032:True}.get(version)
        self.resources=resources(buf.raw,self.fmt,self.stride)
        if self.resources[:2]==(-1,-1) and not self.resources[2]:
            if any(struct.unpack_from(self.fmt,buf.raw,i*self.stride)[0] for i in range(107,173)):
                self.feedback=None
                return
        cast,state = divmod(state,16)
        self.cast = divmod(cast,4)
        extension = read_extension(game, self, tick)
        if extension is not None:
            (self.cast_timing, self.stop_sequence, self.debuff_complete,
             self.debuff_names_complete, harmful) = extension
            self.resources = (*self.resources[:2], self.resources[2] | harmful)
        self.status = STATES[state]
        self.spell = spell
        if state in (4,5,8,9):
            parts = [REASONS.get(key)]
            if spell:
                if 1001 <= key <= 1004:
                    parts.append(diagnostic_name(game, self, tick))
                parts.append(f"ID {spell}")
            if slot:
                bar, button = divmod(slot-1,12)
                parts.append(f"Панель {bar+1} · слот {button+1}")
            self.detail = " · ".join(filter(None, parts))
        if state == 6:
            bar, button = divmod(slot-1,12)
            self.status = f"Панель {bar+1} · слот {button+1} · {KEY_NAMES[key]} · spell {spell}"
            return KEY_NAMES[key]
