"""Where the wiki backend keeps the team's task list. No tkinter in here.

The backend keeps ``tasks.json`` inside its own checkout, so moving or
re-cloning the wiki leaves the list behind, and cleaning that checkout can
delete it (2026-12-01, while planning to give the wiki its own repository).
It also reads a missing or damaged file as an empty list without saying so,
and its next save writes over the file.

``console.json`` ``"wiki": {"tasks_file": "<full path>.json"}`` gives the
list a fixed place outside any checkout; the console passes it to the
backend as ``TASKS_PATH``. Blank (the default) changes nothing.

Once the list has moved, the old copy is stale. The move is recorded, and
from then on the backend is only started against a configured list that
exists: never silently back on the old copy, and never on a new empty one.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


class TaskListError(OSError):
    """Starting the backend now would lose or fork the task list.

    An OSError so the supervisor reports it like any program that cannot
    start, in the Wiki pane, without stopping the rest of the console."""


def tasks_target(setting) -> tuple[Path | None, str]:
    """The configured task list, or None plus a warning if it is unusable. Pure."""
    text = str((setting or {}).get("tasks_file") or "").strip()
    if not text:
        return None, ""
    path = Path(text)
    if not path.is_absolute() or path.suffix.lower() != ".json":
        return None, ("console.json wiki.tasks_file is ignored: it must be a full path "
                      f"to a .json file, not {text!r}.")
    return path, ""


def count_tasks(data: bytes) -> int | None:
    """Entries the backend would find, or None if it would call the file empty. Pure.

    Matches the backend's reader: a list, or an object with an "items" list,
    and no byte order mark (its JSON parser rejects one)."""
    try:
        loaded = json.loads(data.decode("utf-8"))
    except ValueError:
        return None
    if isinstance(loaded, dict):
        loaded = loaded.get("items")
    return len(loaded) if isinstance(loaded, list) else None


def _checked_count(path: Path, data: bytes) -> int:
    count = count_tasks(data)
    if count is None:
        raise TaskListError(
            f"{path} is not a readable task list. The backend would treat it as empty "
            "and overwrite it, so it was not started. Repair or restore the file, "
            "then press Restart.")
    return count


def _tasks(count: int) -> str:
    return f"{count} task" if count == 1 else f"{count} tasks"


def _write_atomic(path: Path, data: bytes) -> None:
    """Put data at path in one step, so a half-written file never appears there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if Path(temp).read_bytes() != data:
            raise TaskListError(f"The copy written for {path} did not read back the same.")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def moved_to(record: Path) -> str:
    """Where the list was moved, or "" if it never was.

    A record that exists but cannot be read still counts as a move."""
    if not record.exists():
        return ""
    try:
        return str(json.loads(record.read_text(encoding="utf-8"))["moved_to"])
    except (OSError, ValueError, KeyError, TypeError):
        return f"an unknown place (the record {record} is damaged)"


def _remember(record: Path, target: Path) -> None:
    _write_atomic(record, json.dumps({"moved_to": str(target)}).encode("utf-8"))


def prepare_task_list(setting, previous: Path, record: Path) -> tuple[Path | None, str]:
    """Get the task list ready before the backend starts.

    ``previous`` is the file the backend would use without this setting and
    ``record`` is where the console notes that the list has moved. Returns
    (path for TASKS_PATH or None, a line for the Wiki pane or ""). Raises
    OSError when the backend must not start. Call it only while no backend
    is running, so the file being copied cannot change under it."""
    target, warning = tasks_target(setting)
    earlier = moved_to(record)
    if target is None:
        if earlier:
            raise TaskListError(
                f"The task list was moved to {earlier}, but console.json wiki.tasks_file "
                "does not name a usable file, so the backend would go back to an old "
                "copy. Set it again and reopen the console. (To go back on purpose, copy "
                f"the current list over {previous} and delete {record}.)")
        return None, warning
    if earlier and earlier != str(target):
        raise TaskListError(
            f"The task list was moved to {earlier}, but wiki.tasks_file now names "
            f"{target}. To move it again, copy the current list to {target}, delete "
            f"{record}, then press Restart.")
    if target.exists():
        count = _checked_count(target, target.read_bytes())
        if not earlier:
            _remember(record, target)
        return target, f"Task list: {target} ({_tasks(count)})."
    if earlier:
        raise TaskListError(
            f"The task list was moved to {target}, but it is not there now. Restore "
            f"it, then press Restart. (The record of the move is {record}.)")
    if not previous.exists():
        return target, (f"No task list at {target} or {previous}: "
                        "the wiki starts with an empty one.")
    data = previous.read_bytes()
    count = _checked_count(previous, data)
    _write_atomic(target, data)
    _remember(record, target)
    return target, (f"Copied the task list ({_tasks(count)}) from {previous} to {target}. "
                    "The old file stays as a backup and is no longer updated.")
