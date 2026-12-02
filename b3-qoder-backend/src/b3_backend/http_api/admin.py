"""Bearer-guarded /admin/* surface (M0): template bootstrap + identity ensure."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.config import Settings


class IdentityIn(BaseModel):
    external_id: str
    name: str | None = None
    metadata: dict | None = None


def build_admin_router(admin: AdminClient, settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/admin", tags=["admin"])

    @router.post("/templates/bootstrap")
    async def bootstrap_template() -> dict[str, str]:
        if not settings.qoder_environment_id or not settings.qoder_model:
            raise HTTPException(
                status_code=400,
                detail="QODER_ENVIRONMENT_ID and QODER_MODEL must be configured",
            )
        try:
            template_id = await admin.ensure_template(
                name=settings.qoder_template_name,
                model=settings.qoder_model,
                environment_id=settings.qoder_environment_id,
            )
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"template_id": template_id}

    @router.post("/identities")
    async def ensure_identity(body: IdentityIn) -> dict[str, str]:
        try:
            identity_id = await admin.ensure_identity(
                body.external_id, name=body.name, metadata=body.metadata
            )
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"identity_id": identity_id}

    return router