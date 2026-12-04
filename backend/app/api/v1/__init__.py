"""Version 1 of the public API, mounted at /api/v1."""

from fastapi import APIRouter, Depends

from app.api.deps import api_rate_limit
from app.api.v1 import auth, catalogue, comparison, health, lists, matching, ocr

# The general per-IP limit applies to every endpoint; auth endpoints add their
# own stricter limit on top.
api_router = APIRouter(dependencies=[Depends(api_rate_limit)])
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(lists.router)
api_router.include_router(ocr.router)
api_router.include_router(catalogue.router)
api_router.include_router(matching.router)
api_router.include_router(comparison.router)
