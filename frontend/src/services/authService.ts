import apiClient from "./apiClient";
import type { CurrentUser, LoginCredentials, TokenResponse } from "../types/auth";

export async function login(credentials: LoginCredentials): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/auth/login", credentials);
  if (data.token_type.toLowerCase() !== "bearer" || !data.access_token) {
    throw new Error("The authentication service returned an unsupported response.");
  }
  return data;
}

export async function getCurrentUser(): Promise<CurrentUser> {
  const { data } = await apiClient.get<CurrentUser>("/auth/me");
  return data;
}
