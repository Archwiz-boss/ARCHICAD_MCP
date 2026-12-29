"""What an apply says about Archicad's undo. Archicad keeps every batch that wrote something as its own undo step, and no
step for a batch in which every item was refused."""

from __future__ import annotations

from typing import Iterable

from archicad_study_mcp.archicad import common as ac

NOT_ATOMIC = "Writes are not atomic. Undo in Archicad (Ctrl+Z) if the result is not wanted."


def undo_steps(wrote: Iterable[bool], batch_size: int) -> int:
    """The number of batches that wrote something. wrote says for every item sent, in order, whether it was written."""
    return sum(any(part) for part in ac.chunks(list(wrote), batch_size))


def undo_note(steps: int, what: str) -> str:
    if steps <= 1:
        return NOT_ATOMIC
    return (f"Writes are not atomic. The {what} went out in several batches and each is its own undo step. Press Undo "
            f"(Ctrl+Z) {steps} times in Archicad if the result is not wanted: pressed once, it only takes back the "
            "last batch.")
