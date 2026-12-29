import uuid

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.assets import files
from app.db import SessionDep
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
    asset_id = uuid.uuid4()
    try:
        kind, info = await files.store(file, asset_id)
    except files.BadFile as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    asset = AssetRow(
        id=asset_id,
        name=(file.filename or "파일")[:120],
        kind=kind,
        content_type=file.content_type,
        width=info.width,
        height=info.height,
        duration_seconds=info.duration_seconds,
    )
    session.add(asset)
    await session.commit()
    return AssetView.model_validate(asset, from_attributes=True)


@router.get("/{id}/file")
async def read_asset_file(id: uuid.UUID, session: SessionDep) -> FileResponse:
    asset = await session.get(AssetRow, id)
    if asset is None:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다")
    return FileResponse(
        files.path_of(id),
        media_type=asset.content_type,
        # The browser must not guess another type, such as a page with scripts.
        headers={"X-Content-Type-Options": "nosniff"},
    )
