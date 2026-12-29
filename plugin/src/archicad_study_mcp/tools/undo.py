"""What an apply says about Archicad's undo. Archicad keeps every batch that wrote something as its own undo step, and
normally no step for a batch in which every item was refused."""

from __future__ import annotations

from typing import Any, Iterable

from archicad_study_mcp.archicad import common as ac

NOT_ATOMIC = "Writes are not atomic. Undo in Archicad (Ctrl+Z) if the result is not wanted."


NOTHING_WRITTEN = ("Nothing was written, so there is nothing to undo. Do not press Undo (Ctrl+Z): it would take back earlier "
                   "work.")
# An error does not prove that the model is unchanged: judging from its source code, Tapir can report one after a part of
# the change was made, e.g. the new content of a text.
ALL_REFUSED = ("Writes are not atomic. Archicad refused every item. That normally leaves no undo step, but a refused item can "
               "still have changed: check the model, and look at the name of the step in Edit > Undo before pressing Undo "
               "(Ctrl+Z).")
LEFT_BEHIND = "left in the project"  # Tapir's words for a new element that failed and could not be deleted again


def outcome(answer: Any, done: Any) -> bool | None:
    """What the answer to one item says: True written, False refused, None not known: neither a success nor an error, or an
    error that says that the new element is still there."""
    if done:
        return True
    if LEFT_BEHIND in (ac.error_text(answer) or "").lower():
        return None
    if isinstance(answer, dict) and ("error" in answer or answer.get("success") is False):
        return False
    return None


def undo_steps(wrote: Iterable[bool | None], batch_size: int) -> int:
    """The number of batches that wrote something. wrote gives the outcome of every item sent, in order."""
    return sum(any(part) for part in ac.chunks(list(wrote), batch_size))


def unknown_note(items: int) -> str:
    """Added to a number of undo steps when batches without a confirmed write have items with an unknown result."""
    return (f" The result of {items} item(s) is unknown, so there may be more undo steps than that: check the model, "
            "and look at the name of the step in Edit > Undo before each Undo.") if items else ""


def refused_note(what: str) -> str:
    """Added to a number of undo steps when Archicad refused everything in another batch, which is not counted."""
    return (f" Archicad refused {what}. That normally leaves no undo step, but a refused item can still have changed, so "
            "there may be more undo steps: check the model, and look at the name of the step in Edit > Undo before each "
            "Undo.")


def undo_note(wrote: Iterable[bool | None], batch_size: int, what: str) -> str:
    wrote = list(wrote)
    if not wrote:  # nothing was sent
        return NOTHING_WRITTEN
    steps = undo_steps(wrote, batch_size)
    # in a batch with something written an unknown item adds no step; without, the batch itself may be a step
    silent = [part for part in ac.chunks(wrote, batch_size) if not any(part)]
    unknown = sum(part.count(None) for part in silent)
    refused = sum(None not in part for part in silent)
    if steps > 1:
        note = (f"Writes are not atomic. The {what} went out in several batches and each is its own undo step. Press Undo "
                f"(Ctrl+Z) {steps} times in Archicad if the result is not wanted: pressed once, it only takes back the "
                "last batch.")
    elif steps:
        note = NOT_ATOMIC
    elif unknown:
        return (f"Writes are not atomic. None of the {what} is confirmed as written. The result of {unknown} item(s) is "
                "unknown, so there may be an undo step: check the model, and look at the name of the step in Edit > Undo "
                "before pressing Undo (Ctrl+Z).")
    else:
        return ALL_REFUSED
    return note + unknown_note(unknown) + (refused_note(f"every item of {refused} batch(es)") if refused else "")
