from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LeaveTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    leave_name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    is_paid: bool = True

    @field_validator("leave_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Leave name cannot be empty")
        return value


class LeaveTypeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    leave_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_paid: bool | None = None

    @field_validator("leave_name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Leave name cannot be empty")
        return value

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one leave type field must be supplied")
        return self


class LeaveTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    leave_type_id: int
    leave_name: str
    description: str | None
    is_paid: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LeaveTypeListResponse(BaseModel):
    items: list[LeaveTypeResponse]
    total: int
    skip: int
    limit: int
