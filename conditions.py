"""Optional player aura, activation and stagger conditions."""
import re


def parse(value):
    text=str(value).strip().upper()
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
