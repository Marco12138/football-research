"""Football REST API routes."""

from .analyses import router
from .datasets import router as datasets_router
from .evaluation import router as evaluation_router

__all__ = ["datasets_router", "evaluation_router", "router"]
