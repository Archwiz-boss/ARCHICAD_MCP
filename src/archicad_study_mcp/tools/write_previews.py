"""Project-bound, process-local previews for writes that require confirmation."""

from contextlib import contextmanager
from threading import Lock
from uuid import uuid4

from archicad_study_mcp.archicad.common import ArchicadDataError

MAX_PENDING_PREVIEWS = 256
STALE_PREVIEW = (
    "The plan_token is used, unknown, or no longer matches the project, port, commands or model. "
    f"An older preview may have been evicted at the limit of {MAX_PENDING_PREVIEWS} pending previews. "
    "Check the model for previous changes, then preview again and ask for confirmation."
)
CHECK_MODEL = (
    "The preview has been used. Check the model for changes before running a new preview and asking "
    "for confirmation again."
)
SINGLE_USE_NOTE = " The plan_token can be used for one apply only, with the same settings as this preview."
SHOWN_IDENTIFIERS = 50


class PreviewInputError(ArchicadDataError):
    """A request needs corrected input or explicit confirmation before it can proceed."""


class PreviewTokens:
    """Keep a bounded set of pending previews and atomically claim one for dispatch."""

    def __init__(self):
        self._pending: dict[str, tuple] = {}
        self._lock = Lock()

    def issue(self, fingerprint: tuple) -> str:
        token = uuid4().hex
        with self._lock:
            if len(self._pending) >= MAX_PENDING_PREVIEWS:
                del self._pending[next(iter(self._pending))]
            self._pending[token] = fingerprint
        return token

    def require(self, token: str) -> None:
        with self._lock:
            if token not in self._pending:
                raise ArchicadDataError(STALE_PREVIEW)

    def pending(self, token: str) -> tuple | None:
        with self._lock:
            return self._pending.get(token)

    def discard(self, token: str) -> None:
        with self._lock:
            self._pending.pop(token, None)

    def consume(self, token: str, fingerprint: tuple, *, confirmation_error: str | None = None) -> None:
        with self._lock:
            if self._pending.get(token) != fingerprint:
                self._pending.pop(token, None)
                raise ArchicadDataError(STALE_PREVIEW)
            if confirmation_error is not None:
                raise PreviewInputError(confirmation_error)
            del self._pending[token]


def project_identity(gw, port) -> tuple:
    info = gw.tapir(port, "GetProjectInfo", {})
    if (not isinstance(info, dict) or not isinstance(info.get("isUntitled"), bool)
            or not isinstance(info.get("isTeamwork"), bool)):
        raise ArchicadDataError("Archicad did not return the current project identity. Preview again.")
    location, path, name = (info.get(key) for key in ("projectLocation", "projectPath", "projectName"))
    if info["isUntitled"] or not (location or (path and not info["isTeamwork"])):
        raise ArchicadDataError("Archicad did not provide a stable project identity. Open a saved project "
                                "whose location Archicad can read, then preview again.")
    return info["isTeamwork"], location, path, name


# Keep the dedicated tools' pending previews separate from the batch tool's limit.
_dedicated_previews = PreviewTokens()


def _fingerprint(gw, port, project, plan_fingerprint) -> tuple:
    if project_identity(gw, port) != project:
        raise ArchicadDataError(STALE_PREVIEW)
    return port, project, plan_fingerprint


def issue_preview(gw, port, project, plan_fingerprint) -> str:
    return _dedicated_previews.issue(_fingerprint(gw, port, project, plan_fingerprint))


class PreviewApplication:
    """One apply: claims the preview, then tracks which writes Archicad answered, so a failure can say so."""

    def __init__(self, gw, port, token):
        self._gw, self._port, self._token = gw, port, token
        self._project = project_identity(gw, port)
        self.used = False
        self._total = self._batch = self._unanswered = self._refused = 0
        self._confirmed: list[str] = []

    def previewed(self):
        """What the preview was issued for, so a refusal can name what changed. None if it is used, unknown or belongs
        to another port or project. Only consume() decides whether the write may go out."""
        port, project, plan_fingerprint = _dedicated_previews.pending(self._token) or (None, None, None)
        return plan_fingerprint if (port, project) == (self._port, self._project) else None

    def consume(self, plan_fingerprint, *, writes: int, confirmation_error=None) -> None:
        """Claim the preview for a number of writes. Nothing may be dispatched before this returns."""
        fingerprint = _fingerprint(self._gw, self._port, self._project, plan_fingerprint)
        _dedicated_previews.consume(self._token, fingerprint, confirmation_error=confirmation_error)
        self._total, self.used = writes, True

    def sending(self, items: int) -> None:
        """Call just before a batch goes out: until it is answered, its result is unknown."""
        self._batch += 1
        self._unanswered = items

    def answered(self, identifier: str | None) -> None:
        """Record one answer of the current batch; None if Archicad did not confirm that item."""
        self._unanswered -= 1
        if identifier:
            self._confirmed.append(identifier)
        else:
            self._refused += 1

    def report(self) -> str:
        done, shown = len(self._confirmed), self._confirmed[:SHOWN_IDENTIFIERS]
        text = f"Confirmed as written: {done} of {self._total}"
        if shown:
            text += f" ({', '.join(shown)}"
            text += f"; {done - len(shown)} more identifiers omitted)" if done > len(shown) else ")"
        text += "."
        if self._refused:
            text += f" Answered with an error or without confirmation: {self._refused}."
        if self._unanswered:
            text += (f" Result unknown: batch {self._batch}, {self._unanswered} item(s), which may or may not "
                     "have been written.")
        not_sent = self._total - done - self._refused - self._unanswered
        if not_sent:
            text += f" Not sent: {not_sent}."
        elif not self._unanswered:
            text += " Every item was answered; the read-back is incomplete."
        return text


@contextmanager
def apply_preview(gw, port, token):
    """Rebuild the plan inside the scope and claim it just before the first side effect."""
    _dedicated_previews.require(token)
    run = None
    try:
        run = PreviewApplication(gw, port, token)
        yield run
    except Exception as error:
        if run is not None and run.used:
            raise ArchicadDataError(f"The write or read-back did not complete. {run.report()} {CHECK_MODEL} "
                                    f"{type(error).__name__}: {error}") from error
        if isinstance(error, ArchicadDataError) and not isinstance(error, PreviewInputError):
            _dedicated_previews.discard(token)
        raise


def with_preview_result(result: dict) -> dict:
    if not result["success"]:
        result["note"] += " " + CHECK_MODEL
    return result
