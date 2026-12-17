"""Deterministic semantic version helpers for model releases."""
import re
_PATTERN=re.compile(r"^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)$")
def parse_version(value):
    if not isinstance(value,str) or not _PATTERN.fullmatch(value): raise ValueError("version must be MAJOR.MINOR.PATCH")
    return tuple(map(int,value.split(".")))
def next_version(value, part="patch"):
    major,minor,patch=parse_version(value)
    if part=="major": return f"{major+1}.0.0"
    if part=="minor": return f"{major}.{minor+1}.0"
    if part=="patch": return f"{major}.{minor}.{patch+1}"
    raise ValueError("part must be major, minor or patch")
