"""Desktop vault interface."""

# The desktop entry point also runs directly from the pc directory.
if __package__ == "ui":
    import engine
else:
    from .. import engine

from .window import VaultWindow

__all__ = ["VaultWindow"]
