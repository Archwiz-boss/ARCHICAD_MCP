"""Story (floor) name parsing and ordering.

Method: domain/floor-level-ordering.md. Rules are fixed and never depend on
which other names are in the same batch.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Category = Literal["foundation", "basement", "above", "roof", "unresolved"]
_CATEGORY_ORDER = {"foundation": 0, "basement": 1, "above": 2, "roof": 3, "unresolved": 4}

_PREFIX = re.compile(r"^([A-Za-z]{1,2})-(.+)$")
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


@dataclass(frozen=True)
class ParsedFloor:
    original: str
    building: str | None
    normalized: str | None  # standard token after preprocessing, e.g. "B1F"
    category: Category
    value: float | None

    @property
    def sort_key(self) -> tuple:
        return (_CATEGORY_ORDER[self.category], self.value if self.value is not None else 0.0,
                self.building or "", self.original)

    @property
    def label(self) -> str:
        names = {"foundation": "基礎", "basement": "地下", "above": "地上", "roof": "屋突", "unresolved": "未解析"}
        return names[self.category]


def _cn_to_int(s: str) -> int | None:
    if not s or any(ch not in _CN_DIGITS and ch != "十" for ch in s):
        return None
    if "十" not in s:
        return _CN_DIGITS[s] if len(s) == 1 else None
    tens, _, ones = s.partition("十")
    t = _CN_DIGITS.get(tens, None) if tens else 1
    o = _CN_DIGITS.get(ones, None) if ones else 0
    if t is None or o is None:
        return None
    return t * 10 + o


def _replace_cn_numbers(s: str) -> str:
    return re.sub(r"[零一二兩三四五六七八九十]+", lambda m: str(v) if (v := _cn_to_int(m.group(0))) is not None else m.group(0), s)


def preprocess(token: str) -> str:
    """Optional normalisation of free-form names into standard tokens (domain: 輸入前處理)."""
    s = _replace_cn_numbers(token)
    s = re.sub(r"^地下(\d+)[層樓]$", r"B\1F", s)
    s = re.sub(r"^屋突(\d+)[層樓]$", r"R\1F", s)
    s = re.sub(r"^(\d+)層$", r"\1F", s)
    if re.fullmatch(r"(屋頂|屋突)([層樓]|平面)?", s):
        s = "RF"
    s = re.sub(r"^B(\d+)FL$", r"B\1F", s, flags=re.I)
    s = re.sub(r"^(\d+)FL$", r"\1F", s, flags=re.I)
    s = re.sub(r"^FL(\d+)$", r"\1F", s, flags=re.I)
    s = re.sub(r"^R(\d+)$", r"R\1F", s, flags=re.I)
    return s


def _classify(token: str) -> tuple[Category, float | None, str | None]:
    t = token.replace(" ", "").replace("_", "").replace("樓", "F").upper()
    if t in ("FN", "BS"):
        return "foundation", 0.0 if t == "FN" else 0.5, t
    if m := re.fullmatch(r"B0*(\d+)F?", t):
        n = int(m.group(1))
        return "basement", -float(n), f"B{n}F"
    if m := re.fullmatch(r"0*(\d+)MF", t):
        n = int(m.group(1))
        return "above", n + 0.5, f"{n}MF"
    if m := re.fullmatch(r"0*(\d+)F", t):
        n = int(m.group(1))
        return "above", float(n), f"{n}F"
    if m := re.fullmatch(r"R0*(\d+)F", t):
        n = int(m.group(1))
        return "roof", float(n), f"R{n}F"
    if t == "RF":
        return "roof", 10_000.0, "RF"
    return "unresolved", None, None


def parse_floor(name: str, use_preprocess: bool = True) -> ParsedFloor:
    raw = name.strip()
    building = None
    rest = raw
    if m := _PREFIX.match(raw):
        building, rest = m.group(1).upper(), m.group(2)
    token = preprocess(rest) if use_preprocess else rest
    category, value, normalized = _classify(token)
    return ParsedFloor(raw, building, normalized, category, value)


def sort_names(names: list[str], use_preprocess: bool = True) -> list[ParsedFloor]:
    return sorted((parse_floor(n, use_preprocess) for n in names), key=lambda p: p.sort_key)
