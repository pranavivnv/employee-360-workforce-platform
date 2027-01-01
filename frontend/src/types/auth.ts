export const APP_ROLES = ["CEO", "HR", "MANAGER", "EMPLOYEE"] as const;

export type AppRole = (typeof APP_ROLES)[number];

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
}

export interface CurrentUser {
  user_id: number;
  email: string | null;
  employee_id: number | null;
  is_active: boolean;
  role_names: string[];
}
