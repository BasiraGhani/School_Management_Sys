"""Student photo and documents (FR-STU-5)."""

from datetime import datetime

from pydantic import BaseModel

from app.modules.documents.models import DocumentKind


class PhotoRead(BaseModel):
    photo_url: str


class DocumentRead(BaseModel):
    id: int
    student_id: int
    kind: DocumentKind
    original_name: str
    mime_type: str
    size_bytes: int
    uploaded_by_name: str
    created_at: datetime
    download_url: str
