from datetime import date

from pydantic import BaseModel


class EmployeeMetrics(BaseModel):
    total: int
    active: int
    inactive: int
    resigned: int
    terminated: int


class OrganizationMetrics(BaseModel):
    departments_total: int
    designations_total: int


class AttendanceMetrics(BaseModel):
    present: int
    absent: int
    half_day: int
    work_from_home: int
    recorded_total: int


class LeaveRequestMetrics(BaseModel):
    pending: int
    approved: int
    rejected: int


class DashboardSummaryResponse(BaseModel):
    attendance_date: date
    employees: EmployeeMetrics
    organization: OrganizationMetrics
    attendance: AttendanceMetrics
    leave_requests: LeaveRequestMetrics


class EmployeeStatusBreakdown(BaseModel):
    active: int
    inactive: int
    resigned: int
    terminated: int


class DepartmentDistribution(BaseModel):
    department_id: int
    department_name: str
    employee_count: int
    status_breakdown: EmployeeStatusBreakdown


class DesignationDistribution(BaseModel):
    designation_id: int
    designation_name: str
    department_id: int | None
    employee_count: int
    status_breakdown: EmployeeStatusBreakdown


class DashboardDistributionsResponse(BaseModel):
    by_department: list[DepartmentDistribution]
    by_designation: list[DesignationDistribution]


class AttendanceTrendPoint(BaseModel):
    date: date
    present: int
    absent: int
    half_day: int
    work_from_home: int
    recorded_total: int


class LeaveRequestEventTrendPoint(BaseModel):
    date: date
    submitted: int
    approved: int
    rejected: int
    cancelled: int


class DashboardTrendsResponse(BaseModel):
    start_date: date
    end_date: date
    attendance: list[AttendanceTrendPoint]
    leave_request_events: list[LeaveRequestEventTrendPoint]
