import { AlertCircle, RefreshCw } from "lucide-react";

export function ChartLoadingState() {
  return (
    <div className="chart-state" role="status" aria-label="Loading dashboard data">
      <span className="loading-pulse" />
      <span className="loading-pulse loading-pulse-short" />
    </div>
  );
}

export function ChartEmptyState({ message = "No data available for this period." }: { message?: string }) {
  return <div className="chart-empty">{message}</div>;
}

export function DashboardError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="dashboard-error" role="alert">
      <AlertCircle aria-hidden="true" size={19} />
      <span>{message}</span>
      <button type="button" onClick={onRetry} aria-label="Retry loading dashboard">
        <RefreshCw aria-hidden="true" size={16} /> Retry
      </button>
    </div>
  );
}
