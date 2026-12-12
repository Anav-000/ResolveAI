"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.cases import router as cases_router
from app.api.v1.governance import router as governance_router
from app.api.v1.health import router as health_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.product import router as product_router
from app.api.v1.provider import router as provider_router
from app.api.v1.sandbox import router as sandbox_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(health_router)
api_v1_router.include_router(cases_router)
api_v1_router.include_router(governance_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(product_router)
api_v1_router.include_router(provider_router)
api_v1_router.include_router(sandbox_router)
