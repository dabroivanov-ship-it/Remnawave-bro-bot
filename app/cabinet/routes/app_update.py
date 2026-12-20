"""Mobile app update settings.

Public endpoint ``GET /cabinet/app-update`` is polled by the mobile app to
decide whether to show the "update available" prompt.
Admin endpoints ``GET/PUT /cabinet/admin/app-update`` manage the prompt text,
versions and download link from the admin panel ("Приложение").
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.crud.rbac import AuditLogCRUD
from app.database.crud.system_setting import get_setting_value, upsert_system_setting
from app.database.models import User

from ..dependencies import get_cabinet_db, require_permission
from ..ip_utils import get_client_ip


logger = structlog.get_logger(__name__)

router = APIRouter(prefix='/app-update', tags=['Cabinet App Update'])
admin_router = APIRouter(prefix='/admin/app-update', tags=['Cabinet Admin App Update'])


SETTING_KEYS = {
    'enabled': 'APP_UPDATE_ENABLED',
    'latest_version': 'APP_UPDATE_LATEST_VERSION',
    'min_version': 'APP_UPDATE_MIN_VERSION',
    'download_url': 'APP_UPDATE_DOWNLOAD_URL',
    'title': 'APP_UPDATE_TITLE',
    'message': 'APP_UPDATE_MESSAGE',
    'updated_at': 'APP_UPDATE_UPDATED_AT',
    'updated_by': 'APP_UPDATE_UPDATED_BY',
}

SETTING_DESCRIPTIONS = {
    SETTING_KEYS['enabled']: 'Показывать в мобильном приложении уведомление об обновлении',
    SETTING_KEYS['latest_version']: 'Актуальная версия мобильного приложения (например 1.0.3)',
    SETTING_KEYS['min_version']: 'Минимально поддерживаемая версия (ниже — обязательное обновление)',
    SETTING_KEYS['download_url']: 'Ссылка на скачивание обновления',
    SETTING_KEYS['title']: 'Заголовок уведомления об обновлении',
    SETTING_KEYS['message']: 'Текст уведомления (что нового)',
    SETTING_KEYS['updated_at']: 'Когда последний раз менялись настройки обновления приложения',
    SETTING_KEYS['updated_by']: 'ID администратора, изменившего настройки обновления приложения',
}

DEFAULT_TITLE = 'Доступно обновление'
_VERSION_RE = re.compile(r'^\d{1,4}(\.\d{1,4}){0,2}$')


class AppUpdateResponse(BaseModel):
    enabled: bool = False
    latest_version: str = ''
    min_version: str = ''
    download_url: str = ''
    title: str = ''
    message: str = ''
    updated_at: str | None = None


class AppUpdateUpdateRequest(BaseModel):
    enabled: bool = True
    latest_version: str = Field('', max_length=32)
    min_version: str = Field('', max_length=32)
    download_url: str = Field('', max_length=1024)
    title: str = Field('', max_length=200)
    message: str = Field('', max_length=4000)


def _parse_version(value: str) -> tuple[int, ...]:
    parts = [int(part) for part in value.strip().split('.') if part != '']
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


async def _read_app_update(db: AsyncSession) -> AppUpdateResponse:
    values: dict[str, str | None] = {}
    for field, key in SETTING_KEYS.items():
        values[field] = await get_setting_value(db, key)

    latest_version = (values['latest_version'] or '').strip()
    enabled = (values['enabled'] or '').strip().lower() == 'true' and bool(latest_version)
    title = (values['title'] or '').strip()

    return AppUpdateResponse(
        enabled=enabled,
        latest_version=latest_version,
        min_version=(values['min_version'] or '').strip(),
        download_url=(values['download_url'] or '').strip(),
        title=title or (DEFAULT_TITLE if enabled else ''),
        message=(values['message'] or '').strip(),
        updated_at=values['updated_at'] or None,
    )


@router.get('', response_model=AppUpdateResponse)
async def get_public_app_update(db: AsyncSession = Depends(get_cabinet_db)):
    """Public: информация об актуальной версии мобильного приложения."""
    return await _read_app_update(db)


@admin_router.get('', response_model=AppUpdateResponse)
async def get_admin_app_update(
    admin: User = Depends(require_permission('apps:read')),
    db: AsyncSession = Depends(get_cabinet_db),
):
    """Admin: текущие настройки уведомления об обновлении приложения."""
    return await _read_app_update(db)


@admin_router.put('', response_model=AppUpdateResponse)
async def update_app_update(
    payload: AppUpdateUpdateRequest,
    request: Request,
    admin: User = Depends(require_permission('apps:edit')),
    db: AsyncSession = Depends(get_cabinet_db),
):
    """Admin: сохранить настройки уведомления об обновлении приложения."""
    latest_version = payload.latest_version.strip()
    min_version = payload.min_version.strip()
    download_url = payload.download_url.strip()
    title = payload.title.strip() or DEFAULT_TITLE
    message = payload.message.strip()

    if payload.enabled and not latest_version:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Укажите актуальную версию приложения',
        )
    if latest_version and not _VERSION_RE.match(latest_version):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Версия должна быть в формате 1.2.3',
        )
    if min_version and not _VERSION_RE.match(min_version):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Минимальная версия должна быть в формате 1.2.3',
        )
    if min_version and latest_version and _parse_version(min_version) > _parse_version(latest_version):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Минимальная версия не может быть больше актуальной',
        )
    if download_url and not (download_url.startswith('http://') or download_url.startswith('https://')):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Ссылка должна начинаться с http:// или https://',
        )

    now = datetime.now(UTC).isoformat()
    values = {
        SETTING_KEYS['enabled']: 'true' if payload.enabled else 'false',
        SETTING_KEYS['latest_version']: latest_version,
        SETTING_KEYS['min_version']: min_version,
        SETTING_KEYS['download_url']: download_url,
        SETTING_KEYS['title']: title,
        SETTING_KEYS['message']: message,
        SETTING_KEYS['updated_at']: now,
        SETTING_KEYS['updated_by']: str(admin.id),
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
            action='app_update.update',
            resource_type='app_update',
            details={
                'enabled': payload.enabled,
                'latest_version': latest_version,
                'min_version': min_version,
                'download_url': download_url,
                'title': title,
            },
            ip_address=client_ip,
            user_agent=request.headers.get('user-agent'),
            request_method='PUT',
            request_path=str(request.url.path),
        )
    except Exception as exc:  # аудит-лог не должен ломать сохранение настроек
        logger.warning('Failed to write audit log for app_update.update', error=str(exc))

    await db.commit()
    logger.info(
        'App update settings saved',
        admin_id=admin.id,
        enabled=payload.enabled,
        latest_version=latest_version,
        min_version=min_version,
    )
    return await _read_app_update(db)
