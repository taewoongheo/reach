import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import SessionDep
from app.making.slideshow.document import SlideDocument
from app.tables import DocumentRow

router = APIRouter(prefix="/documents", tags=["slideshow"])


class StoredDocument(BaseModel):
    id: uuid.UUID
    document: SlideDocument


@router.post("")
async def create_document(document: SlideDocument, session: SessionDep) -> StoredDocument:
    row = DocumentRow(id=uuid.uuid4(), data=document.model_dump(mode="json"))
    session.add(row)
    await session.commit()
    return StoredDocument(id=row.id, document=document)


@router.get("/{id}")
async def read_document(id: uuid.UUID, session: SessionDep) -> StoredDocument:
    row = await session.get(DocumentRow, id)
    if row is None:
        raise HTTPException(status_code=404, detail="document not found")
    return StoredDocument(id=id, document=SlideDocument.model_validate(row.data))
