from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AttendanceStatus = Literal["Present", "Absent", "Half-day", "Work-from-home"]


class AttendanceCreate(BaseModel):
    employee_id: int = Field(gt=0)
    attendance_date: date
    check_in: datetime | None = None
    check_out: datetime | None = None
    status: AttendanceStatus
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_times(self):
        validate_attendance_times(self.status, self.check_in, self.check_out)
        return self


class AttendanceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attendance_date: date | None = None
    check_in: datetime | None = None
    check_out: datetime | None = None
    status: AttendanceStatus | None = None
    remarks: str | None = None

    @model_validator(mode="after")
    def require_an_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one attendance field must be supplied")
        return self


class AttendanceEmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    employee_code: str
    first_name: str
    last_name: str | None
    department_id: int
    department_name: str
    designation_id: int
    designation_name: str
    employment_status: str


class AttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attendance_id: int
    employee_id: int
    attendance_date: date
    check_in: datetime | None
    check_out: datetime | None
    status: AttendanceStatus
    remarks: str | None
    created_at: datetime
    updated_at: datetime
    employee: AttendanceEmployeeResponse


class AttendanceListResponse(BaseModel):
    items: list[AttendanceResponse]
    total: int
    skip: int
    limit: int


class AttendanceSummaryResponse(BaseModel):
    attendance_date: date
    department_id: int | None
    status_filter: AttendanceStatus | None
    counts: dict[str, int]
    total: int


def validate_attendance_times(
    status: AttendanceStatus | str,
    check_in: datetime | None,
    check_out: datetime | None,
) -> None:
    if status == "Absent":
        if check_in is not None or check_out is not None:
            raise ValueError("Absent attendance requires both check_in and check_out to be null")
        return
    if check_in is None or check_out is None:
        raise ValueError(f"{status} attendance requires both check_in and check_out")
    try:
        earlier = check_out < check_in
    except TypeError as exc:
        raise ValueError("check_in and check_out must use compatible time zones") from exc
    if earlier:
        raise ValueError("check_out cannot be earlier than check_in")
