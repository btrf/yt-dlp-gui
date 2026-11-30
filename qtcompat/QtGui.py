"""Re-export ``QtGui`` from the active binding."""

from ._binding import reexport

globals().update(reexport("QtGui"))
