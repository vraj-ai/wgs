"""Repository rules that used to live only as agent prose.

Each assertion message names the rule and the fix, so a failing run is the
instruction.
"""

from __future__ import annotations

import ast
import io
import re
import subprocess
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "wgo"

ELEVATION_CALLERS = {"wgo.elevation", "wgo.optimization.apply", "wgo.optimization.revert"}

COMMENT_BASELINE = {
    "src/wgo/cli.py": 15,
    "src/wgo/diagnosis/engine.py": 12,
    "src/wgo/diagnosis/reporter.py": 21,
    "src/wgo/diagnosis/sampler.py": 1,
    "src/wgo/gpu/nvapi.py": 10,
    "src/wgo/menu.py": 10,
    "src/wgo/optimization/apply.py": 18,
    "src/wgo/profiles.py": 1,
    "src/wgo/sensors/hwinfo.py": 2,
}
ALLOWED_COMMENT = re.compile(r"#\s*(noqa|type:\s*ignore|pragma|ponytail:)")

ALLOWED_MARKDOWN = re.compile(
    r"^(README\.md|AGENTS\.md|CONTEXT/.+|docs/agents/[^/]+\.md|\.cursor/skills/.+"
    r"|src/wgo/native/README\.md)$"
)
LIVING_DOCS = re.compile(
    r"^(README\.md|AGENTS\.md|docs/agents/.+|\.cursor/skills/.+"
    r"|CONTEXT/[A-Z-]+\.md|CONTEXT/adr/ADR-FORMAT\.md)$"
)
MARKDOWN_LINK = re.compile(r"\]\(([^)\s]+)\)")
WGO_COMMAND = re.compile(r"`wgo ([a-z][a-z-]*)")
REPO_PATH = re.compile(r"`((?:CONTEXT|src|tests|docs|\.cursor|\.github)/[^`\s<>*]+)`")


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout


def _tracked(*patterns: str) -> list[str]:
    return [p for p in _git("ls-files", "--", *patterns).splitlines() if (ROOT / p).exists()]


def _module_name(path: Path) -> str:
    parts = path.relative_to(ROOT / "src").with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _reaches_elevation(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "wgo.elevation":
                return True
            if node.module == "wgo" and any(a.name == "elevation" for a in node.names):
                return True
        if isinstance(node, ast.Import) and any(a.name == "wgo.elevation" for a in node.names):
            return True
        if isinstance(node, ast.Attribute) and node.attr == "ShellExecuteW":
            return True
    return False


def test_only_mutating_commands_reach_uac_elevation() -> None:
    offenders = sorted(
        _module_name(path)
        for path in SRC.rglob("*.py")
        if _module_name(path) not in ELEVATION_CALLERS
        and _reaches_elevation(ast.parse(path.read_text(encoding="utf-8")))
    )
    assert not offenders, (
        f"{offenders} reach UAC elevation. Only wgo.optimization.apply and "
        "wgo.optimization.revert may import wgo.elevation or call ShellExecuteW "
        "(ADR 0005). Read-only commands must stay UAC-free; route mutations through apply."
    )


def _comment_count(path: Path) -> int:
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline)
    return sum(
        1 for t in tokens if t.type == tokenize.COMMENT and not ALLOWED_COMMENT.match(t.string)
    )


def test_source_comments_never_grow() -> None:
    grown = {}
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        count = _comment_count(path)
        if count > COMMENT_BASELINE.get(rel, 0):
            grown[rel] = (count, COMMENT_BASELINE.get(rel, 0))
    assert not grown, (
        f"Comments added in {grown} as (count, baseline). Code carries no comments "
        "unless the user asked for them: use a clearer name, a type, or a docstring. "
        "A deliberate shortcut may use `# ponytail: <ceiling and upgrade path>`."
    )


def test_markdown_lives_in_its_designated_place() -> None:
    misplaced = [p for p in _tracked("*.md") if not ALLOWED_MARKDOWN.match(p)]
    assert not misplaced, (
        f"{misplaced} are outside the allowed locations. Project context artifacts "
        "(PRDs, ADRs, handoffs, session logs) live under CONTEXT/."
    )


