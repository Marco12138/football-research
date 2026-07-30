"""Football REST API routes."""

from .analyses import router
from .datasets import router as datasets_router

__all__ = ["datasets_router", "router"]
