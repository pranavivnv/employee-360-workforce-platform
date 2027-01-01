from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DesignationCreate(BaseModel):
    designation_name: str = Field(min_length=1, max_length=100)
    department_id: int | None = None
    description: str | None = None

    @field_validator("designation_name")
    @classmethod
    def trim_designation_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Designation name cannot be empty")
        return value


class DesignationUpdate(DesignationCreate):
    pass


class DesignationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    designation_id: int
    designation_name: str
    department_id: int | None
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DesignationListResponse(BaseModel):
    items: list[DesignationResponse]
    total: int
    skip: int
    limit: int
