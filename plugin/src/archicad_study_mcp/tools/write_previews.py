"""Project-bound, process-local previews for writes that require confirmation."""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

from archicad_study_mcp.archicad.common import ArchicadDataError

MAX_PENDING_PREVIEWS = 256
MAX_CANCELLED_PREVIEWS = 256
STALE_PREVIEW = (
    "The plan_token is used, unknown (including after a server restart), or no longer matches the tool, project, port, or model. "
    f"An older preview may have been evicted at the limit of {MAX_PENDING_PREVIEWS} pending previews. "
    "Check the model for previous changes, then preview again and ask for confirmation."
)
CANCELLED = (
    "An identical preview was applied first, so this plan_token was cancelled and this call wrote nothing. {first} "
    "To do the same thing once more, check the model, preview again and ask the user for confirmation."
)
CHECK_MODEL = (
    "The preview has been used. Check the model for changes before running a new preview and asking "
    "for confirmation again."
)
SINGLE_USE_NOTE = " After the user confirms, apply with the same port and this single-use plan_token."
SHOWN_IDENTIFIERS = 50
TEAMWORK_WARNING = (
    "This is a Teamwork project. The write tools have not been tested live in a Teamwork project. Elements reserved by "
    "someone else, or not reserved at all, may fail to be written. Before confirming, make sure the elements to change "
    "are reserved; after the write, check the result before sending the changes (Send). Always tell the user this "
    "warning before asking for confirmation; do not leave it out."
)
# Whether the project read by the preview that is running is a Teamwork project. Set by project_identity.
_in_teamwork: ContextVar[bool] = ContextVar("in_teamwork", default=False)


class PreviewInputError(ArchicadDataError):
    """A request needs corrected input or explicit confirmation before it can proceed."""


@dataclass(frozen=True, eq=False)
class StoredPreview:
    tool: str
    port: int
    project: tuple
    inputs: tuple
    plan: object


@dataclass
class WriteOutcome:
    """How far the apply that claimed a preview got. Counts items; closed once that apply can send nothing more. Items
    count as sent from just before the call, which can still fail on the way: only an answer shows that they arrived."""

    total: int = 0
    sent: int = 0
    confirmed: int = 0
    refused: int = 0
    closed: bool = False

    def __str__(self) -> str:
        if not self.total:
            return "The first one had nothing to change, so nothing was sent to Archicad for it."
        if not self.closed:
            return ("The first one is still running and part of it may have been written." if self.sent else
                    "The first one is still running and has not sent anything to Archicad yet.")
        if not self.sent:
            return "The first one was stopped before anything was sent to Archicad, so it wrote nothing either."
        if self.confirmed == self.total:
            return "The first one has been written."
        if self.confirmed:
            return (f"Only {self.confirmed} of {self.total} item(s) of the first one are confirmed as written; the others "
                    "were refused, not sent, or their result is unknown.")
        if self.refused == self.sent:
            return "The first one was sent, and Archicad confirmed none of it as written."
        return "Sending the first one was started, but its result is unknown: it may or may not have been written."


def _identical(a: StoredPreview, b: StoredPreview) -> bool:
    """Whether two previews would write the same thing. A batch bound to the current story keeps that story outside the
    comparison of its plan, so it is compared here."""
    return ((a.tool, a.port, a.project) == (b.tool, b.port, b.project) and a.plan == b.plan
            and getattr(a.plan, "story", None) == getattr(b.plan, "story", None))


class PreviewTokens:
    """Keep a bounded set of pending previews and atomically claim one for dispatch. Claiming one cancels the pending
    previews identical to it. Each cancelled token is remembered, also bounded, with the outcome of the claimed one, to
    give the reason later."""

    def __init__(self):
        self._pending: dict[str, StoredPreview] = {}
        self._cancelled: dict[str, WriteOutcome] = {}
        self._lock = Lock()

    def issue(self, preview: StoredPreview) -> str:
        snapshot = deepcopy(preview)
        token = uuid4().hex
        with self._lock:
            if len(self._pending) >= MAX_PENDING_PREVIEWS:
                del self._pending[next(iter(self._pending))]
            self._pending[token] = snapshot
        return token

    def require(self, token: str) -> StoredPreview:
        with self._lock:
            preview = self._pending.get(token)
            if preview is None:
                raise self._refusal(token)
            return preview

    def cancelled(self, token: str) -> bool:
        with self._lock:
            return token in self._cancelled

    def refusal(self, token: str) -> ArchicadDataError:
        with self._lock:
            return self._refusal(token)

    def _refusal(self, token: str) -> ArchicadDataError:
        first = self._cancelled.get(token)
        return ArchicadDataError(STALE_PREVIEW if first is None else CANCELLED.format(first=first))

    def discard(self, token: str) -> None:
        with self._lock:
            self._pending.pop(token, None)

    def consume(self, token: str, preview: StoredPreview, outcome: WriteOutcome, *,
                confirmation_error: str | None = None) -> None:
        with self._lock:
            if self._pending.get(token) is not preview:
                raise self._refusal(token)
            if confirmation_error is not None:
                raise PreviewInputError(confirmation_error)
            del self._pending[token]
            for other in [key for key, pending in self._pending.items() if _identical(pending, preview)]:
                del self._pending[other]
                self._cancelled[other] = outcome
            while len(self._cancelled) > MAX_CANCELLED_PREVIEWS:
                del self._cancelled[next(iter(self._cancelled))]


