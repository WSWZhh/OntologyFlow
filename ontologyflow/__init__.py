"""OntologyFlow Studio.

BFO 2020 + clean-architecture ontology + PyEcore + native Tkinter + pydantic-graph + Pydantic AI.
"""

from __future__ import annotations

import os

# Keep Pydantic AI's terminal banner out of the Tkinter launcher / CLI output.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

__version__ = "1.0.0"
__app_name__ = "OntologyFlow Studio"
