"""RTSS `.rtss` profile file writer (Slice 9).

RTSS stores per-application frame cap profiles at
`C:\\Program Files (x86)\\RivaTutor Statistics Server\\Profiles\\<exename>.rtss`
as plain-text INI files. This module writes them from Python's `configparser`
— no RTSS GUI required.

Admin rights are needed to write to Program Files. The `apply` command is
already elevated (Slice 8), so this is consistent.

RTSS must not be running when we write (it would overwrite on exit), or we
write the file and the next RTSS start picks it up.
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

DEFAULT_PROFILES_DIR = r"C:\Program Files (x86)\RivaTutor Statistics Server\Profiles"


@dataclass(frozen=True)
class RtssProfile:
    """Parsed contents of a `.rtss` profile file."""

    application: str
    framerate_limit: int
    limit_enabled: bool


def write_rtss_profile(
    exe_name: str,
    fps_limit: int,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
    limiting_policy: int = 0,
) -> str:
    """Write a `.rtss` profile file for the given executable.

    Returns the path written. The filename is `<exe_name>.rtss` (without the
    path) — RTSS auto-detects profiles by exe filename.

    `fps_limit=0` disables the cap.

    RTSS's INI format requires `Key=Value` (no spaces around `=`), unlike
    Python's configparser default. We write it manually.
    """
    profiles_path = Path(profiles_dir)
    profiles_path.mkdir(parents=True, exist_ok=True)

    limit_enabled = 1 if fps_limit > 0 else 0
    content = (
        "[Profile]\n"
        f"Application={exe_name}\n"
        f"FramerateLimit={fps_limit}\n"
        f"LimitFramerate={limit_enabled}\n"
        f"LimitingPolicy={limiting_policy}\n"
    )

    target = profiles_path / f"{Path(exe_name).stem}.rtss"
    target.write_text(content, encoding="utf-8")
    return str(target)


def read_rtss_profile(
    exe_stem_or_filename: str,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> RtssProfile | None:
    """Read a `.rtss` profile. Returns None if the file doesn't exist."""
    stem = Path(exe_stem_or_filename).stem
    target = Path(profiles_dir) / f"{stem}.rtss"
    if not target.exists():
        return None

    config = configparser.ConfigParser(strict=False)
    config.optionxform = str  # type: ignore[assignment,method-assign]
    config.read(target, encoding="utf-8")
    if "Profile" not in config:
        return None
    section = config["Profile"]
    return RtssProfile(
        application=section.get("Application", ""),
        framerate_limit=int(section.get("FramerateLimit", "0")),
        limit_enabled=section.getboolean("LimitFramerate", fallback=False),
    )


def delete_rtss_profile(
    exe_stem_or_filename: str,
    profiles_dir: str = DEFAULT_PROFILES_DIR,
) -> bool:
    """Delete a `.rtss` profile file. Returns True if removed, False if not found."""
    stem = Path(exe_stem_or_filename).stem
    target = Path(profiles_dir) / f"{stem}.rtss"
    if not target.exists():
        return False
    target.unlink()
    return True
