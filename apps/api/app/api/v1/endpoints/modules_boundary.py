"""Domain module router boundaries reserved for Stage 2 and Stage 3."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependencies import SettingsDep
from app.api.v1.endpoints.system import PLATFORM_MODULES, PlatformModuleDescriptor
from app.core.exceptions import ModuleNotImplementedError
from app.core.responses import ApiResponse, ok


class ModuleBoundaryStatus(BaseModel):
    """Boundary metadata for a reserved platform module."""

    module: PlatformModuleDescriptor
    status: str


def _create_module_router(descriptor: PlatformModuleDescriptor) -> APIRouter:
    """Create a dedicated FastAPI router boundary for a planned domain module."""
    prefix = f"/{descriptor.id}"
    tag = descriptor.name
    router = APIRouter(prefix=prefix, tags=[tag])

    @router.get(
        "/boundary",
        response_model=ApiResponse[ModuleBoundaryStatus],
        summary=f"{descriptor.name} module boundary status",
    )
    async def get_boundary_status(
        settings: SettingsDep,
    ) -> ApiResponse[ModuleBoundaryStatus]:
        return ok(
            ModuleBoundaryStatus(module=descriptor, status="reserved"),
            version=settings.app_version,
        )

    @router.post(
        "/execute",
        include_in_schema=False,
    )
    async def module_not_implemented() -> None:
        stage_label = (
            "Stage 2" if descriptor.readiness == "planned_stage_2" else "Stage 3"
        )
        raise ModuleNotImplementedError(descriptor.id, stage_label)

    return router


domain_boundary_routers: list[APIRouter] = [
    _create_module_router(module)
    for module in PLATFORM_MODULES
    if module.id != "auth"
]
