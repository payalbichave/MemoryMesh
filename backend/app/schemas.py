import json
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=120)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        return value.strip()


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    display_name: str
    auth_provider: str = "local"
    is_demo: bool = False


class TokenView(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserView


class GoogleExchangeRequest(BaseModel):
    code: str = Field(min_length=8, max_length=2000)


MAX_METADATA_BYTES = 8000


class MemoryCreate(BaseModel):
    statement: str = Field(min_length=4, max_length=10000)
    context: str | None = Field(default=None, max_length=255)
    source_type: str = Field(default="user_input", max_length=40)
    source_name: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=2000)
    source_author: str | None = Field(default=None, max_length=255)
    source_reliability: float = Field(default=0.75, ge=0, le=1)
    effective_date: datetime | None = None
    effective_end: datetime | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    metadata: dict = Field(default_factory=dict)

    @field_validator("statement")
    @classmethod
    def check_statement(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 4:
            raise ValueError("Statement must contain at least 4 non-space characters")
        return stripped

    @field_validator("metadata")
    @classmethod
    def limit_metadata(cls, value: dict) -> dict:
        if len(json.dumps(value, default=str)) > MAX_METADATA_BYTES:
            raise ValueError(f"metadata must be at most {MAX_METADATA_BYTES} bytes when serialized")
        return value

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.effective_date and self.effective_end and self.effective_end < self.effective_date:
            raise ValueError("effective_end cannot be earlier than effective_date")
        return self


class MemoryCorrection(BaseModel):
    value: str = Field(min_length=1, max_length=2000)
    valid_from: datetime | None = None
    note: str = Field(default="Correction", max_length=2000)

    @field_validator("value")
    @classmethod
    def value_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The corrected value cannot be blank")
        return value


class ResolutionRequest(BaseModel):
    action: str = Field(pattern="^(accept_new|keep_existing|keep_both|modify_existing|reject_new)$")
    note: str | None = Field(default=None, max_length=2000)
    modified_value: str | None = Field(default=None, max_length=2000)

    @field_validator("modified_value")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class DependencyCreate(BaseModel):
    parent_memory_id: int
    dependent_memory_id: int
    relationship: str = Field(default="depends on", max_length=255)


class DependencyReview(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class EntityAliasCreate(BaseModel):
    canonical_entity: str = Field(min_length=1, max_length=255)
    alias: str = Field(min_length=1, max_length=255)

    @field_validator("canonical_entity", "alias")
    @classmethod
    def trim_entity_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Entity names cannot be blank")
        return value


class SearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    as_of: datetime | None = None



class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    as_of: datetime | None = None

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Message cannot be blank")
        return value