def _cli_commands() -> set[str]:
    from wgo.cli import build_parser

    subparsers = next(
        a for a in build_parser()._actions if a.__class__.__name__ == "_SubParsersAction"
    )
    return set(subparsers.choices)


def test_markdown_links_resolve() -> None:
    broken = []
    for rel in _tracked("*.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for target in MARKDOWN_LINK.findall(text):
            if re.match(r"[a-z]+:", target) or target.startswith("#"):
                continue
            if not ((ROOT / rel).parent / target.split("#")[0]).exists():
                broken.append(f"{rel} -> {target}")
    assert not broken, f"Broken relative links: {broken}"


def test_living_docs_name_real_commands_and_paths() -> None:
    commands = _cli_commands()
    stale = []
    for rel in _tracked("*.md"):
        if not LIVING_DOCS.match(rel):
            continue
        text = (ROOT / rel).read_text(encoding="utf-8")
        stale += [f"{rel}: `wgo {c}`" for c in WGO_COMMAND.findall(text) if c not in commands]
        stale += [f"{rel}: `{p}`" for p in REPO_PATH.findall(text) if not (ROOT / p).exists()]
    assert not stale, (
        f"Docs name commands or paths that do not exist: {stale}. "
        f"Real subcommands: {sorted(commands)}. Fix the doc or delete the stale line."
    )


def test_glossary_symptoms_match_the_cli() -> None:
    glossary = ROOT / "CONTEXT" / "CONTEXT.md"
    if not glossary.exists():
        pytest.skip("no glossary in this checkout")
    from wgo.diagnosis.engine import Symptom

    line = next(
        ln for ln in glossary.read_text(encoding="utf-8").splitlines() if "**Symptom**" in ln
    )
    named = set(re.findall(r"\*\*([a-z][a-z-]*)\*\*", line))
    assert named == {s.value for s in Symptom}, (
        f"CONTEXT/CONTEXT.md names symptoms {sorted(named)} but wgo.diagnosis.engine.Symptom "
        f"has {sorted(s.value for s in Symptom)}. Change both in the same commit."
    )


def test_adrs_are_numbered_and_carry_status() -> None:
    adrs = sorted((ROOT / "CONTEXT" / "adr").glob("[0-9]*.md"))
    numbers = [int(p.name[:4]) for p in adrs]
    assert numbers == list(range(1, len(adrs) + 1)), f"ADR numbers must be 0001..N: {numbers}"
    for path in adrs:
        text = path.read_text(encoding="utf-8")
        assert re.fullmatch(r"\d{4}-[a-z0-9-]+\.md", path.name), f"{path.name}: NNNN-slug.md"
        assert "- **Status**:" in text and "- **Date**:" in text, (
            f"{path.name} needs Status and Date lines; see CONTEXT/adr/ADR-FORMAT.md"
        )


def _branch_commits() -> list[tuple[str, str, str]]:
    try:
        _git("rev-parse", "--verify", "--quiet", "origin/main")
    except subprocess.CalledProcessError:
        pytest.skip("no origin/main to compare against")
    log = _git("log", "--no-merges", "--format=%H%x1f%s%x1f%b%x1e", "origin/main..HEAD")
    entries = [e.strip("\n").split("\x1f", 2) for e in log.split("\x1e") if e.strip("\n")]
    return [(sha, subject, body) for sha, subject, body in entries]


def test_branch_commit_messages_follow_the_convention() -> None:
    problems = []
    for sha, subject, body in _branch_commits():
        if len(subject) > 72:
            problems.append(f"{sha[:7]} subject is {len(subject)} chars (max 72)")
        touches_src = any(
            p.startswith("src/") for p in _git("show", "--name-only", "--format=", sha).split()
        )
        if touches_src and not re.search(r"^Refs: #\d+", body, re.MULTILINE):
            problems.append(f"{sha[:7]} changes src/ without a `Refs: #N` trailer")
    assert not problems, f"Commit message rules: {problems}. Reword with `git commit --amend`."
