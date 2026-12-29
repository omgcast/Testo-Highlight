"""Optional player aura, activation and stagger conditions."""
import re


NAME_BASE=2**44


def name_token(name):
    name=" ".join(name.split())
    if not 1<=len(name)<=128 or "@" in name or not any(c.isalpha() for c in name):
        raise ValueError("Invalid buff name")
    token=1
    for byte in name.lower().encode("utf8"):
        token=(token*251+byte)%17592186044399
    return NAME_BASE+token


def split_estimate(value):
    text=str(value).strip()
    if "@" not in text:
        return text,0
    match=re.fullmatch(r"(!(?:[0-9]{1,10}|=[^@]+))@([1-9][0-9]{0,2})",text)
    if not match:
        raise ValueError("Invalid aura duration")
    return match[1],int(match[2])


def parse(value):
    raw=str(value).strip()
    if raw.startswith(("=","!=")):
        token=name_token(raw.split("=",1)[1])
        return -token if raw.startswith("!") else token
    text=raw.upper()
    if not text:
        return None
    if text=="PROC" or re.fullmatch(r"S[1-9][0-9]{0,2}(?:[+]PROC)?",text):
        return text
    if re.fullmatch(r"!?[0-9]{1,10}",text):
        number=int(text.lstrip("!"))
        if 1<=number<=2147483647:
            return -number if text.startswith("!") else number
    raise ValueError("Invalid condition")


def matches(condition,flags,buffs,complete,stagger,maximum):
    if condition is None:
        return True
    if condition=="PROC":
        return bool(flags&16)
    if isinstance(condition,str):
        minimum=int(condition[1:].split("+")[0])
        return (type(stagger) is int and maximum>0 and stagger*100>=minimum*maximum
                and ("+" not in condition or bool(flags&16)))
    if condition<0:
        return complete is True and -condition not in buffs
    return condition in buffs
