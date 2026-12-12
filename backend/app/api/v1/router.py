from fastapi import APIRouter

from app.api.v1.agent import router as agent_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.files import router as files_router
from app.api.v1.health import router as health_router
from app.api.v1.monitoring import router as monitoring_router
from app.api.v1.providers import router as providers_router
from app.api.v1.servers import router as servers_router
from app.api.v1.terminal import router as terminal_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(servers_router)
api_v1_router.include_router(terminal_router)
api_v1_router.include_router(providers_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(agent_router)
api_v1_router.include_router(files_router)
api_v1_router.include_router(monitoring_router)
