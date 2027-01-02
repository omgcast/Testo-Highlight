"""Optional player aura, activation and stagger conditions."""
import re


NAME_BASE=2**44
DEBUFF_ID_BASE=2**43
DEBUFF_NAME_BASE=2**45
MAX_SPELL_ID=2147483647


def name_token(name, *, debuff=False):
    name=" ".join(name.split())
    if not 1<=len(name)<=128 or "@" in name or not any(c.isalpha() for c in name):
        raise ValueError("Invalid buff name")
    token=1
    for byte in name.lower().encode("utf8"):
        token=(token*251+byte)%17592186044399
    return (DEBUFF_NAME_BASE if debuff else NAME_BASE)+token


def debuff_token(value):
    """Tag a harmful-aura ID or name token read from the addon."""
    if type(value) is not int:
        raise ValueError("Invalid aura token")
    if 1<=value<=MAX_SPELL_ID:
        return DEBUFF_ID_BASE+value
    if NAME_BASE<=value<DEBUFF_NAME_BASE:
        return value+NAME_BASE
    raise ValueError("Invalid aura token")


def is_debuff(condition):
    if type(condition) is not int:
        return False
    token=abs(condition)
    return (DEBUFF_ID_BASE<token<=DEBUFF_ID_BASE+MAX_SPELL_ID
            or DEBUFF_NAME_BASE<=token<DEBUFF_NAME_BASE+NAME_BASE)


def is_named(condition):
    return type(condition) is int and NAME_BASE<=abs(condition)<DEBUFF_NAME_BASE+NAME_BASE


def numeric_id(condition):
    """Get the raw numeric aura ID, or None for an activation/name."""
    if type(condition) is not int or is_named(condition):
        return None
    token=abs(condition)
    if is_debuff(condition):
        token-=DEBUFF_ID_BASE
    return token if 1<=token<=MAX_SPELL_ID else None


def completeness(condition, helpful, helpful_names, harmful, harmful_names):
    """Select completeness for the exact aura type and identifier.
    Missing data from older addon versions remains unknown (None).
    """
    if is_debuff(condition):
        return harmful_names if is_named(condition) else harmful
    return helpful_names if is_named(condition) else helpful


def split_estimate(value):
    text=str(value).strip()
    if "@" not in text:
        return text,0
    # Estimates intentionally remain limited to existing helpful-aura rules.
    # Harmful aura absence is never inferred from a timer.
    match=re.fullmatch(r"(!(?:[0-9]{1,10}|=[^@]+))@([1-9][0-9]{0,2})",text)
    if not match:
        raise ValueError("Invalid aura duration")
    return match[1],int(match[2])


def parse(value):
    raw=str(value).strip()
    negative=raw.startswith("!")
    body=raw[1:] if negative else raw
    debuff=body[:1].upper()=="D"
    if debuff:
        body=body[1:]
    if body.startswith("="):
        token=name_token(body[1:],debuff=debuff)
        return -token if negative else token
    text=raw.upper()
    if not text:
        return None
    if text=="PROC" or re.fullmatch(r"S[1-9][0-9]{0,2}(?:[+]PROC)?",text):
        return text
    if re.fullmatch(r"[0-9]{1,10}",body):
        number=int(body)
        if 1<=number<=MAX_SPELL_ID:
            token=debuff_token(number) if debuff else number
            return -token if negative else token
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