import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.slideshow.document import SlideDocument

app = FastAPI(title="reach")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


documents: dict[str, SlideDocument] = {}


class StoredDocument(BaseModel):
    id: str
    document: SlideDocument


@app.post("/documents")
async def create_document(document: SlideDocument) -> StoredDocument:
    id = str(uuid.uuid4())
    documents[id] = document
    return StoredDocument(id=id, document=document)


@app.get("/documents/{id}")
async def read_document(id: str) -> StoredDocument:
    document = documents.get(id)
    if document is None:
        raise HTTPException(status_code=404, detail="document not found")
    return StoredDocument(id=id, document=document)
