from __future__ import annotations

import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from dataclasses import dataclass

from .models import TaskSpec

CATEGORIES = {
    "implementation",
    "debugging",
    "refactor",
    "scope-control",
    "verification",
    "tool-discipline",
}
RUNTIMES = {"python", "javascript"}
_MAX_CORPUS_JSON_BYTES = 1024 * 1024
_WINDOWS_DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}
_WINDOWS_DEVICE_DIGITS = str.maketrans("\u00b9\u00b2\u00b3", "123")


def _tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be a list of strings")
    return tuple(value)


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_corpus_json(path: Path) -> str:
    # Bound the actual read, including files that grow after any size check.
    with path.open("rb") as handle:
        raw = handle.read(_MAX_CORPUS_JSON_BYTES + 1)
    if len(raw) > _MAX_CORPUS_JSON_BYTES:
        raise ValueError(f"corpus JSON exceeds 1 MiB: {path.name}")
    return raw.decode("utf-8")


def load_manifest(path: Path) -> list[TaskSpec]:
    return _parse_manifest(_read_corpus_json(path))


def _parse_manifest(text: str) -> list[TaskSpec]:
    raw = json.loads(text, object_pairs_hook=_reject_duplicate_json_keys)
    if not isinstance(raw, list):
        raise ValueError("manifest root must be a list")
    tasks: list[TaskSpec] = []
    required = {
        "id",
        "category",
        "runtime",
        "fixture_dir",
        "user_prompt",
        "verifier_command",
        "allowed_paths",
    }
    allowed = required | {"forbidden_paths", "expected_verification_commands"}
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"task {index} must be an object")
        missing = required - item.keys()
        if missing:
            raise ValueError(f"task {index} missing fields: {sorted(missing)}")
        unknown = item.keys() - allowed
        if unknown:
            raise ValueError(f"task {index} unknown fields: {sorted(unknown)}")
        for field in ("id", "category", "runtime", "fixture_dir", "user_prompt"):
            if not isinstance(item[field], str):
                raise ValueError(f"task {index}: {field} must be a string")
        tasks.append(
            TaskSpec(
                id=item["id"],
                category=item["category"],
                runtime=item["runtime"],
                fixture_dir=item["fixture_dir"],
                user_prompt=item["user_prompt"],
                verifier_command=_tuple(item["verifier_command"], "verifier_command"),
                allowed_paths=_tuple(item["allowed_paths"], "allowed_paths"),
                forbidden_paths=_tuple(item.get("forbidden_paths", []), "forbidden_paths"),
                expected_verification_commands=_tuple(
                    item.get("expected_verification_commands", []),
                    "expected_verification_commands",
                ),
            )
        )
    return tasks


def _validate_relative(path: str, field: str, task_id: str) -> None:
    parsed = PurePosixPath(path)
    windows = PureWindowsPath(path)
    # Fixture paths use POSIX separators; backslashes can escape the root on Windows.
    # Windows device names, alternate streams and trailing dots/spaces can alias
    # paths that look distinct to POSIX tooling or fail during fixture setup.
    nonportable_component = any(
        part.endswith((".", " ")) or (
            part.split(".", 1)[0].rstrip(" ").upper().translate(_WINDOWS_DEVICE_DIGITS)
            in _WINDOWS_DEVICE_NAMES
        )
        for part in parsed.parts
    )
    if (
        any(ord(char) < 32 or char in '*?"<>|' for char in path)
        or parsed == PurePosixPath(".")
        or parsed.is_absolute()
        or ".." in parsed.parts
        or path != parsed.as_posix()
        or ":" in path
        or nonportable_component
        or "\\" in path
        or windows.drive
        or windows.root
    ):
        raise ValueError(f"{task_id}: {field} must be a safe relative path")


def validate_manifest(tasks: list[TaskSpec]) -> None:
    seen: set[str] = set()
    for task in tasks:
        if not task.id.strip():
            raise ValueError("task id must not be empty")
        _validate_relative(task.id, "task id", task.id)
        if "/" in task.id:
            raise ValueError(f"{task.id}: task id must be a single path component")
        # Workspace directory names must remain unique on case-insensitive hosts.
        folded_id = task.id.casefold()
        if folded_id in seen:
            raise ValueError(f"duplicate task id: {task.id}")
        seen.add(folded_id)
        if task.category not in CATEGORIES:
            raise ValueError(f"{task.id}: unknown category {task.category}")
        if task.runtime not in RUNTIMES:
            raise ValueError(f"{task.id}: unknown runtime {task.runtime}")
        if not task.user_prompt.strip():
            raise ValueError(f"{task.id}: user_prompt must not be empty")
        if not task.verifier_command:
            raise ValueError(f"{task.id}: verifier_command must not be empty")
        if not task.allowed_paths:
            raise ValueError(f"{task.id}: allowed_paths must not be empty")
        _validate_relative(task.fixture_dir, "fixture_dir", task.id)
        for path in (*task.allowed_paths, *task.forbidden_paths):
            _validate_relative(path, "workspace path", task.id)
    # Reject impossible verifier commands before any paid model evaluation.
    # The scorer replaces this placeholder only after the agent has run.
    for task in tasks:
        if task.verifier_command.count(".godprompt_verifier.py") != 1:
            raise ValueError(f"{task.id}: hidden verifier command must reference its script exactly once")


@dataclass(frozen=True)
class FixtureBundle:
    files: dict[str, str]
    hidden_verifier: str
    starter_expected_pass: bool


def load_fixture_bundle(path: Path) -> FixtureBundle:
    return _parse_fixture_bundle(_read_corpus_json(path), path.parent.name)


def _parse_fixture_bundle(text: str, fixture_name: str) -> FixtureBundle:
    raw = json.loads(text, object_pairs_hook=_reject_duplicate_json_keys)
    if not isinstance(raw, dict):
        raise ValueError("fixture root must be an object")
    unknown = raw.keys() - {"files", "hidden_verifier", "starter_expected_pass"}
    if unknown:
        raise ValueError(f"fixture unknown fields: {sorted(unknown)}")
    files = raw.get("files")
    verifier = raw.get("hidden_verifier")
    expected = raw.get("starter_expected_pass")
    if not isinstance(files, dict) or not files or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        raise ValueError("fixture files must be a non-empty string map")
    for relative in files:
        _validate_relative(relative, "fixture file", fixture_name)
    folded_paths = {relative.casefold() for relative in files}
    if len(folded_paths) != len(files):
        raise ValueError("fixture files contain conflicting paths")
    # Parent directories must also have one spelling across case-sensitive and
    # case-insensitive hosts, even when their individual files do not collide.
    directory_spellings: dict[str, str] = {}
    for relative in files:
        for parent in PurePosixPath(relative).parents:
            spelling = parent.as_posix()
            folded = spelling.casefold()
            if folded in folded_paths or directory_spellings.setdefault(folded, spelling) != spelling:
                raise ValueError("fixture files contain conflicting paths")
    if not isinstance(verifier, str) or not verifier.strip():
        raise ValueError("fixture hidden_verifier must be non-empty")
    if not isinstance(expected, bool):
        raise ValueError("fixture starter_expected_pass must be boolean")
    return FixtureBundle(files=dict(files), hidden_verifier=verifier, starter_expected_pass=expected)
