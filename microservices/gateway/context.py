"""Process-wide gateway state, set up in main.lifespan."""
from typing import Optional

from .links import Links
from .upstreams import Upstreams


class Context:
    ups: Optional[Upstreams] = None
    links: Optional[Links] = None


ctx = Context()
