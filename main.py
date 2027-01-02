from pathlib import Path
import queue
import math
import random
import threading
import time
import tkinter as tk
from tkinter import simpledialog
import dashboard
import conditions
from interrupts import CastTiming, ControlSettings
from profiles import Library, DEFAULT, export_buffs
from messages import translate
import sys
import logging
from logging.handlers import RotatingFileHandler

try:
    import firestorm
    import keys
    from highlight import KEY_NAMES
except ModuleNotFoundError as error:
    if error.name not in ("firestorm","keys","highlight"):
        raise
    firestorm=keys=None
    KEY_NAMES=dict(enumerate(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-=")+[f"F{i}" for i in range(1,13)]))


HOME = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent


def control_key(text):
    parts=[part.strip().upper() for part in text.split("+")]
    if keys is not None:
        keys.parse_binding(text)
    elif len(set(parts))!=len(parts) or any(m not in ("SHIFT","CTRL","ALT") for m in parts[:-1]):
        raise ValueError("Invalid binding")
    if parts[-1] not in KEY_NAMES.values():
        raise ValueError("Unsupported key")
    return "+".join([m for m in ("SHIFT","CTRL","ALT") if m in parts]+[parts[-1]])


class Rules:
    def __init__(self, rows, controls=None, control_timing=None):
        self.control_settings=ControlSettings.from_config(control_timing)
        self.cast_timing=None
        self.rows=[]
        self.row_numbers=[]
        self.estimates={}
        self.names={}
        self.names_complete=None
        self.debuff_complete=None
        self.debuff_names_complete=None
        self.aura_since={}
        self.last_event={}
        for number,(key,hp,mana,holy,buff) in enumerate(rows,1):
            if not key.strip():
                continue
            below=str(holy).strip().startswith("<")
            buff,duration=conditions.split_estimate(buff)
            condition=conditions.parse(buff)
            if conditions.is_named(condition):
                self.names[number]=buff.split('=',1)[1]
            if duration:
                self.estimates[number]=(control_key(key),-condition,duration)
            values=[int(v) if str(v).strip() else None for v in
                    (hp,mana,str(holy).strip()[1:] if below else holy,"")]
            if values[0] is None or any(v is not None and not lo<=v<=hi
                for v,(lo,hi) in zip(values,((1,100),(0,100),(0,5),(1,2**31-1)))):
                raise ValueError("Invalid condition")
            if below:
                if not values[2]:
                    raise ValueError("Invalid Holy Power limit")
                values[2]=-values[2]
            values[3]=condition
            self.rows.append((control_key(key),*values))
            self.row_numbers.append(number)
        self.reserved={row[0] for row in self.rows}
        self.controls={}
        for name,group in (controls or {}).items():
            for (key,) in group:
                if not key.strip():
                    continue
                key=control_key(key)
                if key in self.reserved:
                    raise ValueError("Control keys must be unique")
                self.reserved.add(key)
                self.controls.setdefault(name,[]).append(key)
        self.complete,self.stagger=False,None
        self.match=""
        self.observed={}
        self.resources=(-1,-1,frozenset())
        self.pending={}
        self.failures={}
        self.until={}
        self.next=0
        self.next_dps=0
        self.blocked_until=0
        self.last_heal=False
        self.serial=0
        self.handled=None
        self.tried=set()
        self.reason=""
        self.skips={}

    def track_auras(self,now,feedback):
        events={}
        for key,aura,_ in self.estimates.values():
            event=feedback.get(key,(0,None))[1]
            previous=self.last_event.get(key)
            if event is not None:
                events[key]=event
            if aura in self.resources[2]:
                self.aura_since[aura]=now
            elif (self.names_complete if aura>=conditions.NAME_BASE else self.complete):
                self.aura_since.pop(aura,None)
            elif previous is not None and event and event!=previous and event%2:
                self.aura_since[aura]=now

        self.last_event.update(events)

    def observe(self,now,feedback,cast,note):
        self.track_auras(now,feedback)
        self.observed=feedback
        for key,(start,prior,serial) in list(self.pending.items()):
            flags,event=feedback.get(key,(0,prior))
            changed=event and event!=prior
            if (changed and event%2) or (not changed and flags%4==2):
                self.failures.pop(key,None)
                self.until[key]=start+.45
                note(("Применение подтверждено · " if changed else "Начался КД · ")+key)
            elif changed or now-start>=.7:
                count=min(4,self.failures.get(key,0)+1)
                self.failures[key]=count
                self.until[key]=start+2**count
                note(("Клиент отклонил · " if changed else "Нет подтверждения · ")+key)
                # A failure/backoff is recorded for the skill, not permission
                # to dispatch a second control against the same cast.
            else:
                continue
            del self.pending[key]
        for key in list(self.failures):
            if self.observed.get(key,(0,0))[0]%4==2:
                self.failures.pop(key)
                self.until.pop(key,None)

    def blocked(self,key,now,defense=False):
        if key not in self.observed:
            return "нет привязки"
        flags=self.observed[key][0]
        if flags%4!=1:
            return ("недоступно или скрыто","","КД","общий КД")[flags%4]
        if not defense and flags&4:
            return "вне радиуса"
        if key in self.pending:
            return "жду подтверждения"
        if now<self.until.get(key,0):
            return "защита от повтора"
        return ""

    def ready(self,key,now,defense=False):
        return not self.blocked(key,now,defense)

    def control(self,now,cast):
        serial,kind=cast
        timing=self.cast_timing
        if not isinstance(timing,CastTiming) or not timing.valid_at(now,cast):
            return
        if not 1<=serial<=1000000:
            return
        if serial!=self.serial:
            # Reject an old/replayed serial while still accepting normal
            # forward jumps and the addon's documented wrap-around.
            if self.serial and not 0<(serial-self.serial)%1000000<500000:
                return
            self.serial=serial
            self.handled=None
            self.tried.clear()
        if self.handled==serial or now<self.blocked_until:
            return
        if not self.control_settings.allows(now,cast,timing):
            return
        for name in self.control_settings.groups(kind):
            for key in self.controls.get(name,()):
                blocked=self.blocked(key,now)
                if not blocked:
                    return name,key
                self.skips["control "+key]=key+" · "+blocked

    def choose(self,hp,maximum,now):
        if not 0<hp<=maximum:
            return
        mana,holy,buffs=self.resources
        for index,(key,threshold,m,h,b) in zip(self.row_numbers,self.rows):
            flags=self.observed.get(key,(0,0))[0]
            number=conditions.numeric_id(b)
            label=(("!" if b<0 else "")+("D" if conditions.is_debuff(b) else "")+str(number)
                   if number is not None else str(b or ""))
            effect=self.names.get(index,label.lstrip("!"))
            complete=conditions.completeness(b,self.complete,self.names_complete,
                                               self.debuff_complete,self.debuff_names_complete)
            if index in self.names:
                label=("!" if b<0 else "")+("D=" if conditions.is_debuff(b) else "")+effect
            reason=""
            if hp*100>maximum*threshold:
                reason=f"HP > {threshold}%"
            elif m is not None and mana<m:
                reason="мана скрыта" if mana<0 else f"Mana < {m}%"
            elif h is not None and holy<0:
                reason="сила Света скрыта"
            elif h is not None and h<0 and not (holy<-h and flags&8):
                reason=f"Holy ≥ {-h}" if holy>=-h else "доступность не подтверждена"
            elif h is not None and h>=0 and holy<h:
                reason=f"Holy < {h}"
            elif (index in self.names or conditions.is_debuff(b)) and complete is None:
                reason="Обнови Testo Highlight и введи /reload"
            elif (conditions.is_debuff(b) and b<0
                  and any(other!=key and condition==b and other in self.pending
                          for other,_,_,_,condition in self.rows)):
                reason="Shared debuff: waiting for confirmation"
            elif index in self.estimates and not complete and -b not in buffs:
                duration=self.estimates[index][2]
                since=self.aura_since.get(-b)
                label=f"{effect} · оценка {duration} с"
                if since is not None and now-since<duration:
                    reason=label
                else:
                    reason=self.blocked(key,now,True)
                    if not reason and not flags&8:
                        reason="доступность не подтверждена"
            elif not conditions.matches(b,flags,buffs,complete,self.stagger,maximum):
                if b=="PROC":
                    reason="PROC OFF"
                elif isinstance(b,str):
                    reason="пошатывание скрыто" if self.stagger is None else f"{label} · {100*self.stagger/maximum:.0f}% · PROC "+("ON" if flags&16 else "OFF")
                elif b<0:
                    reason=f"{effect} · "+("Баф активен" if -b in buffs else "неполные данные")
                else:
                    reason=f"{effect} · Баф не виден аддону"
            else:
                reason=self.blocked(key,now,True)
            if reason:
                self.skips[index]=f"#{index} {key} · {reason}"
                continue
            power=f" Holy={holy}" if h is not None or b=="PROC" else ""
            self.match=f"#{index} HP≤{threshold}% {label}{power}"+(f" Mana≥{m}%" if m is not None else "")
            return key

    def decide(self,hp,maximum,now,suggestion,cast):
        self.reason=""
        self.skips={}
        if not 0<hp<=maximum:
            return
        defense=self.choose(hp,maximum,now) if now>=self.next else None
        if defense and hp*100<=maximum*35:
            self.match+=" · HP≤35%"
            return "heal",defense
        control=self.control(now,cast)
        if control:
            if defense:
                self.skips["priority"]=defense+" · приоритет контроля"
            return control
        if now<max(self.next,self.blocked_until):
            return
        attack=suggestion and suggestion not in self.reserved and self.ready(suggestion,now)
        if suggestion and not attack:
            self.skips["dps"]="DPS "+suggestion+" · "+("занятая клавиша" if suggestion in self.reserved else self.blocked(suggestion,now))
        if defense and attack and self.last_heal:
            self.skips["alternate"]=defense+" · очередь DPS"
        if defense and not (attack and self.last_heal):
            return "heal",defense
        if attack:
            if now>=self.next_dps:
                return "dps",suggestion
            return
        if suggestion or cast[0] or any(100*hp<=maximum*r[1] for r in self.rows):
            self.reason="Ожидание готовности или условий"

    def sent(self,kind,key,cast,now,*,simulate=False):
        control=kind in ("kick","stun","aoe")
        if control:
            self.tried.add(key)
            self.blocked_until=now+.55
            # Once input has been dispatched, neither a failed response nor
            # a missing acknowledgment permits another control on this cast.
            if cast[0]:
                self.serial=cast[0]
                self.handled=cast[0]
        else:
            self.last_heal=kind=="heal"
        self.next=now+(.15 if control else .45)
        self.next_dps=self.next
        if kind=="dps" and not simulate:
            self.next_dps+=random.randint(0,15)/1000
        if simulate:
            self.until[key]=now+1
        else:
            self.pending[key]=(now,self.observed[key][1],cast[0] if control else 0)


class App:
    offline=False
    def __init__(self, root, *, data_home=None, poll=True):
        if not self.offline and keys is None:
            raise RuntimeError("Missing game modules")
        self.root = root
        self.game = self.source = self.rules = self.worker = None
        self.cancel = threading.Event()
        self.results = queue.Queue()
        self.prev = False
        self.last = self.previous_hint = None
        self.dry = True
        self.last_block = 0
        self.offline_since=None
        self.busy=False
        self.history=[]
        self.journal=None
        self.reasons={}
        self.log_error=False
        self.data_home=Path(data_home) if data_home is not None else HOME
        self.library=Library(self.data_home)
        self.profile=tk.StringVar(root,value=self.library.current)
        self.maximum=tk.StringVar(root)
        self.dps=tk.BooleanVar(root)
        self.health=tk.StringVar(root,value="—  /  —")
        self.signal=dashboard.Line(self,"Ожидание аддона")
        self.info=dashboard.Line(self,"Восстанови полное здоровье и нажми «Подключить».")
        self.controls={}
        self.previous_cast=(0,0)
        self.stop_sequence=None
        self.cast_guard=(0,None)
        self.cast_status=dashboard.Line(self,"")
        warning=None
        try:
            initial=self.checked(self.library.names[self.library.current])
        except (ValueError,TypeError,AttributeError,KeyError):
            initial=self.checked(DEFAULT)
            warning="Профиль повреждён"
        self.apply(initial)
        self.view=dashboard.Dashboard(self)
        if warning or self.library.error:
            self.note(warning or "Проверь папку profiles")
        root.protocol("WM_DELETE_WINDOW",self.close)
        if poll:
            self.tick()

    def t(self,ru,en):
        return en if self.library.lang=="en" else ru

    def make_row(self,values):
        return [tk.StringVar(self.root,value=x) for x in values]

    def checked(self,cfg):
        try:
            maximum=int(str(cfg["maximum"]).replace(" ","").replace(",","")) if str(cfg["maximum"]).strip() else ""
        except ValueError:
            raise ValueError("Проверь максимальное HP") from None
        if maximum!="" and not 1000<=maximum<=100_000_000:
            raise ValueError("Проверь максимальное HP")
        try:
            rows=[[str(x).strip() if i==4 and "=" in str(x) else str(x).strip().upper() for i,x in enumerate(row)] for row in cfg["rows"]]
            Rules(rows)
        except (ValueError,TypeError,AttributeError):
            raise ValueError("Проверь клавишу, HP, ману, силу Света и ID бафа") from None
        try:
            names=("kick","stun","aoe") if "aoe" in cfg.get("controls",{}) else ("kick","stun")
            controls={name:[[key.strip().upper()] for key, in cfg.get("controls",{}).get(name,[[""]])]
                      for name in names}
            settings=ControlSettings.from_config(cfg.get("control_timing"))
            Rules(rows,controls,cfg.get("control_timing"))
        except (ValueError,TypeError,AttributeError):
            raise ValueError("Проверь клавиши контроля") from None
        result=dict(version=25,maximum=maximum,rows=rows,dps=bool(cfg.get("dps",True)),controls=controls)
        if "control_timing" in cfg:
            result["control_timing"]=settings.to_config()
        return result

    def snapshot(self):
        cfg=dict(maximum=self.maximum.get(),dps=self.dps.get(),
                 controls={k:[[v.get() for v in row] for row in group] for k,group in self.controls.items()
                           if k!="aoe" or any(row[0].get().strip() for row in group)},
                 rows=[[v.get() for v in row] for row in self.rows])
        raw={k:v.get() for k,v in self.timing_fields.items()}
        raw["priority"]=raw["priority"].split(",")
        try:
            settings=ControlSettings.from_config(raw).to_config()
        except ValueError:
            raise ValueError("Invalid control timing: check From / Until / Safety margin") from None
        if self.control_timing is not None or settings!=ControlSettings.from_config().to_config():
            cfg["control_timing"]=settings
        area=[[k.strip()] for k in self.aoe_text.get().split(",") if k.strip()]
        if area:
            cfg["controls"]["aoe"]=area
        else:
            cfg["controls"].pop("aoe",None)
        return self.checked(cfg)

    def apply(self,cfg):
        self.config=cfg.copy()
        self.control_timing=cfg.get("control_timing")
        self.controls={name:[self.make_row(row) for row in group]
                       for name,group in cfg["controls"].items()}
        self.controls.setdefault("aoe",[])
        timing=ControlSettings.from_config(self.control_timing).to_config()
        self.timing_fields={k:(tk.BooleanVar(self.root,value=v) if isinstance(v,bool)
                               else tk.StringVar(self.root,value=",".join(v) if isinstance(v,list) else v))
                            for k,v in timing.items()}
        self.aoe_text=tk.StringVar(self.root,value=", ".join(row[0].get() for row in self.controls["aoe"]))
        self.maximum.set(cfg["maximum"])
        self.dps.set(cfg["dps"])
        self.rows=[self.make_row(row) for row in cfg["rows"]]

    def redraw(self):
        pos=self.view.canvas.yview()[0]
        page=self.view.page_canvas.yview()[0]
        self.view.container.destroy()
        self.cast_status.set(self.cast_status.raw)
        self.info.set(self.info.raw)
        self.signal.set(self.signal.raw)
        self.view=dashboard.Dashboard(self)
        self.view.canvas.yview_moveto(pos)
        self.view.page_canvas.yview_moveto(page)

    def appearance(self,theme):
        if theme:
            self.library.theme=theme
        else:
            self.library.lang=self.t("en","ru")
        self.redraw()
        try:
            self.library.write()
        except (OSError,ValueError):
            self.note("Настройки не сохранены. Проверь права на папку.")

    def sync_buffs(self):
        folder=getattr(self.game,"folder",None)
        if not folder:
            return
        try:
            addon=Path(folder)/"Interface"/"AddOns"/"TestoHighlight"
            if export_buffs(addon,self.library.names.values()):
                self.note("Список бафов обновлён · /reload и подключись заново")
        except (OSError,UnicodeError):
            self.note("Не удалось обновить Buffs.lua · проверь папку аддона")

    def save_as(self):
        if self.rules or self.busy:
            return
        name=simpledialog.askstring(self.t("Сохранить как","Save as"),
                                    self.t("Имя нового профиля","New profile name"),parent=self.root)
        if name is not None:
            self.save_profile(name.strip())

    def save_profile(self,new_name=None):
        if self.rules or self.busy:
            return
        try:
            cfg=self.snapshot()
            if new_name is None and self.profile.get().strip().casefold()=="default":
                return self.save_as()
            if new_name is None:
                self.library.save(self.profile.get(),cfg)
            else:
                self.library.save_copy(new_name,cfg)
            self.profile.set(self.library.current)
            self.names.configure(values=sorted(self.library.names))
            self.config=cfg
            self.note("Профиль сохранён · "+self.profile.get())
            self.sync_buffs()
        except ValueError as exc:
            self.note(str(exc))
        except OSError:
            self.note("Настройки не сохранены. Проверь права на папку.")

    def load_profile(self):
        if self.rules or self.busy:
            return
        name=self.profile.get().strip()
        if name not in self.library.names:
            self.note("Профиль не найден")
            return
        try:
            cfg=self.checked(self.library.names[name])
        except (ValueError,KeyError,TypeError,AttributeError):
            self.note("Профиль повреждён")
            return
        if self.source and cfg["maximum"] != self.source.maximum:
            self.source=self.last=self.previous_hint=None
            self.health.set("—  /  —")
            self.signal.set("Ожидание аддона")
            self.info.set("Восстанови полное здоровье и нажми «Подключить».")
        self.apply(cfg)
        self.library.current=name
        self.profile.set(name)
        self.redraw()
        self.note("Профиль загружен · "+name)
        self.sync_buffs()
        try:
            self.library.write()
        except (OSError,ValueError):
            self.note("Настройки не сохранены. Проверь права на папку.")

    def explain(self,channel,reason):
        now=time.monotonic()
        previous,when=self.reasons.get(channel,(None,-100))
        if not reason:
            self.reasons.pop(channel,None)
        elif previous!=reason and now-when>=1.5:
            self.reasons[channel]=(reason,now)
            self.note(reason)

    def note(self,msg):
        line=time.strftime("%H:%M:%S   ")+msg
        if not self.log_error:
            try:
                if self.journal is None:
                    path=self.data_home/"logs"
                    path.mkdir(exist_ok=True)
                    self.journal=RotatingFileHandler(path/"Testo Highlight.log",maxBytes=1048576,backupCount=3,encoding="utf8")
                    self.journal.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
                self.journal.emit(logging.LogRecord("Testo Highlight",20,"",0,translate(msg,self.library.lang),(),None))
            except OSError:
                self.log_error=True
                self.note("Не удалось открыть журнал")
        self.history.append(line)
        self.log.insert("end",translate(line,self.library.lang))
        if len(self.history)>150:
            self.history.pop(0)
            self.log.delete(0)
        self.log.yview_moveto(1)

    def stop(self):
        # Keep dispatch history for this telemetry connection through pause/resume.
        # A dry run never overwrites the history of real input.
        if isinstance(self.rules,Rules) and not self.dry:
            self.cast_guard=(self.rules.serial,self.rules.handled)
        self.rules=None
        self.view.sync()

    def observe_stop(self,signal):
        """An in-game stop is an edge, never a retained start command."""
        seq=getattr(signal,"stop_sequence",None)
        if type(seq) is not int or seq<0:
            return False
        previous=getattr(self,"stop_sequence",None)
        self.stop_sequence=seq
        if type(previous) is int and seq>previous:
            if self.rules:
                self.stop()
                self.note("Stop: /thstop")
                return True
        return False

    def toggle(self, dry=False):
        if self.rules:
            self.stop()
            self.note("Остановлено")
            return
        if not self.source:
            self.note("Сначала нажми «Подключить»")
            return
        if self.profile.get().strip()!=self.library.current:
            self.note("Сначала загрузи или сохрани выбранный профиль")
            return
        if self.dps.get() and not self.source.highlight:
            self.note("Нет аддона · проверь /thp и подключись заново")
            return
        try:
            cfg=self.snapshot()
            self.rules=Rules(cfg["rows"],cfg["controls"],cfg.get("control_timing"))
            self.rules.serial,self.rules.handled=self.cast_guard
            if not self.source.highlight or not isinstance(self.source.highlight.feedback,dict):
                self.rules=None
                self.note("Нужен Testo Highlight 3.0 · /reload и подключись заново")
                return
        except ValueError as exc:
            self.note(str(exc))
            return
        self.offline_since=None
        self.reasons.clear()
        self.dry=dry
        self.config=cfg
        try:
            self.config["maximum"]=self.source.maximum
            if self.library.current!="Default":
                self.library.save(self.profile.get(),self.config)
            else:
                self.note("Default · Сохранить как…")
            self.sync_buffs()
            self.profile.set(self.library.current)
            self.names.configure(values=sorted(self.library.names))
        except (OSError,ValueError) as exc:
            self.rules=None
            self.note(str(exc))
            return
        self.view.sync()
        self.note(("Без отправки клавиш" if dry else "Ввод включён")+" · "+self.library.current)

    def find(self):
        if self.busy or self.rules:
            return
        self.source = self.last = self.previous_hint = None
        self.stop_sequence=None
        self.cast_guard=(0,None)
        self.cast_status.set("")
        self.view.telemetry(None)
        self.signal.set("DPS · ожидание подключения")
        self.health.set("—  /  —")
        self.bar.paint(0)
        self.view.sync()
        try:
            raw=self.maximum.get().replace(" ","").replace(",","")
            if len(raw)>9 or not raw.isdecimal() or not 1000<=int(raw)<=100_000_000:
                raise ValueError("Проверь максимальное HP")
            maximum=int(raw)
            if self.game:
                self.game.close()
            self.game = firestorm.Firestorm()
            self.sync_buffs()
        except (ValueError, RuntimeError, OSError) as exc:
            self.info.set(str(exc))
            return
        self.busy=True
        self.view.sync()
        self.info.set("Поиск HP и аддона… Не меняй экипировку.")
        self.cancel.clear()

        def run():
            try:
                result = self.game.locate(maximum, self.cancel)
            except Exception as exc:
                result = str(exc)
            self.results.put(result)

        self.worker = threading.Thread(target=run,daemon=True)
        self.worker.start()

    def close(self):
        self.cancel.set()
        if self.worker:
            self.worker.join()
        if self.game:
            self.game.close()
        if self.journal:
            self.journal.close()
        self.root.destroy()

    def poll_ms(self):
        if self.rules and not self.dry:
            now=time.monotonic()
            for deadline in (self.rules.next,self.rules.next_dps):
                if deadline>now:
                    return min(40,math.ceil((deadline-now)*1000))
        return 40

    def tick(self):
        try:
            if not self.results.empty():
                result = self.results.get_nowait()
                self.busy=False
                if isinstance(result, str):
                    self.info.set(result)
                else:
                    self.source = result
                    self.note("Testo Highlight подключён" if result.highlight else "Нет аддона · проверь /thp и подключись заново")
                    self.note("HP найдено. Сверь с игрой")
                self.view.sync()
            down = keys.is_key_down(keys.TOGGLE_VK)
            if keys.is_key_down(keys.STOP_VK):
                if self.rules:
                    self.stop()
                    self.note("Стоп по End")
                self.cancel.set()
            elif down and not self.prev and self.source and self.game.focused():
                self.toggle()
            self.prev = down
            if self.source:
                self.update_hp()
        except Exception as exc:
            self.source = None
            self.stop()
            self.view.telemetry(None)
            self.health.set("—  /  —")
            self.bar.paint(0)
            self.info.set(str(exc))
            self.note(str(exc))
        finally:
            self.root.after(self.poll_ms(), self.tick)

    def update_hp(self):
        hp = self.source.sample(self.game)
        if hp is None:
            if self.rules:
                self.explain("pause","Пауза · проверяю показания HP")
            self.info.set("Пауза · проверяю показания HP")
            return
        maximum = self.source.maximum
        pct = 100*hp/maximum
        if (hp,maximum) != self.last:
            if self.last and maximum != self.last[1]:
                self.maximum.set(maximum)
                self.note(f"Обновлён максимум HP · {maximum}")
                self.save_maximum(maximum)
            self.health.set(f"{hp:,}  /  {maximum:,}     {pct:.1f}%")
            self.bar.paint(pct)
            self.last = hp,maximum
        signal = self.source.highlight
        suggested = signal.sample(self.game) if signal else None
        if signal:
            App.observe_stop(self,signal)
        detail = getattr(signal, "detail", "")
        diagnostic = signal.status if signal else ""
        if isinstance(detail, str) and detail:
            diagnostic += " · " + detail
        self.view.telemetry(signal)
        self.signal.set(("DPS · " if self.dps.get() else "DPS выключен · ") +
                        (signal.status if signal else "нет связи, проверь /thp"))
        if self.dps.get() and suggested != self.previous_hint:
            self.previous_hint = suggested

        cast=signal.cast if signal and isinstance(signal.cast,tuple) else (0,0)
        description=("", "Можно прервать", "Только стан", "Тип каста скрыт")[cast[1]]
        self.cast_status.set(description)
        if cast!=self.previous_cast:
            self.previous_cast=cast
            if cast[0]:
                self.note(description)
        if not self.rules:
            self.info.set("Наблюдение за HP. Нажатия выключены")
            return
        mode = "ТЕСТ без нажатий" if self.dry else "ВВОД включён"
        now=time.monotonic()
        connected=signal and isinstance(signal.feedback,dict)
        if connected:
            self.offline_since=None
            self.rules.resources=signal.resources
            self.rules.complete,self.rules.stagger=signal.complete,signal.stagger
            self.rules.names_complete=getattr(signal,"names_complete",None)
            self.rules.debuff_complete=getattr(signal,"debuff_complete",None)
            self.rules.debuff_names_complete=getattr(signal,"debuff_names_complete",None)
            self.rules.cast_timing=getattr(signal,"cast_timing",None)
            self.rules.observe(now,signal.feedback,cast,self.note)
        if not self.game.focused():
            self.offline_since=None
            self.explain("pause",mode+" · пауза до возврата в Firestorm")
            self.info.set(mode+" · пауза до возврата в Firestorm")
            return
        if not connected:
            if self.offline_since is None:
                self.offline_since=now
            if now-self.offline_since>=.75:
                self.explain("pause","Нет данных контроля · проверь /thp")
                self.info.set("Нет данных контроля · проверь /thp")
            return
        if signal and signal.status in ("Ввод заблокирован", "Нет связи с аддоном", "Идёт каст", "Вне боя"):
            self.explain("pause",mode+" · пауза · "+diagnostic)
            self.info.set(mode+" · пауза · "+signal.status)
            return
        self.info.set(mode)
        now = time.monotonic()
        if not hp:
            self.explain("pause",mode+" · нет здоровья")
            self.info.set(mode+" · нет здоровья")
            return
        self.explain("pause",None)
        if self.dps.get():
            self.explain("hint",None if suggested or detail else "DPS · "+diagnostic)
            self.explain("dps_detail","DPS · "+diagnostic if detail and not suggested else None)
        decision=self.rules.decide(hp,maximum,now,suggested if self.dps.get() else None,cast)
        for channel,reason in self.rules.skips.items():
            self.explain(channel,"Пропуск · "+reason)
        if not decision:
            if self.rules.reason:
                self.info.set(self.rules.reason)
            elif now<self.rules.next:
                self.info.set(mode)
            elif suggested and self.dps.get():
                self.info.set(mode+" · приоритет лечения или занятая клавиша")
            return
        rules=self.rules
        kind,choice=decision
        rejection="модификатор или клавиша уже нажаты"
        stopped=False

        def active():
            nonlocal stopped
            stopped=keys.is_key_down(keys.STOP_VK)
            return not stopped and self.rules is rules and self.game.focused()

        def ready():
            nonlocal rejection
            rejection="фокус потерян или End"
            if not active():
                return False
            rejection="HP изменилось или недоступно"
            latest=self.source.sample(self.game)
            if not latest or self.source.maximum!=maximum:
                return False
            current=signal.sample(self.game) if signal else None
            if App.observe_stop(self,signal):
                rejection="Stop: /thstop"
                return False
            rejection=signal.status
            if signal and signal.status in ("Ввод заблокирован","Нет связи с аддоном","Идёт каст","Вне боя"):
                return False
            updated=signal.cast if signal and isinstance(signal.cast,tuple) else (0,0)
            if not isinstance(signal.feedback,dict):
                return False
            self.rules.resources=signal.resources
            self.rules.complete,self.rules.stagger=signal.complete,signal.stagger
            self.rules.names_complete=getattr(signal,"names_complete",None)
            self.rules.debuff_complete=getattr(signal,"debuff_complete",None)
            self.rules.debuff_names_complete=getattr(signal,"debuff_names_complete",None)
            self.rules.cast_timing=getattr(signal,"cast_timing",None)
            self.rules.observe(time.monotonic(),signal.feedback,updated,self.note)
            if kind in ("kick","stun","aoe"):
                rejection="каст изменился"
                if updated!=cast or not isinstance(signal.feedback,dict):
                    return False
            fresh=self.rules.decide(latest,maximum,time.monotonic(),current if self.dps.get() else None,updated)
            if fresh!=decision:
                rejection=next((msg for msg in self.rules.skips.values() if choice in msg.split()),"приоритет изменился")
                return False
            rejection="фокус потерян или End"
            return active()

        sent=self.dry or keys.send_binding(choice,ready,active=active)
        if stopped:
            if sent and kind in ("kick","stun","aoe") and not self.dry:
                rules.handled=cast[0]
            self.stop()
            self.note("Стоп по End")
            return
        if self.rules is not rules:
            return
        if sent:
            self.rules.sent(kind,choice,cast,now,simulate=self.dry)
            for index,row in zip(self.rules.row_numbers,self.rules.rows):
                if row[0]==choice:
                    self.explain(index,None)
            if kind=="dps":
                self.explain("dps",None)
            action = "Тест" if self.dry else "Отправлено"
            label = {"dps":"DPS","heal":"Защита","kick":"Прерывание","stun":"Стан","aoe":"AOE stun"}[kind]
            why=" · "+(self.rules.match if kind=="heal" else
                f"Assisted · {signal.spell}" if kind=="dps" else f"{description} #{cast[0]}")
            self.note(f"{action} · {label} {choice}{why} · {hp} HP ({pct:.1f}%)")
        elif now-self.last_block > 1:
            self.last_block = now
            self.note(f"Пропуск · {choice} · {rejection}")

    def save_maximum(self,maximum):
        if self.library.current=="Default" or "rows" not in self.config:
            return
        self.config["maximum"]=maximum
        try:
            self.library.save(self.library.current,self.config)
        except (OSError,ValueError):
            self.note("Настройки не сохранены. Проверь права на папку.")


if __name__ == "__main__":
    from launcher import run
    raise SystemExit(run())
