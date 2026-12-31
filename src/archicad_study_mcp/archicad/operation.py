"""Operation type of a door or window, and the natural smoke exhaust factor that goes with it.

Method: domain/exterior-openings-review-archicad.md, section 主人的決定 A. The factors are a project decision, not law.
The keywords are the upstream table and the owner's additions listed there. Whenever a type cannot be told apart with
certainty the factor is None, for the user to decide.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway

# type: (name in the method, the owner's factor, English words, Chinese words). The words are whole English words.
TYPES: dict[str, tuple[str, float, tuple[str, ...], tuple[str, ...]]] = {
    "casement": ("推開／平開窗", 1.0, ("casements?", "pivots?", "tilt"), ("推開", "平開", "側開", "樞軸", "內倒內開")),
    "sliding": ("橫拉窗", 0.5, ("sliding", "hung"), ("橫拉", "推拉", "上下拉")),
    "awning": ("推射／上懸／外推窗", 1.0, ("awnings?", "hoppers?", "projected"), ("推射", "上懸", "外推", "下懸")),
    "louver": ("百葉", 0.5, ("louvers?", "louvres?", "louvered", "louvred"), ("百葉",)),
    "fixed": ("固定窗", 0.0, ("fixed", "picture"), ("固定", "景觀")),
}

_SEPARATORS = re.compile(r"[\s\-_/.,、。+&()\[\]【】{}:;|*#=~]+")
# A name with one of these is a folding, combined or door-like part, whatever else it says. 門窗 is the general term.
_ALWAYS_UNKNOWN_ZH = re.compile(r"組合|折疊|摺疊|折合|折窗|門(?!窗)")
_ALWAYS_UNKNOWN_EN = re.compile(r"(?<![a-z])(folding|bi ?fold|accordion|combination|doors?|tilt (?:and )?slide)(?![a-z])")
# Words next to a keyword that turn it into something else than the way the sash opens.
_EN_BEFORE = ("with ", "non ", "not ")
_EN_AFTER = re.compile(r" (screens?|shutters?|blinds?|grilles?|grill|bars?|sill)(?![a-z])")
_ZH_BEFORE = ("附", "附有", "附加", "非", "不", "無")
_ZH_RULES = {  # word: (not after these, not before these)
    "推開": (("不可", "不能", "無法"), ()),
    "推射": (("不可", "不能", "無法"), ()),
    "平開": (("水",), ()),
    "側開": ((), ("口",)),
    "百葉": (("內置", "內藏", "中置", "中空"), ("簾", "捲", "卷")),
    "外推": (("陽台", "陽臺"), ("陽台", "陽臺")),
    "上下拉": ((), ("簾",)),
    "上懸": ((), ("吊", "掛")),
    "下懸": ((), ("吊", "掛")),
}
# These words count only where they clearly name the window or its operation.
_WINDOW = r"窗(?![台臺簾花框紗])"
_PUSH_WINDOW = re.compile(rf"$|[0-9]|(?:式)?(?:{_WINDOW}|扇)(?!把手|五金|配件|鉸鏈|鎖)|式$")
_ZH_MUST_PRECEDE = {
    "推開": _PUSH_WINDOW,
    "推射": _PUSH_WINDOW,
    "固定": re.compile(rf"$|[0-9]|{_WINDOW}|扇|玻璃|式(?:$|{_WINDOW}|扇|玻璃)"),
    "景觀": re.compile(rf"$|[0-9]|{_WINDOW}"),
}
_ALL_ZH = tuple(w for t in TYPES.values() for w in t[3])


def _listed(words: list[tuple[str, str]], factors: dict[str, float]) -> str:
    return ", ".join(f"{word!r} ({kind} {factors[kind]:g})" for kind, word in words)


@dataclass(frozen=True)
class Typed:
    """What was judged about one opening. kind and factor are None together: unknown, never 0 or 1."""
    kind: str | None = None
    factor: float | None = None
    basis: str | None = None  # designated, property, classification or libpart_name
    matched: tuple[str, ...] = ()
    value: str | None = None  # the property or classification value that was read
    reason: str | None = None  # why it is unknown


def from_text(text: str | None, factors: dict[str, float]) -> Typed:
    """Judge a library part name, or a property or classification value, by the words of the method."""
    norm = unicodedata.normalize("NFKC", text or "").casefold()
    spaced = " " + _SEPARATORS.sub(" ", norm).strip() + " "
    compact = _SEPARATORS.sub("", norm)
    if block := _ALWAYS_UNKNOWN_ZH.search(compact) or _ALWAYS_UNKNOWN_EN.search(spaced):
        return Typed(matched=(block.group(0),),
                     reason=f"{block.group(0)!r} means a door, a folding or a combined window: the user decides")
    hits: list[tuple[str, str]] = []  # (type, word as found)
    unclear: list[str] = []
    for kind, (_, _, english, chinese) in TYPES.items():
        for pattern in english:
            for m in re.finditer(rf"(?<![a-z])(?:{pattern})(?![a-z])", spaced):
                before, word = spaced[:m.start()], m.group(0)
                if (before.endswith(_EN_BEFORE) or _EN_AFTER.match(spaced, m.end())
                        or (word == "hung" and before.endswith(("top ", "side ", "bottom ")))
                        or (word == "picture" and spaced.startswith(" frame", m.end()))):
                    unclear.append(word)
                else:
                    hits.append((kind, word))
        for word in chinese:
            for m in re.finditer(word, compact):
                before, after = compact[:m.start()], compact[m.end():]
                not_after, not_before = _ZH_RULES.get(word, ((), ()))
                only = _ZH_MUST_PRECEDE.get(word)
                if (before.endswith(_ZH_BEFORE + not_after) or after.startswith(("紗",) + not_before)
                        or (only and not (only.match(after) or after.startswith(_ALL_ZH)))):
                    unclear.append(word)
                else:
                    hits.append((kind, word))
    words = tuple(dict.fromkeys(word for _, word in hits))
    if unclear:
        return Typed(matched=tuple(dict.fromkeys(unclear + list(words))),
                     reason=f"the way {', '.join(map(repr, dict.fromkeys(unclear)))} is used does not tell how the "
                            "window opens")
    if not hits:
        return Typed(reason="no word of the method's table in the text")
    if len({factors[kind] for kind, _ in hits}) > 1:
        return Typed(matched=words,
                     reason=f"matches types with different factors: {_listed(list(dict.fromkeys(hits)), factors)}")
    kinds = [k for k in TYPES if any(k == kind for kind, _ in hits)]
    return Typed("+".join(kinds), factors[kinds[0]], matched=words)


def label(kind: str | None) -> str | None:
    return None if kind is None else " + ".join(TYPES[k][0] for k in kind.split("+"))


# ---------------------------------------------------------------- what the user gives in this call

def _type_list() -> str:
    return ", ".join(f"{k} ({v[0]})" for k, v in TYPES.items())


def _check_type(kind: Any, where: str) -> str:
    if kind not in TYPES:
        raise ac.ArchicadDataError(f"Unknown operation type {kind!r} in {where}. Use one of: {_type_list()}.")
    return kind


def factor_table(given: dict[str, float] | None) -> tuple[dict[str, float], list[dict]]:
    """The factor of every type and, for the answer, where each came from."""
    factors = {k: v[1] for k, v in TYPES.items()}
    for kind, value in (given or {}).items():
        _check_type(kind, "operation_factors")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ac.ArchicadDataError(f"The factor of {kind!r} must be a number from 0 to 1, not {value!r}.")
        factors[kind] = float(value)
    used = [{"type": k, "label": TYPES[k][0], "factor": factors[k],
             "source": "given in this call" if k in (given or {}) else "owner default (主人的決定 A, not law)"}
            for k in TYPES]
    return factors, used


def value_map(given: dict[str, str] | None) -> dict[str, str] | None:
    """The user's table of property or classification values, matched without case and full-width differences."""
    if given is None:
        return None
    out: dict[str, str] = {}
    for value, kind in given.items():
        key = _value_key(value)
        _check_type(kind, "type_value_map")
        if out.setdefault(key, kind) != kind:
            raise ac.ArchicadDataError(f"type_value_map gives {value!r} two different types.")
    if not out:
        raise ac.ArchicadDataError("type_value_map is empty.")
    return out


