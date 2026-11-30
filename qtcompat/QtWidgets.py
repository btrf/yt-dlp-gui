"""Re-export ``QtWidgets`` from the active binding."""

from ._binding import reexport

globals().update(reexport("QtWidgets"))
