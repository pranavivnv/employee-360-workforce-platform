from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EmploymentType = Literal["Full-time", "Part-time", "Contract", "Intern"]
EmploymentStatus = Literal["Active", "Inactive", "Resigned", "Terminated"]


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=30)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str = Field(min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    department_id: int = Field(gt=0)
    designation_id: int = Field(gt=0)
    manager_id: int | None = Field(default=None, gt=0)
    date_of_joining: date
    employment_type: EmploymentType
    location: str | None = Field(default=None, max_length=100)

    @field_validator("employee_code", "first_name", "last_name", "email", "phone", "location", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_code: str | None = Field(default=None, min_length=1, max_length=30)
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    department_id: int | None = Field(default=None, gt=0)
    designation_id: int | None = Field(default=None, gt=0)
    manager_id: int | None = Field(default=None, gt=0)
    date_of_joining: date | None = None
    employment_type: EmploymentType | None = None
    location: str | None = Field(default=None, max_length=100)

    @field_validator("employee_code", "first_name", "last_name", "email", "phone", "location", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_an_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one employee field must be supplied")
        return self


class EmployeeManagerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    employee_code: str
    first_name: str
    last_name: str | None
    email: str


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    employee_code: str
    first_name: str
    last_name: str | None
    email: str
    phone: str | None
    department_id: int
    department_name: str
    designation_id: int
    designation_name: str
    manager_id: int | None
    manager: EmployeeManagerResponse | None
    date_of_joining: date
    employment_type: EmploymentType
    employment_status: EmploymentStatus
    location: str | None
    created_at: datetime
    updated_at: datetime


class EmployeeListResponse(BaseModel):
    items: list[EmployeeResponse]
    total: int
    skip: int
    limit: int
