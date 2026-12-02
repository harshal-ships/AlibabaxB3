"""Bearer-guarded /admin/* surface: template bootstrap, identity ensure,
and §10 file upload (M3)."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.config import Settings
from b3_backend.forward.client import MAX_UPLOAD_BYTES, ForwardClient, ForwardError


class IdentityIn(BaseModel):
    external_id: str
    name: str | None = None
    metadata: dict | None = None


def build_admin_router(
    admin: AdminClient, settings: Settings, forward: ForwardClient | None = None
) -> APIRouter:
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

    @router.post("/files")
    async def upload_file(
        identity_id: Annotated[str, Form()],
        file: Annotated[UploadFile, File()],
        name: Annotated[str | None, Form()] = None,
    ) -> dict[str, str]:
        """§10: multipart upload under an Identity SAT -> file_… id. Bind the
        id via session resources, the Template files map, or identity files;
        the agent sees it at /data/workspace/<name>."""
        if forward is None:
            raise HTTPException(status_code=503, detail="file upload is not configured")
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="file exceeds the 500 MiB upload limit")
        filename = name or file.filename or "upload.bin"
        try:
            file_id = await forward.upload_file(
                identity_id,
                content,
                filename,
                content_type=file.content_type or "application/octet-stream",
            )
        except ForwardError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"file_id": file_id}

    return router