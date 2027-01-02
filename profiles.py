"""Portable profile files. Default.json also tracks the last selection and UI."""
import json
import os
import re
from pathlib import Path

DEFAULT = dict(version=25,rows=[],maximum="",dps=False,controls={"kick":[],"stun":[]})


def upgrade(cfg):
    if cfg.get("version")==25:
        out=cfg.copy()
        # Preserve every other preference. An explicit old retry setting can no
        # longer disable the one-action guard; missing settings use safe defaults.
        timing=out.get("control_timing")
        if isinstance(timing,dict) and timing.get("single_action") is False:
            out["control_timing"]={**timing,"single_action":True}
        return out
    out=cfg.copy()
    out.pop("gcd",None)
    out.pop("unit",None)
    out["version"]=25
    out["rows"]=[[key,str(hp),"","",""] for key,hp,_ in cfg["rows"]]
    controls={}
    for name,values in cfg.get("controls",{}).items():
        if values and not isinstance(values[0],(list,tuple)):
            values=[values]
        controls[name]=[[key] for key,_ in values]
    out["controls"]=controls
    return out


def _replace_bytes(path,data):
    """Replace one file atomically and remove only this operation's temporary file."""
    from tempfile import NamedTemporaryFile
    tmp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix="."+path.name+".",suffix=".tmp",delete=False) as f:
            tmp=Path(f.name)
            f.write(data)
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def write_json(path,data):
    _replace_bytes(path,json.dumps(data,ensure_ascii=False,indent=2).encode("utf8"))


def read_json(path):
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict):
        raise ValueError("Invalid profile")
    return data


def valid(name):
    return bool(re.fullmatch(r'[\w .()\-]{1,40}',name) and not name.endswith(("."," "))
                and not re.fullmatch(r'(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])',name.split(".")[0]))


