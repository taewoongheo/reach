import uuid

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionDep
from app.making.assets import files
from app.tables import AssetKind, AssetRow

router = APIRouter(prefix="/assets", tags=["assets"])


class AssetView(BaseModel):
    id: uuid.UUID
    name: str
    kind: AssetKind
    width: int | None
    height: int | None
    duration_seconds: float | None


@router.post("", status_code=201)
async def upload_asset(file: UploadFile, session: SessionDep) -> AssetView:
    try:
        asset = await files.store(session, file)
    except files.BadFile as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    await session.commit()
    return AssetView.model_validate(asset, from_attributes=True)


@router.get("/{id}/file")
async def read_asset_file(id: uuid.UUID, session: SessionDep) -> FileResponse:
    asset = await load(session, id)
    return FileResponse(
        files.path_of(id),
        media_type=asset.content_type,
        # The browser must not guess another type, such as a page with scripts.
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/{id}/thumbnail")
async def read_thumbnail(id: uuid.UUID, session: SessionDep) -> FileResponse:
    asset = await load(session, id)
    try:
        path = await files.thumbnail(asset)
    except files.BadFile as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    # The file of an asset never changes, so the browser can keep this for good.
    headers = {"Cache-Control": "public, max-age=31536000, immutable"}
    return FileResponse(path, media_type="image/png", headers=headers)


async def load(session: AsyncSession, id: uuid.UUID) -> AssetRow:
    asset = await session.get(AssetRow, id)
    if asset is None:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다")
    return asset
