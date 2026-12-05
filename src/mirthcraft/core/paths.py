"""Path containment helpers (workspace / fixture allowlists)."""

from __future__ import annotations

from pathlib import Path


def package_root() -> Path:
    """Repository root when installed editable (`…/MirthCraft`)."""
    # core/paths.py → core → mirthcraft → src → repo
    return Path(__file__).resolve().parents[3]


def fixtures_root() -> Path | None:
    """Repo fixtures dir when present (editable checkout); None for bare wheels."""
    root = package_root() / "tests" / "fixtures"
    return root if root.is_dir() else None


def bundled_demo_dir() -> Path:
    """Synthetic demo fixtures shipped inside the installed wheel."""
    return Path(__file__).resolve().parents[1] / "data" / "demo"


def ensure_under(path: Path, root: Path, *, label: str = "path") -> Path:
    """Resolve path and require it to stay under root (no escape via .. or abs)."""
    resolved = path.expanduser().resolve()
    root_resolved = root.expanduser().resolve()
    if not resolved.is_relative_to(root_resolved):
        raise PermissionError(
            f"Refusing {label} outside allowed root {root_resolved}: {resolved}"
        )
    return resolved


def resolve_under_workspace(
    workspace: Path,
    value: str | Path,
    *,
    label: str = "path",
    must_exist: bool = True,
    expect_dir: bool | None = None,
) -> Path:
    """Resolve relative paths under workspace; absolute paths must still be under workspace."""
    raw = Path(value)
    candidate = raw if raw.is_absolute() else workspace / raw
    resolved = ensure_under(candidate, workspace, label=label)
    if must_exist:
        if expect_dir is True and not resolved.is_dir():
            raise FileNotFoundError(f"{label} directory not found: {resolved}")
        if expect_dir is False and not resolved.is_file():
            raise FileNotFoundError(f"{label} file not found: {resolved}")
        if expect_dir is None and not resolved.exists():
            raise FileNotFoundError(f"{label} not found: {resolved}")
    return resolved


def resolve_readable_file(
    workspace: Path,
    value: str | Path,
    *,
    label: str = "file",
    extra_roots: list[Path] | None = None,
) -> Path:
    """
    Resolve a readable file under workspace, or under an explicit extra root
    (e.g. repo tests/fixtures for synthetic HL7).
    """
    roots = [workspace.resolve(), *(r.resolve() for r in (extra_roots or []))]
    raw = Path(value)
    candidates: list[Path] = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        for root in roots:
            candidates.append(root / raw)
            # Basename-only fallback for bare filenames (no directory component).
            # Avoids `subdir/missing.hl7` silently matching an unrelated `missing.hl7`.
            if len(raw.parts) == 1:
                continue

    errors: list[str] = []
    for candidate in candidates:
        try:
            for root in roots:
                try:
                    resolved = ensure_under(candidate, root, label=label)
                except PermissionError:
                    continue
                if resolved.is_file():
                    return resolved
                errors.append(f"not a file: {resolved}")
        except OSError as exc:
            errors.append(str(exc))
    raise FileNotFoundError(
        f"{label} not found under allowed roots {[str(r) for r in roots]}: {value}"
        + (f" ({'; '.join(errors[:3])})" if errors else "")
    )
