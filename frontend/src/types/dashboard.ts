export interface DashboardSummary {
  attendance_date: string;
  employees: {
    total: number;
    active: number;
    inactive: number;
    resigned: number;
    terminated: number;
  };
  organization: {
    departments_total: number;
    designations_total: number;
  };
  attendance: {
    present: number;
    absent: number;
    half_day: number;
    work_from_home: number;
    recorded_total: number;
  };
  leave_requests: {
    pending: number;
    approved: number;
    rejected: number;
  };
}

export interface EmployeeStatusBreakdown {
  active: number;
  inactive: number;
  resigned: number;
  terminated: number;
}

export interface DepartmentDistribution {
  department_id: number;
  department_name: string;
  employee_count: number;
  status_breakdown: EmployeeStatusBreakdown;
}

export interface DesignationDistribution {
  designation_id: number;
  designation_name: string;
  department_id: number | null;
  employee_count: number;
  status_breakdown: EmployeeStatusBreakdown;
}

export interface DashboardDistributions {
  by_department: DepartmentDistribution[];
  by_designation: DesignationDistribution[];
}

export interface AttendanceTrendPoint {
  date: string;
  present: number;
  absent: number;
  half_day: number;
  work_from_home: number;
  recorded_total: number;
}

export interface LeaveRequestEventTrendPoint {
  date: string;
  submitted: number;
  approved: number;
  rejected: number;
  cancelled: number;
}

export interface DashboardTrends {
  start_date: string;
  end_date: string;
  attendance: AttendanceTrendPoint[];
  leave_request_events: LeaveRequestEventTrendPoint[];
}
