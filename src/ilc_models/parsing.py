"""Fast parsing of leagues."""

import contextlib
import gc
import json
import threading
from collections.abc import Generator

from pydantic import TypeAdapter, ValidationError

from .league import League

_leagues = TypeAdapter(list[League])

# Shared by all users of `gc_paused`, so that overlapping pauses don't undo each other
_gc_lock = threading.Lock()
_gc_pauses = 0
_gc_was_enabled = False


@contextlib.contextmanager
def gc_paused() -> Generator[None]:
    """Pause cyclic garbage collection while building many objects.

    Creating a `League` allocates enough objects to trigger repeated full
    collections, which find nothing to free. Wrap the construction in this
    context manager to avoid them, e.g. when building leagues from dicts.

    Collection is disabled for the whole process, including other threads. It
    is re-enabled when the last overlapping pause ends, and only if it was
    enabled when the first one began, even if an exception is raised. Don't
    `await` inside the block, as collection stays paused until it exits.

    Yields:
        Nothing.
    """
    global _gc_pauses, _gc_was_enabled
    with _gc_lock:
        if not _gc_pauses:
            _gc_was_enabled = gc.isenabled()
            gc.disable()
        _gc_pauses += 1
    try:
        yield
    finally:
        with _gc_lock:
            _gc_pauses -= 1
            if not _gc_pauses and _gc_was_enabled:
                gc.enable()


def parse_leagues(data: str | bytes | bytearray) -> list[League]:
    """Parse a JSON list of leagues.

    A faster equivalent of `[League(**doc) for doc in json.loads(data)]`, giving
    the same leagues and raising the same exceptions. Garbage collection is
    paused while parsing; see `gc_paused`.

    Args:
        data: JSON array of league objects, e.g. the body of an API response.

    Returns:
        The leagues, in the order given.

    Raises:
        ValidationError: If a league is not valid.
        ValueError: If `data` is not valid JSON.
        TypeError: If an item in the array is not an object.
    """
    with gc_paused():
        with contextlib.suppress(ValidationError):
            return _leagues.validate_json(data)

        # JSON validation words its errors differently, so for invalid input
        # start again the slow way to raise exactly what `League(**doc)` would
        return [League(**doc) for doc in json.loads(data)]
