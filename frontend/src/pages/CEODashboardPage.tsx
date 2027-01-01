import { useEffect, useState } from "react";
import axios from "axios";
import { Activity, Building2, CalendarDays, CircleCheck, Clock3, UsersRound } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import DashboardPanel from "../components/dashboard/DashboardPanel";
import { ChartEmptyState, ChartLoadingState, DashboardError } from "../components/dashboard/DashboardState";
import MetricCard from "../components/dashboard/MetricCard";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { getDashboardDistributions, getDashboardSummary, getDashboardTrends } from "../services/dashboardService";
import type { DashboardDistributions, DashboardSummary, DashboardTrends } from "../types/dashboard";

const STATUS_COLORS = ["#4f46e5", "#0f9f79", "#f59e0b", "#e11d48"];
const ATTENDANCE_COLORS = { present: "#0f9f79", absent: "#e11d48", half_day: "#f59e0b", work_from_home: "#6366f1" };
const LEAVE_COLORS = { submitted: "#6366f1", approved: "#0f9f79", rejected: "#e11d48", cancelled: "#94a3b8" };

function localDateString(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function shortDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function fullDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, {
    weekday: "long", month: "long", day: "numeric", year: "numeric",
  });
}

function getErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 401) return "Your session is no longer valid. Sign in again to continue.";
    if (error.response?.status === 403) return "You do not have permission to view the CEO dashboard.";
    if (!error.response) return "The dashboard service could not be reached. Check your connection and try again.";
  }
  return "Dashboard data could not be loaded. Please retry.";
}

