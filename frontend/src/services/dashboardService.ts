import apiClient from "./apiClient";
import type { DashboardDistributions, DashboardSummary, DashboardTrends } from "../types/dashboard";

export async function getDashboardSummary(signal?: AbortSignal) {
  const { data } = await apiClient.get<DashboardSummary>("/dashboard/summary", { signal });
  return data;
}

export async function getDashboardDistributions(signal?: AbortSignal) {
  const { data } = await apiClient.get<DashboardDistributions>("/dashboard/distributions", { signal });
  return data;
}

export async function getDashboardTrends(
  startDate: string,
  endDate: string,
  signal?: AbortSignal,
) {
  const { data } = await apiClient.get<DashboardTrends>("/dashboard/trends", {
    params: { start_date: startDate, end_date: endDate },
    signal,
  });
  return data;
}