class Library:
    def __init__(self,folder):
        self.path=Path(folder)/"profiles"
        self.names={}
        self.lang="en"
        self.theme="dark"
        self.current="Default"
        self.error=False
        try:
            self.path.mkdir(exist_ok=True)
            if not self.file("Default").exists():
                self.migrate(Path(folder))
            for path in self.path.glob("*.json"):
                try:
                    original=read_json(path)
                    cfg=upgrade(original)
                    if cfg!=original:
                        backup=self.path/("legacy-control-policy" if original.get("version")==25 else "legacy-pre-2.5")/path.name
                        backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():
                            write_json(backup,original)
                        write_json(path,cfg)
                    ui=cfg.pop("_ui",{})
                    self.names[path.stem]=cfg
                    if path.stem=="Default" and isinstance(ui,dict):
                        self.current=ui.get("current","Default")
                        if ui.get("lang")=="ru":
                            self.lang="ru"
                        if ui.get("theme") in ("dark","pink","light"):
                            self.theme=ui["theme"]
                except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
                    self.error=True
            if "Default" in self.names and self.names["Default"]!=DEFAULT and not self.error:
                original=self.names["Default"]
                label="Default backup"
                i=1
                while self.file(label).exists():
                    i+=1
                    label=f"Default backup {i}"
                write_json(self.file(label),original)
                self.names[label]=original
                self.names["Default"]=DEFAULT.copy()
                if self.current=="Default":
                    self.current=label
                self.write()
            if not isinstance(self.current,str) or self.current not in self.names:
                self.current="Default"
        except (OSError,ValueError,TypeError):
            self.error=True
        self.names.setdefault("Default",DEFAULT.copy())

    def file(self,name):
        if not valid(name):
            raise ValueError("Недопустимое имя профиля")
        return self.path/(name+".json")

    def migrate(self,folder):
        settings,archive=folder/"settings.json",folder/"profiles.json"
        legacy=read_json(archive) if archive.exists() else {}
        records=legacy.get("profiles",{})
        if not isinstance(records,dict):
            raise ValueError
        selected=legacy.get("current","Default")
        if not isinstance(selected,str):
            selected="Default"
        active=read_json(settings) if settings.exists() else None
        if active is not None and records.get(selected)!=active:
            if selected in records:
                selected="Recovered"
                n=1
                while selected in records:
                    n+=1
                    selected=f"Recovered {n}"
            records[selected]=active
        records.setdefault("Default",DEFAULT.copy())
        used={"default"}
        for name,cfg in records.items():
            if not isinstance(cfg,dict):
                raise ValueError
            if name=="Default":
                continue
            safe=name if valid(name) else "Imported"
            i=1
            while safe.casefold() in used:
                safe=f"Imported {i}"
                i+=1
            used.add(safe.casefold())
            if name==selected:
                selected=safe
            if not self.file(safe).exists():
                write_json(self.file(safe),cfg)
        ui=dict(current=selected,lang=legacy.get("lang","en"),theme=legacy.get("theme","dark"))
        write_json(self.file("Default"),dict(records["Default"],_ui=ui))
        for src in (settings,archive):
            if src.exists():
                backup=self.path/"legacy"/src.name
                backup.parent.mkdir(exist_ok=True)
                if not backup.exists():
                    src.rename(backup)

    def write(self):
        if self.error and "Default" not in self.names:
            raise ValueError("Профиль повреждён")
        path=self.file("Default")
        if self.error and path.exists():
            read_json(path)
        ui=dict(lang=self.lang,theme=self.theme,current=self.current)
        write_json(path,dict(self.names["Default"],_ui=ui))

    def save_copy(self,name,cfg):
        name=name.strip()
        path=self.file(name)
        if any(key.casefold()==name.casefold() for key in self.names):
            raise ValueError("Имя профиля уже занято")
        try:
            with path.open("x",encoding="utf8") as f:
                json.dump(upgrade(cfg),f,ensure_ascii=False,indent=2)
        except FileExistsError:
            raise ValueError("Имя профиля уже занято") from None
        previous=self.current
        self.names[name]=cfg.copy()
        self.current=name
        try:
            self.write()
        except (OSError,ValueError):
            self.current=previous
            del self.names[name]
            path.unlink()
            raise

    def save(self,name,cfg):
        cfg=upgrade(cfg)
        name=name.strip()
        self.file(name)
        name=next((key for key in self.names if key.casefold()==name.casefold()),name)
        if name=="Default":
            raise ValueError("Default · Сохранить как…")
        path=self.file(name)
        try:
            before=path.read_bytes()
        except FileNotFoundError:
            before=None
        previous,current=self.names,self.current
        self.names={**self.names,name:cfg.copy()}
        self.current=name
        changed=False
        try:
            write_json(path,cfg)
            changed=True
            self.write()
        except (OSError,ValueError):
            self.names,self.current=previous,current
            if changed:
                # The selection is stored separately in Default.json. If updating
                # it fails, don't silently leave the edited profile on disk.
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    _replace_bytes(path,before)
            raise


def buff_ids(profiles):
    ids=set()
    for cfg in profiles:
        rows=cfg.get("rows",[])
        if not isinstance(rows,list):
            continue
        for row in rows:
            if not isinstance(row,(list,tuple)) or len(row)!=5 or not row[0]:
                continue
            from conditions import split_estimate, parse, numeric_id
            try:
                value=numeric_id(parse(split_estimate(row[4])[0]))
            except ValueError:
                continue
            if value is not None:
                ids.add(value)
    return sorted(ids)


def export_buffs(folder,profiles):
    """Only numeric IDs go into the addon's dedicated generated file."""
    folder=Path(folder)
    ids=buff_ids(profiles)
    target=folder/"Buffs.lua"
    if not target.is_file() or target.is_symlink():
        if not ids:
            return False
        raise FileNotFoundError(target)
    data="TestoHighlightBuffIDs = {"+",".join(map(str,ids))+"}\n"
    if target.read_text(encoding="utf8")==data:
        return False
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(dir=folder,delete=False) as f:
        tmp=Path(f.name)
        f.write(data.encode("ascii"))
    try:
        os.replace(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    return bool(ids)
