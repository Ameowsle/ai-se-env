"""What aise can build, told to every agent that plans or writes the software, and the gaps agents declare (D47)."""
from __future__ import annotations

from pydantic import BaseModel, Field

PLATFORM = """
Target platform: aise builds and checks only Python 3 programs that use the standard library (plus packages the
developer names): a command-line program, or a local web app whose server is Python and whose pages are HTML, CSS
and JavaScript served by that server. Data lives in files or SQLite. Mobile apps, native desktop apps, other
programming languages and hosted cloud services cannot be built or checked here.
"""


class Gap(BaseModel):
    requirement: str = Field(description="REQ-n")
    reason: str = Field(description="Why it is not met, or not tested, as written: one sentence")
