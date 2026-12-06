import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.db import SessionDep
from app.slideshow.document import SlideDocument
from app.tables import DocumentRow

app = FastAPI(title="reach")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


class StoredDocument(BaseModel):
    id: uuid.UUID
    document: SlideDocument


@app.post("/documents")
async def create_document(document: SlideDocument, session: SessionDep) -> StoredDocument:
    row = DocumentRow(id=uuid.uuid4(), data=document.model_dump(mode="json"))
    session.add(row)
    await session.commit()
    return StoredDocument(id=row.id, document=document)


@app.get("/documents/{id}")
async def read_document(id: uuid.UUID, session: SessionDep) -> StoredDocument:
    row = await session.get(DocumentRow, id)
    if row is None:
        raise HTTPException(status_code=404, detail="document not found")
    return StoredDocument(id=id, document=SlideDocument.model_validate(row.data))