def _value_key(value: Any) -> str:
    return unicodedata.normalize("NFKC", str(value)).strip().casefold()


def designations(given: dict[str, str] | None, openings: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """{opening GUID: (type, key as given)} for openings designated by GUID or Element ID. openings are the doors and
    windows of the story. A key that names none of them, or several, is refused."""
    out: dict[str, tuple[str, str]] = {}
    for key, kind in (given or {}).items():
        _check_type(kind, "opening_types")
        hit = opening_of(key, openings, "opening_types")
        if out.get(hit, (kind, key))[0] != kind:
            raise ac.ArchicadDataError(f"opening_types gives opening {hit} two different types.")
        out[hit] = (kind, key)
    return out


def opening_of(key: str, openings: dict[str, dict], parameter: str) -> str:
    """The GUID of the one door or window of the story that key (GUID or Element ID) names; refused otherwise."""
    if ac.GUID_RE.match(key.strip()):
        hits = [g for g in openings if g.lower() == key.strip().lower()]
    else:
        hits = [g for g, o in openings.items() if key and o.get("id") == key]
    if not hits:
        raise ac.ArchicadDataError(f"{parameter}: no door or window of this story has the GUID or Element ID "
                                   f"{key!r}. Openings of other stories cannot be designated here.")
    if len(hits) > 1:
        listed = "; ".join(f"{g} ({openings[g].get('type')}, {openings[g].get('libpart')})" for g in hits[:20])
        raise ac.ArchicadDataError(f"{parameter}: {len(hits)} openings of this story have the Element ID {key!r}; "
                                   f"give the GUID instead. Candidates: {listed}")
    return hits[0]


# ---------------------------------------------------------------- property and classification values

def property_texts(gw: ArchicadGateway, port: int, ref: str, guids: list[str]) -> dict[str, tuple[str | None, str | None]]:
    """{guid: (value or None when empty, why it could not be read)}."""
    prop = ac.resolve_property(gw, port, ref, {})["guid"]
    out = {}
    for gid, cells in zip(guids, ac.property_values(gw, port, guids, [prop], availability=True)):
        value = ac.value_or_error(cells[0])
        if ac.is_unreadable(value):
            out[gid] = (None, str(value["error"]))
        else:
            out[gid] = (None if value is None or not str(value).strip() else str(value), None)
    return out


def classification_texts(gw: ArchicadGateway, port: int, system: str,
                         guids: list[str]) -> dict[str, tuple[tuple[str, str] | None, str | None]]:
    """{guid: ((item ID, item name) or None when unclassified, why it could not be read)}."""
    systems = gw.official(port, "API.GetAllClassificationSystems", {}).get("classificationSystems") or []
    hits = [s for s in systems if s.get("name") == system] or \
           [s for s in systems if (s.get("name") or "").casefold() == system.casefold()]
    if len(hits) != 1:
        raise ac.ArchicadDataError(f"Classification system {system!r} {'is ambiguous' if hits else 'not found'}. "
                                   f"Candidates: {[s.get('name') for s in (hits or systems)][:30]}")
    sid = hits[0]["classificationSystemId"]
    items: dict[str, tuple[str, str]] = {}
    stack = list(gw.official(port, "API.GetAllClassificationsInSystem",
                             {"classificationSystemId": sid}).get("classificationItems") or [])
    while stack:
        item = stack.pop().get("classificationItem") or {}
        guid = (item.get("classificationItemId") or {}).get("guid")
        if guid:
            items[guid.lower()] = (item.get("id") or "", item.get("name") or "")
        stack.extend(item.get("children") or [])
    out: dict[str, tuple[tuple[str, str] | None, str | None]] = {}
    for part in ac.chunks(guids):
        rows = gw.official(port, "API.GetClassificationsOfElements", {
            "elements": [ac.eid(g) for g in part],
            "classificationSystemIds": [{"classificationSystemId": sid}],
        }).get("elementClassifications") or []
        if len(rows) != len(part):
            raise ac.ArchicadDataError("GetClassificationsOfElements results not aligned with the input.")
        for gid, row in zip(part, rows):
            cells = row.get("classificationIds") or []
            cell = cells[0] if len(cells) == 1 else {}
            if "classificationId" not in cell:
                out[gid] = (None, ac.error_text(row) or ac.error_text(cell) or "no answer for the element")
                continue
            item = (cell["classificationId"].get("classificationItemId") or {}).get("guid")
            if not item or not item.strip("0-"):
                out[gid] = (None, None)
            elif item.lower() in items:
                out[gid] = (items[item.lower()], None)
            else:
                out[gid] = (None, "the classification item is not in the system")
    return out


def _from_value(texts: tuple[str, ...], mapping: dict[str, str] | None, factors: dict[str, float]) -> Typed:
    """texts are the ways one value can be written: a property value, or the ID and the name of a classification."""
    if mapping is not None:
        kinds = {mapping[_value_key(t)] for t in texts if _value_key(t) in mapping}
        if len(kinds) == 1:
            kind = kinds.pop()
            return Typed(kind, factors[kind], matched=tuple(t for t in texts if _value_key(t) in mapping))
        return Typed(reason="the value is not in type_value_map" if not kinds else
                            "the ID and the name of the classification map to different types")
    return from_text(" / ".join(t for t in texts if t), factors)


def judge(opening: dict, factors: dict[str, float], designated: tuple[str, str] | None, source: str | None,
          read: tuple[Any, str | None] | None, mapping: dict[str, str] | None) -> Typed:
    """One opening, in the order of the method: designated, then the property or classification value, then the library
    part name. read is what property_texts or classification_texts gave for it."""
    if designated:
        kind, key = designated
        return Typed(kind, factors[kind], "designated", (key,))
    if opening.get("type") == "Door":
        return Typed(reason="a door: its operation type has to be designated per opening")
    note = None
    if source:
        value, error = read or (None, "no answer for the element")
        if error:
            return Typed(basis=source, reason=f"the {source} could not be read: {error}")
        if value is not None:
            texts = value if isinstance(value, tuple) else (value,)
            t = _from_value(texts, mapping, factors)
            return Typed(t.kind, t.factor, source, t.matched, " ".join(x for x in texts if x), t.reason)
        note = f"the {source} is empty"
    t = from_text(opening.get("libpart"), factors)
    reason = t.reason if note is None or t.reason is None else f"{note}; {t.reason}"
    return Typed(t.kind, t.factor, "libpart_name" if t.kind or t.matched else None, t.matched, None, reason)


# ---------------------------------------------------------------- per zone

def add_effective(zone: dict, typed: dict[str, Typed], required_ratio: float | None) -> None:
    """Add to one zone record of get_exterior_openings_by_zone the type of every opening and the effective area in the
    height band. The sum and the ratio of the zone stay empty while any part of them is unknown."""
    unknown, parts, band_missing = [], [], 0
    unknown_affecting_area = 0
    for row in zone["openings"]:
        t = typed[row["guid"]]
        band = row.get("band_area_m2")
        effective = None if band is None or t.factor is None else band * t.factor
        reason = t.reason
        if t.factor is None:
            if band == 0:
                effective = 0.0
                reason = f"{reason}. This opening is outside the height band and does not affect effective area."
            else:
                unknown_affecting_area += 1
        row |= {"operation_type": t.kind, "operation_type_label": label(t.kind), "factor": t.factor,
                "factor_basis": t.basis, "matched": list(t.matched), "basis_value": t.value,
                "unknown_reason": reason, "effective_area_m2": effective}
        band_missing += band is None
        if effective is not None:
            parts.append(effective)
        if t.factor is None:
            unknown.append({"guid": row["guid"], "id": row.get("id"), "type": row.get("type"),
                            "libpart": row.get("libpart"), "band_area_m2": band, "reason": reason})
    top_read = zone.get("zone_top_m") is not None
    why = []
    if not top_read:
        why.append("the zone top was not read")
    if unknown_affecting_area:
        why.append(f"{unknown_affecting_area} openings have no known operation type and may affect effective area")
    if band_missing:
        why.append(f"{band_missing} openings have no band area")
    known = sum(parts) if top_read and (parts or not zone["openings"]) else None
    total = None if why else known
    area = zone.get("polygon_area_m2")
    zone |= {"effective_area_m2": total, "effective_area_is_complete": not why,
             "effective_area_known_part_m2": known, "effective_area_missing_because": why,
             "effective_ratio": total / area if area and total is not None else None,
             "unknown_openings_count": len(unknown), "unknown_openings": unknown,
             "unknown_openings_affecting_effective_area_count": unknown_affecting_area}
    if required_ratio is not None:
        ratio = zone["effective_ratio"]
        zone["effective_below_required"] = None if ratio is None else ratio < required_ratio
    if why:
        zone["warnings"].append(f"effective_area_m2 is left empty, not zero: {'; '.join(why)}. "
                                "effective_area_known_part_m2 is only a part of the zone, not its effective area.")


def check_ratio(value: float | None) -> None:
    if value is not None and not (math.isfinite(value) and value > 0):
        raise ac.ArchicadDataError("required_effective_ratio must be a positive number, for example 0.02.")
