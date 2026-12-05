"""RTSS per-application profile files."""

from __future__ import annotations

import contextlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROFILES_DIR = r"C:\Program Files (x86)\RivaTuner Statistics Server\Profiles"


@dataclass(frozen=True)
class RtssProfile:
    application: str
    framerate_limit: float
    limit_enabled: bool
    limit_denominator: int
    content: bytes
    path: str


def rtss_profile_path(exe_name: str, profiles_dir: str = DEFAULT_PROFILES_DIR) -> Path:
    filename = Path(exe_name).name
    if not filename:
        raise ValueError("exe name must not be empty")
    if not filename.lower().endswith(".cfg"):
        filename += ".cfg"
    return Path(profiles_dir) / filename


def legacy_rtss_profile_path(exe_name: str, profiles_dir: str = DEFAULT_PROFILES_DIR) -> Path:
    stem = Path(exe_name).stem
    if not stem:
        raise ValueError("exe name must not be empty")
    return Path(profiles_dir) / f"{stem}.rtss"


def _atomic_write_bytes(target: Path, content: bytes) -> None:
    if not target.parent.is_dir():
        raise FileNotFoundError(f"RTSS profiles directory does not exist: {target.parent}")
    fd, temporary = tempfile.mkstemp(prefix=f"{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
        raise


def _key_name(line: str) -> str | None:
    body = line.rstrip("\r\n")
    stripped = body.lstrip()
    if not stripped or stripped.startswith(("[", "#", ";")) or "=" not in body:
        return None
    return body.split("=", 1)[0].strip().lower()


def _replace_value(line: str, value: object) -> str:
    ending = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
    body = line[: len(line) - len(ending)] if ending else line
    before, _, after = body.partition("=")
    whitespace = after[: len(after) - len(after.lstrip())]
    return f"{before}={whitespace}{value}{ending}"


def _update_ini_bytes(
    content: bytes,
    section: str,
    values: dict[str, object],
    optional_values: dict[str, object] | None = None,
) -> bytes:
    optional_values = optional_values or {}
    text = content.decode("utf-8", errors="surrogateescape")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    target_seen = False
    in_target = False
    seen_keys: set[str] = set()
    required = {key.lower(): (key, value) for key, value in values.items()}
    optional = {key.lower(): (key, value) for key, value in optional_values.items()}

    def missing() -> list[str]:
        return [
            f"{key}={value}{newline}"
            for lowered, (key, value) in required.items()
            if lowered not in seen_keys
        ]

    for line in lines:
        stripped = line.strip()
        is_section = stripped.startswith("[") and stripped.endswith("]") and len(stripped) >= 2
        if is_section:
            if in_target:
                output.extend(missing())
            name = stripped[1:-1].strip().lower()
            in_target = name == section.lower() and not target_seen
            target_seen = target_seen or in_target
            output.append(line)
            continue
        key = _key_name(line) if in_target else None
        if key in required:
            seen_keys.add(key)
            output.append(_replace_value(line, required[key][1]))
            continue
        if key in optional:
            output.append(_replace_value(line, optional[key][1]))
            continue
        output.append(line)

    if in_target:
        additions = missing()
        if additions and output and not output[-1].endswith(("\n", "\r")):
            output[-1] += newline
        output.extend(additions)
    if not target_seen:
        if output and not output[-1].endswith(("\n", "\r")):
            output[-1] += newline
        output.append(f"[{section}]{newline}")
        output.extend(f"{key}={value}{newline}" for key, value in values.items())
    return "".join(output).encode("utf-8", errors="surrogateescape")


def _sections(content: bytes) -> dict[tuple[str, str], str]:
    parsed: dict[tuple[str, str], str] = {}
    section = ""
    for line in content.decode("utf-8", errors="surrogateescape").splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip().lower()
            continue
        if not stripped or stripped.startswith(("#", ";")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[(section, key.strip().lower())] = value.strip()
    return parsed


def _int_value(text: str | None, default: int = 0) -> int:
    try:
        return int(text or "")
    except ValueError:
        return default


def parse_rtss_profile(content: bytes, application: str, path: str) -> RtssProfile:
    values = _sections(content)
    raw_limit = _int_value(values.get(("framerate", "limit")))
    denominator = _int_value(values.get(("framerate", "limitdenominator")), 1) or 1
    if ("framerate", "limit") not in values and ("profile", "frameratelimit") in values:
        raw_limit = _int_value(values.get(("profile", "frameratelimit")))
        denominator = 1
    limit = raw_limit / denominator if raw_limit else 0.0
    return RtssProfile(
        application=values.get(("profile", "application"), application),
        framerate_limit=limit,
        limit_enabled=raw_limit != 0,
        limit_denominator=denominator,
        content=content,
        path=path,
    )


def read_rtss_profile(
    exe_name: str,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> RtssProfile | None:
    target = rtss_profile_path(exe_name, profiles_dir)
    if not target.exists():
        return None
    content = target.read_bytes()
    return parse_rtss_profile(content, Path(exe_name).name, str(target))


def write_rtss_profile(
    exe_name: str,
    fps_limit: int,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
    limiting_policy: int = 0,
) -> str:
    del limiting_policy
    target = rtss_profile_path(exe_name, profiles_dir)
    original = target.read_bytes() if target.exists() else b""
    updated = _update_ini_bytes(
        original,
        "Framerate",
        {"Limit": fps_limit, "LimitDenominator": 1},
        {"LimitTime": 0},
    )
    _atomic_write_bytes(target, updated)
    return str(target)


def write_rtss_profile_bytes(
    exe_name: str,
    content: bytes,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> str:
    target = rtss_profile_path(exe_name, profiles_dir)
    _atomic_write_bytes(target, content)
    return str(target)


def delete_rtss_profile(
    exe_name: str,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> bool:
    target = rtss_profile_path(exe_name, profiles_dir)
    if not target.exists():
        return False
    target.unlink()
    return True


def write_legacy_rtss_profile(
    exe_name: str,
    fps_limit: int,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> str:
    target = legacy_rtss_profile_path(exe_name, profiles_dir)
    if target.exists():
        original = target.read_bytes()
    else:
        original = f"[Profile]\nApplication={exe_name}\n".encode()
    updated = _update_ini_bytes(
        original,
        "Profile",
        {"FramerateLimit": fps_limit, "LimitFramerate": 1 if fps_limit > 0 else 0},
    )
    _atomic_write_bytes(target, updated)
    return str(target)


def delete_legacy_rtss_profile(
    exe_name: str,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> bool:
    target = legacy_rtss_profile_path(exe_name, profiles_dir)
    if not target.exists():
        return False
    target.unlink()
    return True
