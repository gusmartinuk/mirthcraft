"""ADR-0011: no em dash characters (U+2014) in tracked text or user-facing output."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EM_DASH = "\u2014"

SCAN_FILES = (
    "README.md",
    "AGENTS.md",
    "Makefile",
    "pyproject.toml",
    "docker-compose.yml",
    ".env.example",
)
SCAN_DIRS = ("docs", "src", "tests", "scripts", "config", "labs", ".cursor", ".github", "docker")
TEXT_SUFFIXES = {
    ".md",
    ".py",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".hl7",
    ".mdc",
    ".txt",
    ".json",
    ".cfg",
    ".ini",
    ".sh",
}
TEXT_NAMES = {"Makefile", "Dockerfile", ".gitignore", ".dockerignore"}
SKIP_PARTS = {".venv", "__pycache__", "dist", "build", "workspace", "audit", "secrets", ".git"}


def _candidate_files() -> list[Path]:
    files: list[Path] = []
    for name in SCAN_FILES:
        path = REPO_ROOT / name
        if path.is_file():
            files.append(path)
    for dirname in SCAN_DIRS:
        root = REPO_ROOT / dirname
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = set(path.relative_to(REPO_ROOT).parts)
            if rel_parts & SKIP_PARTS:
                continue
            if path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES:
                files.append(path)
    return files


def test_no_em_dash_in_tracked_text() -> None:
    offenders: list[str] = []
    for path in _candidate_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            if EM_DASH in line:
                rel = path.relative_to(REPO_ROOT)
                offenders.append(f"{rel}:{line_no}: {line.strip()[:120]}")
    assert not offenders, (
        "Em dash (U+2014) found; use colon, comma, semicolon, or parentheses "
        "instead (ADR-0011):\n" + "\n".join(offenders)
    )
