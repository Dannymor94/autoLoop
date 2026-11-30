"""Synthetic AL-501 route validation; not a production dispatcher."""
from __future__ import annotations

import re
from collections.abc import Mapping

IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
FIELDS = {"project_id", "task_id", "command_id", "session_generation"}


class Rejected(ValueError):
    """Invalid or previously reserved command."""


def reserve(command: Mapping, *, project_id: str, generation: int,
            seen: set[str]) -> str:
    """Reserve a synthetic command for a single in-memory route.

    This is deliberately not durable or concurrency-safe; no browser action
    or GitHub side effect is performed.
    """
    if set(command) != FIELDS:
        raise Rejected("unexpected envelope fields")
    for key in ("project_id", "task_id", "command_id"):
        value = command[key]
        if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
            raise Rejected("invalid identifier")
    g = command["session_generation"]
    if type(g) is not int or g < 1:
        raise Rejected("invalid generation")
    if command["project_id"] != project_id or g != generation:
        raise Rejected("wrong route")
    command_id = command["command_id"]
    if command_id in seen:
        raise Rejected("duplicate command")
    seen.add(command_id)
    return command_id
