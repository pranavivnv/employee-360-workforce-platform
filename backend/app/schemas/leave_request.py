from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LeaveRequestStatus = Literal["Pending", "Approved", "Rejected", "Cancelled"]


class LeaveRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: int = Field(gt=0)
    leave_type_id: int = Field(gt=0)
    start_date: date
    end_date: date
    requested_days: Decimal = Field(gt=0, max_digits=6, decimal_places=2)
    reason: str = Field(min_length=1)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Reason cannot be empty")
        return value

    @model_validator(mode="after")
    def validate_dates_and_days(self):
        validate_request_period(self.start_date, self.end_date, self.requested_days)
        return self


class LeaveRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    leave_request_id: int
    employee_id: int
    employee_code: str
    employee_name: str
    leave_type_id: int
    leave_name: str
    start_date: date
    end_date: date
    requested_days: Decimal
    reason: str
    status: LeaveRequestStatus
    reviewed_by: int | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LeaveRequestListResponse(BaseModel):
    items: list[LeaveRequestResponse]
    total: int
    skip: int
    limit: int


def validate_request_period(start_date: date, end_date: date, requested_days: Decimal) -> None:
    if start_date > end_date:
        raise ValueError("start_date cannot be later than end_date")
    if start_date.year != end_date.year:
        raise ValueError("A leave request must fit within one calendar year")
    if not 2000 <= start_date.year <= 2100:
        raise ValueError("Leave request year must be between 2000 and 2100")
    if requested_days > Decimal((end_date - start_date).days + 1):
        raise ValueError("requested_days cannot exceed the inclusive date range")
