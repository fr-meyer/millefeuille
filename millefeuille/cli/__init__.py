"""Keep offline commands independent of the legacy client and configuration stack."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .commands import dry_run_command, process_command

__all__ = ["dry_run_command", "process_command"]


def __getattr__(name: str):
    if name in __all__:
        from . import commands

        return getattr(commands, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
