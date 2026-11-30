"""Re-export ``QtTest`` from the active binding (test helper)."""

from ._binding import reexport

globals().update(reexport("QtTest"))
