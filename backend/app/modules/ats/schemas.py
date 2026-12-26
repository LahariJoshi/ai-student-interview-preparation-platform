from uuid import UUID
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class JobDescriptionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    company_name: Optional[str] = Field(default=None, max_length=255)
    description_text: str = Field(..., min_length=1, max_length=20000)

    @field_validator("title", "description_text")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace only.")
        return cleaned

    @field_validator("company_name")
    @classmethod
    def normalize_company_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class JobDescriptionOut(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    company_name: Optional[str] = None
    description_text: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobDescriptionListOut(BaseModel):
    job_descriptions: List[JobDescriptionOut]
    total_count: int


class MessageResponse(BaseModel):
    message: str

from uuid import UUID

from pydantic import BaseModel


class SemanticAnalysisRequest(BaseModel):
    resume_id: UUID
    job_description_id: UUID
    model: Optional[str] = None