export default function CEODashboardPage() {
  useDocumentTitle("CEO Dashboard");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [distributions, setDistributions] = useState<DashboardDistributions | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState("");
  const [overviewRetry, setOverviewRetry] = useState(0);
  const [startDate, setStartDate] = useState(() => {
    const start = new Date();
    start.setDate(start.getDate() - 13);
    return localDateString(start);
  });
  const [endDate, setEndDate] = useState(() => localDateString(new Date()));
  const [trends, setTrends] = useState<DashboardTrends | null>(null);
  const [trendsLoading, setTrendsLoading] = useState(true);
  const [trendsError, setTrendsError] = useState("");
  const [trendsRetry, setTrendsRetry] = useState(0);
  const [rangeError, setRangeError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setOverviewLoading(true);
    setOverviewError("");
    Promise.all([
      getDashboardSummary(controller.signal),
      getDashboardDistributions(controller.signal),
    ])
      .then(([summaryResponse, distributionResponse]) => {
        setSummary(summaryResponse);
        setDistributions(distributionResponse);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setOverviewError(getErrorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setOverviewLoading(false);
      });
    return () => controller.abort();
  }, [overviewRetry]);

  useEffect(() => {
    if (!startDate || !endDate) {
      setRangeError("Choose both a start date and an end date.");
      setTrendsError("");
      setTrendsLoading(false);
      return;
    }
    if (startDate > endDate) {
      setRangeError("Start date must be on or before the end date.");
      setTrendsError("");
      setTrendsLoading(false);
      return;
    }
    const days = (new Date(`${endDate}T00:00:00`).getTime() - new Date(`${startDate}T00:00:00`).getTime()) / 86_400_000 + 1;
    if (days > 365) {
      setRangeError("Choose a range of no more than 365 calendar days.");
      setTrendsError("");
      setTrendsLoading(false);
      return;
    }

    const controller = new AbortController();
    setRangeError("");
    setTrendsLoading(true);
    setTrendsError("");
    getDashboardTrends(startDate, endDate, controller.signal)
      .then(setTrends)
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setTrendsError(getErrorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setTrendsLoading(false);
      });
    return () => controller.abort();
  }, [startDate, endDate, trendsRetry]);

  const retryOverview = () => setOverviewRetry((value) => value + 1);
  const retryTrends = () => setTrendsRetry((value) => value + 1);

  return (
    <div className="mx-auto max-w-[1500px]">
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.15em] text-indigo-600">Executive overview</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">CEO Dashboard</h1>
          <p className="mt-2 text-sm text-slate-500">Workforce, attendance and leave at a glance.</p>
        </div>
        {summary && !overviewLoading && !overviewError && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <CalendarDays aria-hidden="true" size={15} />
            Attendance for {fullDate(summary.attendance_date)}
          </div>
        )}
      </div>

      {overviewError ? <DashboardError message={overviewError} onRetry={retryOverview} /> : overviewLoading || !summary || !distributions ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3" role="status" aria-label="Loading dashboard overview">
          {Array.from({ length: 6 }, (_, index) => <div key={index} className="metric-skeleton" />)}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <MetricCard label="Total employees" value={summary.employees.total} detail="Across the organization" icon={UsersRound} tone="indigo" />
            <MetricCard label="Active employees" value={summary.employees.active} detail="Current workforce" icon={CircleCheck} tone="emerald" />
            <MetricCard label="Departments" value={summary.organization.departments_total} detail="Organization structure" icon={Building2} tone="blue" />
            <MetricCard label="Designations" value={summary.organization.designations_total} detail="Defined roles" icon={Activity} tone="violet" />
            <MetricCard label="Present today" value={summary.attendance.present} detail={`${summary.attendance.recorded_total.toLocaleString()} attendance records`} icon={Clock3} tone="emerald" />
            <MetricCard label="Pending leave requests" value={summary.leave_requests.pending} detail={`${summary.leave_requests.approved.toLocaleString()} approved · ${summary.leave_requests.rejected.toLocaleString()} rejected`} icon={CalendarDays} tone="amber" />
          </div>

          <div className="mt-6 grid grid-cols-1 gap-5 xl:grid-cols-2">
            <DashboardPanel title="Employees by department" description="Employee counts returned by department">
              {distributions.by_department.length === 0 ? <ChartEmptyState message="No department distribution data is available." /> : (
                <div className="chart-wrap chart-wrap-tall">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={distributions.by_department} layout="vertical" margin={{ top: 2, right: 18, bottom: 2, left: 4 }}>
                      <CartesianGrid stroke="#eef2f7" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <YAxis dataKey="department_name" type="category" width={108} tickLine={false} axisLine={false} tick={{ fill: "#64748b", fontSize: 11 }} />
                      <Tooltip formatter={(value) => [Number(value).toLocaleString(), "Employees"]} cursor={{ fill: "#f8fafc" }} />
                      <Bar dataKey="employee_count" name="Employees" fill="#4f46e5" radius={[0, 5, 5, 0]} maxBarSize={22} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </DashboardPanel>

            <DashboardPanel title="Employees by designation" description="Employee counts returned by designation">
              {distributions.by_designation.length === 0 ? <ChartEmptyState message="No designation distribution data is available." /> : (
                <div className="chart-wrap chart-wrap-tall">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={distributions.by_designation} layout="vertical" margin={{ top: 2, right: 18, bottom: 2, left: 4 }}>
                      <CartesianGrid stroke="#eef2f7" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <YAxis dataKey="designation_name" type="category" width={120} tickLine={false} axisLine={false} tick={{ fill: "#64748b", fontSize: 10 }} />
                      <Tooltip formatter={(value) => [Number(value).toLocaleString(), "Employees"]} cursor={{ fill: "#f8fafc" }} />
                      <Bar dataKey="employee_count" name="Employees" fill="#0f9f79" radius={[0, 5, 5, 0]} maxBarSize={22} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </DashboardPanel>

            <DashboardPanel title="Employment status" description="Status mix from the summary response">
              {summary.employees.total === 0 ? <ChartEmptyState message="No employee status data is available." /> : (
                <div className="chart-wrap">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={[
                          { name: "Active", value: summary.employees.active },
                          { name: "Inactive", value: summary.employees.inactive },
                          { name: "Resigned", value: summary.employees.resigned },
                          { name: "Terminated", value: summary.employees.terminated },
                        ].filter((item) => item.value > 0)}
                        dataKey="value" nameKey="name" innerRadius="52%" outerRadius="75%" paddingAngle={3} stroke="white" strokeWidth={2}
                      >
                        {STATUS_COLORS.map((color) => <Cell key={color} fill={color} />)}
                      </Pie>
                      <Tooltip formatter={(value) => [Number(value).toLocaleString(), "Employees"]} />
                      <Legend verticalAlign="bottom" height={38} wrapperStyle={{ fontSize: 11, color: "#64748b" }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </DashboardPanel>

            <DashboardPanel title="Today’s attendance" description={`Recorded attendance · ${summary.attendance_date}`}>
              {summary.attendance.recorded_total === 0 ? <ChartEmptyState message="No attendance records were returned for this date." /> : (
                <div className="chart-wrap">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={[
                          { name: "Present", value: summary.attendance.present },
                          { name: "Absent", value: summary.attendance.absent },
                          { name: "Half day", value: summary.attendance.half_day },
                          { name: "Work from home", value: summary.attendance.work_from_home },
                        ].filter((item) => item.value > 0)}
                        dataKey="value" nameKey="name" innerRadius="52%" outerRadius="75%" paddingAngle={3} stroke="white" strokeWidth={2}
                      >
                        {Object.values(ATTENDANCE_COLORS).map((color) => <Cell key={color} fill={color} />)}
                      </Pie>
                      <Tooltip formatter={(value) => [Number(value).toLocaleString(), "Records"]} />
                      <Legend verticalAlign="bottom" height={38} wrapperStyle={{ fontSize: 11, color: "#64748b" }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </DashboardPanel>
          </div>

          <DashboardPanel title="Workforce trends" description="Attendance and leave activity over the selected date range" className="mt-5">
            <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <p className="text-xs text-slate-500">Daily counts from attendance records and leave request events.</p>
              <div className="flex flex-wrap items-end gap-3">
                <label className="date-field">
                  <span>From</span>
                  <input type="date" value={startDate} max={endDate} onChange={(event) => setStartDate(event.target.value)} />
                </label>
                <label className="date-field">
                  <span>To</span>
                  <input type="date" value={endDate} min={startDate} max={localDateString(new Date())} onChange={(event) => setEndDate(event.target.value)} />
                </label>
              </div>
            </div>
            {rangeError && <p className="mb-3 text-xs font-medium text-rose-600" role="alert">{rangeError}</p>}
            {rangeError ? <ChartEmptyState message="Choose a valid date range to load trends." /> : trendsError ? <DashboardError message={trendsError} onRetry={retryTrends} /> : trendsLoading || !trends ? <ChartLoadingState /> : (
              <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
                <div className="trend-card">
                  <h3 className="mb-2 text-xs font-semibold text-slate-700">Attendance by day</h3>
                  {trends.attendance.length === 0 || trends.attendance.every((point) => point.recorded_total === 0) ? <ChartEmptyState /> : (
                    <div className="chart-wrap chart-wrap-trend">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={trends.attendance} margin={{ top: 8, right: 8, bottom: 0, left: -18 }}>
                          <CartesianGrid stroke="#eef2f7" strokeDasharray="3 3" />
                          <XAxis dataKey="date" tickFormatter={shortDate} tickLine={false} axisLine={false} minTickGap={24} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                          <Tooltip labelFormatter={(label) => fullDate(String(label))} />
                          <Legend wrapperStyle={{ fontSize: 10, color: "#64748b" }} />
                          <Line type="monotone" dataKey="present" name="Present" stroke={ATTENDANCE_COLORS.present} strokeWidth={2.4} dot={false} />
                          <Line type="monotone" dataKey="absent" name="Absent" stroke={ATTENDANCE_COLORS.absent} strokeWidth={2} dot={false} />
                          <Line type="monotone" dataKey="half_day" name="Half day" stroke={ATTENDANCE_COLORS.half_day} strokeWidth={2} dot={false} />
                          <Line type="monotone" dataKey="work_from_home" name="Work from home" stroke={ATTENDANCE_COLORS.work_from_home} strokeWidth={2} dot={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
                <div className="trend-card">
                  <h3 className="mb-2 text-xs font-semibold text-slate-700">Leave request lifecycle events</h3>
                  {trends.leave_request_events.length === 0 || trends.leave_request_events.every((point) => point.submitted + point.approved + point.rejected + point.cancelled === 0) ? <ChartEmptyState /> : (
                    <div className="chart-wrap chart-wrap-trend">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={trends.leave_request_events} margin={{ top: 8, right: 8, bottom: 0, left: -18 }}>
                          <CartesianGrid stroke="#eef2f7" strokeDasharray="3 3" />
                          <XAxis dataKey="date" tickFormatter={shortDate} tickLine={false} axisLine={false} minTickGap={24} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                          <Tooltip labelFormatter={(label) => fullDate(String(label))} />
                          <Legend wrapperStyle={{ fontSize: 10, color: "#64748b" }} />
                          <Bar dataKey="submitted" name="Submitted" fill={LEAVE_COLORS.submitted} stackId="leave" />
                          <Bar dataKey="approved" name="Approved" fill={LEAVE_COLORS.approved} stackId="leave" />
                          <Bar dataKey="rejected" name="Rejected" fill={LEAVE_COLORS.rejected} stackId="leave" />
                          <Bar dataKey="cancelled" name="Cancelled" fill={LEAVE_COLORS.cancelled} stackId="leave" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>
            )}
          </DashboardPanel>
        </>
      )}
    </div>
  );
}
