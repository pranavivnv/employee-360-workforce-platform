import axios from "axios";
import type { InternalAxiosRequestConfig } from "axios";

import { tokenStorage } from "./tokenStorage";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1",
  headers: {
    Accept: "application/json",
  },
  timeout: 10_000,
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStorage.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error)) {
      if (error.response?.status === 401) {
        const hadToken = Boolean(tokenStorage.get());
        tokenStorage.clear();
        if (hadToken) window.dispatchEvent(new Event("employee360:unauthorized"));
      } else if (error.response?.status === 403) {
        window.dispatchEvent(new Event("employee360:forbidden"));
      }
    }
    return Promise.reject(error);
  },
);

export default apiClient;