def project_identity(gw, port) -> tuple:
    info = gw.tapir(port, "GetProjectInfo", {})
    if (not isinstance(info, dict) or not isinstance(info.get("isUntitled"), bool)
            or not isinstance(info.get("isTeamwork"), bool)):
        raise ArchicadDataError("Archicad did not return the current project identity. Preview again.")
    location, path, name = (info.get(key) for key in ("projectLocation", "projectPath", "projectName"))
    if info["isUntitled"] or not (location or (path and not info["isTeamwork"])):
        raise ArchicadDataError("Archicad did not provide a stable project identity. Open a saved project "
                                "whose location Archicad can read, then preview again.")
    _in_teamwork.set(info["isTeamwork"])
    return info["isTeamwork"], location, path, name


def run_write_preview(preview, *args, **kwargs) -> dict:
    """Run the preview of a write tool. In a Teamwork project every result carries the warning, with or without a
    plan_token; in a solo project the result is returned as it is."""
    _in_teamwork.set(False)
    result = preview(*args, **kwargs)
    return {"teamwork_warning": TEAMWORK_WARNING} | result if _in_teamwork.get() else result


# Keep the dedicated tools' pending previews separate from the batch tool's limit.
_dedicated_previews = PreviewTokens()


def issue_preview(gw, port, project, tool, inputs, plan, *, store=None) -> str:
    if project_identity(gw, port) != project:
        raise ArchicadDataError(STALE_PREVIEW)
    store = _dedicated_previews if store is None else store
    return store.issue(StoredPreview(tool, port, project, inputs, plan))


class PreviewApplication:
    """One apply: claims the preview, then tracks which writes Archicad answered, so a failure can say so."""

    def __init__(self, gw, port, token, tool, store, preview):
        self._gw, self._port, self._token, self._store = gw, port, token, store
        self._preview = preview
        if (tool, port) != (preview.tool, preview.port):
            raise ArchicadDataError(STALE_PREVIEW)
        self.check_project()
        self.inputs = deepcopy(preview.inputs)
        self.used = False
        self.outcome = WriteOutcome()
        self.sends_later = False  # set by a tool that sends after the scope of apply_preview and then closes the outcome
        self._total = self._batch = self._unanswered = self._refused = 0
        self._confirmed: list[str] = []
        self._unknown: list[tuple[int, int]] = []

    def previewed(self):
        """Return a copy of the original plan for a tool with specific change diagnostics."""
        return deepcopy(self._preview.plan)

    def check_project(self):
        if project_identity(self._gw, self._port) != self._preview.project:
            raise ArchicadDataError(STALE_PREVIEW)

    def consume(self, plan, *, writes: int, confirmation_error=None) -> None:
        """Claim the preview for a number of writes. Nothing may be dispatched before this returns."""
        if self._preview.plan != plan:
            raise ArchicadDataError(STALE_PREVIEW)
        self.check_project()
        self.outcome.total = writes
        self._store.consume(self._token, self._preview, self.outcome, confirmation_error=confirmation_error)
        self._total, self.used = writes, True

    def sending(self, items: int) -> None:
        """Call just before a batch goes out: until it is answered, its result is unknown."""
        self.check_project()
        self.mark_sent(items)

    def mark_sent(self, items: int) -> None:
        """The part of sending() for a tool that has checked the project itself."""
        self.outcome.sent += items
        if self._unanswered:
            self._unknown.append((self._batch, self._unanswered))
        self._batch += 1
        self._unanswered = items

    def answered(self, identifier: str | None) -> None:
        """Record one answer of the current batch; None if Archicad did not confirm that item."""
        self._unanswered -= 1
        if identifier:
            self._confirmed.append(identifier)
            self.outcome.confirmed += 1
        else:
            self._refused += 1
            self.outcome.refused += 1

    def report(self) -> str:
        done, shown = len(self._confirmed), self._confirmed[:SHOWN_IDENTIFIERS]
        text = f"Confirmed as written: {done} of {self._total}"
        if shown:
            text += f" ({', '.join(shown)}"
            text += f"; {done - len(shown)} more identifiers omitted)" if done > len(shown) else ")"
        text += "."
        if self._refused:
            text += f" Answered with an error or without confirmation: {self._refused}."
        unknown = self._unknown + ([(self._batch, self._unanswered)] if self._unanswered else [])
        for batch, count in unknown:
            text += (f" Result unknown: batch {batch}, {count} item(s), which may or may not "
                     "have been written.")
        not_sent = self._total - done - self._refused - sum(count for _, count in unknown)
        if not_sent:
            text += f" Not sent: {not_sent}."
        elif not unknown:
            text += " Every item was answered; the read-back is incomplete."
        return text


@contextmanager
def apply_preview(gw, port, token, tool, *, store=None):
    """Rebuild the plan inside the scope and claim it just before the first side effect."""
    store = _dedicated_previews if store is None else store
    preview = store.require(token)
    run = None
    try:
        run = PreviewApplication(gw, port, token, tool, store, preview)
        yield run
    except Exception as error:
        if run is not None and run.used:
            raise ArchicadDataError(f"The write or read-back did not complete. {run.report()} {CHECK_MODEL} "
                                    f"{type(error).__name__}: {error}") from error
        if isinstance(error, ArchicadDataError) and store.cancelled(token):
            # An identical preview was applied while this one was being checked, which may be what the check ran into.
            raise store.refusal(token) from error
        if isinstance(error, ArchicadDataError) and not isinstance(error, PreviewInputError):
            store.discard(token)
            if "preview again" not in str(error).lower():
                raise ArchicadDataError(f"{error} Preview again and ask for confirmation.") from error
        raise
    finally:
        if run is not None and not run.sends_later:
            run.outcome.closed = True


def with_preview_result(result: dict) -> dict:
    if not result["success"]:
        result["note"] += " " + CHECK_MODEL
    return result
