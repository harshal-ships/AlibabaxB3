"""Bearer-guarded /admin/* surface: template bootstrap, identity ensure,
§10 file upload (M3), identity lifecycle + usage reports (M5)."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.admin.lifecycle import IdentityLifecycle
from b3_backend.config import Settings
from b3_backend.forward.client import MAX_UPLOAD_BYTES, ForwardClient, ForwardError
from b3_backend.usage.reconcile import UsageReconciler


class IdentityIn(BaseModel):
    external_id: str
    name: str | None = None
    metadata: dict | None = None


class ClearIn(BaseModel):
    reason: str | None = None


class ConfigIn(BaseModel):
    """§04 Identity Config: omitted field = keep, null = restore inheritance."""

    identity_config: dict
    name: str | None = None
    metadata: dict | None = None


def build_admin_router(
    admin: AdminClient,
    settings: Settings,
    forward: ForwardClient | None = None,
    *,
    lifecycle: IdentityLifecycle | None = None,
    reconciler: UsageReconciler | None = None,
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

    def _require_lifecycle() -> IdentityLifecycle:
        if lifecycle is None:
            raise HTTPException(status_code=503, detail="identity lifecycle is not configured")
        return lifecycle

    @router.post("/identities/{identity_id}/disable")
    async def disable_identity(identity_id: str) -> dict:
        try:
            return await _require_lifecycle().disable(identity_id)
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.post("/identities/{identity_id}/enable")
    async def enable_identity(identity_id: str) -> dict:
        try:
            return await _require_lifecycle().enable(identity_id)
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.post("/identities/{identity_id}/clear")
    async def clear_identity(identity_id: str, body: ClearIn | None = None) -> dict:
        try:
            return await _require_lifecycle().clear(
                identity_id, reason=body.reason if body is not None else None
            )
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.delete("/identities/{identity_id}")
    async def delete_identity(identity_id: str) -> dict:
        try:
            return await _require_lifecycle().delete(identity_id)
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.post("/identities/{identity_id}/templates/{template_id}/config")
    async def upsert_config(identity_id: str, template_id: str, body: ConfigIn) -> dict:
        try:
            return await _require_lifecycle().upsert_config(
                identity_id,
                template_id,
                body.identity_config,
                name=body.name,
                metadata=body.metadata,
            )
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.get("/usage/report")
    async def usage_report() -> dict:
        """Latest hourly reconciliation report (§08); 404 until the first run."""
        if reconciler is None:
            raise HTTPException(status_code=503, detail="usage reconciliation is not configured")
        if reconciler.last_report is None:
            raise HTTPException(status_code=404, detail="no reconciliation has completed yet")
        return reconciler.last_report

    @router.get("/usage/stats")
    async def usage_stats() -> dict:
        """Account-level current values straight from GET /identities/stats."""
        try:
            return await admin.identity_stats()
        except AdminError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return router