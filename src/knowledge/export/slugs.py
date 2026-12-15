"""Collision-safe slug allocation for export filenames."""


def allocate_unique_slug(
    base: str,
    used: set[str],
    *,
    case_insensitive: bool = False,
) -> str:
    """Return a slug unique within ``used``, mutating ``used`` to reserve it."""
    name = base
    suffix = 2

    def key(value: str) -> str:
        return value.lower() if case_insensitive else value

    while key(name) in used:
        name = f"{base}-{suffix}"
        suffix += 1
    used.add(key(name))
    return name