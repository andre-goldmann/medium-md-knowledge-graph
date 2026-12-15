from __future__ import annotations

from pathlib import Path


def ensure_export_paths_safe(articles_dir: Path, *output_dirs: Path) -> None:
    """Reject export destinations that overlap the immutable articles directory."""
    source = articles_dir.resolve()
    for raw in output_dirs:
        target = Path(raw).resolve()
        if source == target:
            raise RuntimeError(f"Export path '{target}' must not equal articles_dir '{source}'.")
        try:
            target.relative_to(source)
        except ValueError:
            pass
        else:
            raise RuntimeError(
                f"Export path '{target}' cannot reside inside articles_dir '{source}'."
            )
        try:
            source.relative_to(target)
        except ValueError:
            pass
        else:
            raise RuntimeError(
                f"Export path '{target}' cannot contain articles_dir '{source}'."
            )