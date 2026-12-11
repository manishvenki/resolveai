"""Built-in and custom Piper ONNX voice model management endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.api.dependencies import (
    CustomVoiceModelServiceDep,
    SettingsDep,
    WorkspaceSettingsServiceDep,
    require_permissions,
)
from app.core.exceptions import ValidationAppError
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.auth import ActionMessagePayload
from app.schemas.workspace import TTSModelPublic

router = APIRouter(prefix="/models/tts", tags=["Voice Models"])


async def _read_limited_upload(upload: UploadFile, max_bytes: int, label: str) -> bytes:
    """Read upload incrementally so oversized files abort before exhausting RAM."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 1024 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max(1, max_bytes // (1024 * 1024))
            raise ValidationAppError(f"Uploaded {label} exceeds maximum size of {max_mb} MB.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.get(
    "",
    response_model=ApiResponse[list[TTSModelPublic]],
    summary="List built-in Piper voices and user-installed custom Piper ONNX models",
)
async def list_tts_models(
    user: Annotated[UserRecord, Depends(require_permissions(Permission.MODELS_READ))],
    settings: SettingsDep,
    custom_models: CustomVoiceModelServiceDep,
    settings_service: WorkspaceSettingsServiceDep,
) -> ApiResponse[list[TTSModelPublic]]:
    user_cfg = await settings_service.get_or_create_record(user.id)
    models = await custom_models.list_all_models(
        user_id=user.id,
        active_model_id=user_cfg.default_tts_model_id,
        default_language=user_cfg.default_tts_language,
    )
    return ok(models, version=settings.app_version)


@router.post(
    "/custom",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[TTSModelPublic],
    summary="Upload, validate, verify synthesis, and register a custom Piper ONNX voice model",
)
async def upload_custom_tts_model(
    user: Annotated[UserRecord, Depends(require_permissions(Permission.MODELS_MANAGE))],
    settings: SettingsDep,
    custom_models: CustomVoiceModelServiceDep,
    model_identifier: Annotated[str, Form(...)],
    name: Annotated[str, Form(...)],
    voice_name: Annotated[str, Form(...)],
    language_code: Annotated[str, Form(...)],
    onnx_file: Annotated[UploadFile, File(...)],
    config_file: Annotated[UploadFile, File(...)],
    description: Annotated[str | None, Form()] = None,
) -> ApiResponse[TTSModelPublic]:
    onnx_bytes = await _read_limited_upload(
        onnx_file,
        settings.custom_model_max_size_mb * 1024 * 1024,
        ".onnx model file",
    )
    config_bytes = await _read_limited_upload(
        config_file,
        2 * 1024 * 1024,
        ".onnx.json configuration file",
    )
    created = await custom_models.upload_custom_model(
        user_id=user.id,
        model_identifier=model_identifier,
        name=name,
        voice_name=voice_name,
        language_code=language_code,
        description=description,
        onnx_filename=onnx_file.filename or "",
        onnx_bytes=onnx_bytes,
        config_filename=config_file.filename or "",
        config_bytes=config_bytes,
    )
    return ok(created, version=settings.app_version)


@router.post(
    "/{model_id}/verify",
    response_model=ApiResponse[TTSModelPublic],
    summary="Verify model integrity and test audio synthesis for a Piper voice model",
)
async def verify_tts_model(
    model_id: str,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.MODELS_MANAGE))],
    settings: SettingsDep,
    custom_models: CustomVoiceModelServiceDep,
) -> ApiResponse[TTSModelPublic]:
    verified = await custom_models.verify_model_availability(user_id=user.id, model_id=model_id)
    return ok(verified, version=settings.app_version)


@router.post(
    "/{model_id}/activate",
    response_model=ApiResponse[TTSModelPublic],
    summary="Set a built-in or custom Piper voice model as the user's active default",
)
async def activate_tts_model(
    model_id: str,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.MODELS_MANAGE))],
    settings: SettingsDep,
    custom_models: CustomVoiceModelServiceDep,
) -> ApiResponse[TTSModelPublic]:
    activated = await custom_models.activate_model(user_id=user.id, model_id=model_id)
    return ok(activated, version=settings.app_version)


@router.delete(
    "/{model_id}",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Safely delete a user-installed custom Piper voice model and its private files",
)
async def delete_custom_tts_model(
    model_id: str,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.MODELS_MANAGE))],
    settings: SettingsDep,
    custom_models: CustomVoiceModelServiceDep,
) -> ApiResponse[ActionMessagePayload]:
    message = await custom_models.delete_custom_model(user_id=user.id, model_id=model_id)
    return ok(ActionMessagePayload(message=message), version=settings.app_version)
