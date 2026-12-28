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
SINGLE_USE_NOTE = " The plan_token can be used for one apply only."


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


@contextmanager
def apply_preview(gw, port, token):
    """Rebuild the plan inside the scope and claim it just before the first side effect."""
    _dedicated_previews.require(token)
    used = False
    try:
        project = project_identity(gw, port)

        def consume(plan_fingerprint, *, confirmation_error=None):
            nonlocal used
            fingerprint = _fingerprint(gw, port, project, plan_fingerprint)
            _dedicated_previews.consume(token, fingerprint, confirmation_error=confirmation_error)
            used = True

        yield consume
    except Exception as error:
        if used:
            raise ArchicadDataError(f"The write or read-back did not complete. {CHECK_MODEL} "
                                    f"{type(error).__name__}: {error}") from error
        if isinstance(error, ArchicadDataError) and not isinstance(error, PreviewInputError):
            _dedicated_previews.discard(token)
        raise


def with_preview_result(result: dict) -> dict:
    if not result["success"]:
        result["note"] += " " + CHECK_MODEL
    return result
