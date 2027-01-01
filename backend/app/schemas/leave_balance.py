from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

class LeaveBalanceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: int = Field(gt=0)
    leave_type_id: int = Field(gt=0)
    calendar_year: int = Field(ge=2000, le=2100)
    allocated_days: Decimal = Field(default=Decimal("0"), ge=0, max_digits=6, decimal_places=2)
    carried_forward_days: Decimal = Field(default=Decimal("0"), ge=0, max_digits=6, decimal_places=2)


class LeaveBalanceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allocated_days: Decimal | None = Field(default=None, ge=0, max_digits=6, decimal_places=2)
    carried_forward_days: Decimal | None = Field(default=None, ge=0, max_digits=6, decimal_places=2)

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one allocation field must be supplied")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Allocation values cannot be null")
        return self


class LeaveBalanceResponse(BaseModel):
    balance_id: int
    employee_id: int
    employee_code: str
    employee_name: str
    leave_type_id: int
    leave_name: str
    calendar_year: int
    allocated_days: Decimal
    carried_forward_days: Decimal
    used_days: Decimal
    available_days: Decimal
    updated_at: datetime


class LeaveBalanceListResponse(BaseModel):
    items: list[LeaveBalanceResponse]
    total: int
    skip: int
    limit: int
