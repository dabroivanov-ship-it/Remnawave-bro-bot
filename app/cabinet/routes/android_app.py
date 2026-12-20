"""Android application hosting in the cabinet.

Admins upload the APK (section "Android"), the file is stored on the server and
served publicly at ``GET /cabinet/android-app/download``. The mobile app uses
this file as the default download target for its update prompt.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.crud.rbac import AuditLogCRUD
from app.database.crud.system_setting import (
    delete_system_setting,
    get_setting_value,
    upsert_system_setting,
)
from app.database.models import User

from ..dependencies import get_cabinet_db, require_permission
from ..ip_utils import get_client_ip


logger = structlog.get_logger(__name__)

router = APIRouter(prefix='/android-app', tags=['Cabinet Android App'])
admin_router = APIRouter(prefix='/admin/android-app', tags=['Cabinet Admin Android App'])

MAX_APK_SIZE_BYTES = 300 * 1024 * 1024
APK_STORAGE_NAME = 'vpnbro-android.apk'
DOWNLOAD_PATH = '/api/cabinet/android-app/download'
_VERSION_RE = re.compile(r'^\d{1,4}(\.\d{1,4}){0,2}$')

SETTING_KEYS = {
    'version': 'ANDROID_APP_VERSION',
    'file_name': 'ANDROID_APP_FILE_NAME',
    'size_bytes': 'ANDROID_APP_SIZE_BYTES',
    'sha256': 'ANDROID_APP_SHA256',
    'uploaded_at': 'ANDROID_APP_UPLOADED_AT',
    'uploaded_by': 'ANDROID_APP_UPLOADED_BY',
}

SETTING_DESCRIPTIONS = {
    SETTING_KEYS['version']: 'Версия загруженного Android-приложения',
    SETTING_KEYS['file_name']: 'Имя загруженного APK-файла',
    SETTING_KEYS['size_bytes']: 'Размер загруженного APK-файла в байтах',
    SETTING_KEYS['sha256']: 'SHA-256 загруженного APK-файла',
    SETTING_KEYS['uploaded_at']: 'Когда был загружен текущий APK',
    SETTING_KEYS['uploaded_by']: 'ID администратора, загрузившего текущий APK',
}


class AndroidAppInfo(BaseModel):
    available: bool = False
    version: str = ''
    file_name: str = ''
    size_bytes: int = 0
    sha256: str = ''
    uploaded_at: str | None = None
    download_path: str = DOWNLOAD_PATH


def _apk_dir() -> Path:
    return settings.get_media_upload_path() / 'android'


def _apk_path() -> Path:
    return _apk_dir() / APK_STORAGE_NAME


async def _read_android_app(db: AsyncSession) -> AndroidAppInfo:
    path = _apk_path()
    if not path.exists() or not path.is_file():
        return AndroidAppInfo()

    values: dict[str, str | None] = {}
    for field, key in SETTING_KEYS.items():
        values[field] = await get_setting_value(db, key)

    try:
        size_bytes = int(values['size_bytes'] or path.stat().st_size)
    except (TypeError, ValueError):
        size_bytes = path.stat().st_size

    return AndroidAppInfo(
        available=True,
        version=(values['version'] or '').strip(),
        file_name=(values['file_name'] or 'vpnbro-android.apk').strip(),
        size_bytes=size_bytes,
        sha256=(values['sha256'] or '').strip(),
        uploaded_at=values['uploaded_at'] or None,
        download_path=DOWNLOAD_PATH,
    )


def _safe_download_name(file_name: str, version: str) -> str:
    name = Path(file_name or '').name.strip()
    if not name or not name.lower().endswith('.apk'):
        suffix = f'-{version}' if version else ''
        name = f'vpnbro-android{suffix}.apk'
    return name


@router.get('', response_model=AndroidAppInfo)
async def get_public_android_app(db: AsyncSession = Depends(get_cabinet_db)):
    """Public: информация о загруженном Android-приложении."""
    return await _read_android_app(db)


@router.get('/download')
async def download_android_app(db: AsyncSession = Depends(get_cabinet_db)):
    """Public: скачивание последнего загруженного APK."""
    path = _apk_path()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='APK ещё не загружен')

    version = (await get_setting_value(db, SETTING_KEYS['version']) or '').strip()
    file_name = await get_setting_value(db, SETTING_KEYS['file_name']) or ''
    download_name = _safe_download_name(file_name, version)
    return FileResponse(
        path,
        media_type='application/vnd.android.package-archive',
        filename=download_name,
    )


@admin_router.get('', response_model=AndroidAppInfo)
async def get_admin_android_app(
    admin: User = Depends(require_permission('apps:read')),
    db: AsyncSession = Depends(get_cabinet_db),
):
    """Admin: текущий загруженный APK."""
    return await _read_android_app(db)


@admin_router.post('/upload', response_model=AndroidAppInfo, status_code=status.HTTP_201_CREATED)
async def upload_android_app(
    request: Request,
    file: UploadFile = File(...),
    version: str = Form(''),
    admin: User = Depends(require_permission('apps:edit')),
    db: AsyncSession = Depends(get_cabinet_db),
):
    """Admin: загрузить APK-файл приложения в кабинет."""
    version = version.strip()
    if version and not _VERSION_RE.match(version):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Версия должна быть в формате 1.2.3',
        )

    original_name = Path(file.filename or '').name.strip()
    if not original_name.lower().endswith('.apk'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Файл должен быть в формате .apk',
        )
    if len(original_name) > 200:
        original_name = original_name[-200:]

    apk_dir = _apk_dir()
    await asyncio.to_thread(apk_dir.mkdir, parents=True, exist_ok=True)
    target = _apk_path()
    part_path = apk_dir / f'{APK_STORAGE_NAME}.part'

    hasher = hashlib.sha256()
    size = 0
    first_bytes = b''
    try:
        with open(part_path, 'wb') as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                if size == 0:
                    first_bytes = chunk[:4]
                size += len(chunk)
                if size > MAX_APK_SIZE_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f'Файл больше {MAX_APK_SIZE_BYTES // (1024 * 1024)} МБ',
                    )
                hasher.update(chunk)
                out.write(chunk)

        if size == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Пустой файл')
        if not first_bytes.startswith(b'PK\x03\x04'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Файл не похож на APK (ожидается ZIP-архив)',
            )
        await asyncio.to_thread(part_path.replace, target)
    finally:
        await file.close()
        if part_path.exists():
            try:
                part_path.unlink()
            except OSError:
                pass

    sha256 = hasher.hexdigest()
    uploaded_at = datetime.now(UTC).isoformat()
    values = {
        SETTING_KEYS['version']: version,
        SETTING_KEYS['file_name']: original_name,
        SETTING_KEYS['size_bytes']: str(size),
        SETTING_KEYS['sha256']: sha256,
        SETTING_KEYS['uploaded_at']: uploaded_at,
        SETTING_KEYS['uploaded_by']: str(admin.id),
    }
    for key, value in values.items():
        await upsert_system_setting(db, key, value, description=SETTING_DESCRIPTIONS.get(key))

    try:
        client_ip: str | None = None
        try:
            client_ip = get_client_ip(request)
        except HTTPException:
            client_ip = None
        await AuditLogCRUD.create(
            db,
            user_id=admin.id,
            action='android_app.upload',
            resource_type='android_app',
            details={'version': version, 'file_name': original_name, 'size_bytes': size, 'sha256': sha256},
            ip_address=client_ip,
            user_agent=request.headers.get('user-agent'),
            request_method='POST',
            request_path=str(request.url.path),
        )
    except Exception as exc:
        logger.warning('Failed to write audit log for android_app.upload', error=str(exc))

    await db.commit()
    logger.info(
        'Android APK uploaded',
        admin_id=admin.id,
        file_name=original_name,
        size_bytes=size,
        version=version,
    )
    return await _read_android_app(db)


@admin_router.delete('', response_model=AndroidAppInfo)
async def delete_android_app(
    request: Request,
    admin: User = Depends(require_permission('apps:edit')),
    db: AsyncSession = Depends(get_cabinet_db),
):
    """Admin: удалить загруженный APK."""
    path = _apk_path()
    if path.exists():
        try:
            await asyncio.to_thread(path.unlink)
        except OSError as exc:
            logger.warning('Failed to delete Android APK file', error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail='Не удалось удалить файл APK',
            ) from exc

    for key in SETTING_KEYS.values():
        await delete_system_setting(db, key)

    try:
        client_ip: str | None = None
        try:
            client_ip = get_client_ip(request)
        except HTTPException:
            client_ip = None
        await AuditLogCRUD.create(
            db,
            user_id=admin.id,
            action='android_app.delete',
            resource_type='android_app',
            ip_address=client_ip,
            user_agent=request.headers.get('user-agent'),
            request_method='DELETE',
            request_path=str(request.url.path),
        )
    except Exception as exc:
        logger.warning('Failed to write audit log for android_app.delete', error=str(exc))

    await db.commit()
    logger.info('Android APK deleted', admin_id=admin.id)
    return await _read_android_app(db)
