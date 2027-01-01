import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import axios from "axios";

import { useAuth } from "../auth/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import type { AppRole } from "../types/auth";

interface LoginLocationState {
  from?: { pathname?: string };
}

const ROLE_PATHS: Record<AppRole, string> = {
  CEO: "/ceo",
  HR: "/hr",
  MANAGER: "/manager",
  EMPLOYEE: "/employee",
};

export function getRoleHome(roleNames: string[]) {
  const roles = new Set(roleNames.map((role) => role.trim().toUpperCase()));
  const preferredRole = (["CEO", "HR", "MANAGER", "EMPLOYEE"] as const).find((role) => roles.has(role));
  return preferredRole ? ROLE_PATHS[preferredRole] : "/forbidden";
}

export function getLoginError(error: unknown) {
  if (!axios.isAxiosError(error)) return "We could not sign you in. Please try again.";
  if (error.response?.status === 401) return "Email or password is incorrect.";
  if (error.response?.status === 403) return "Your account does not have access to this application.";
  if (!error.response) return "Could not reach the service. Check your connection and try again.";
  return "Sign in is temporarily unavailable. Please try again.";
}

export default function LoginPage() {
  useDocumentTitle("Sign in");
  const { user, isLoading, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (isLoading) return <div className="auth-loading" role="status">Checking your session…</div>;
  if (user) return <Navigate to={getRoleHome(user.role_names)} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setIsSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      const state = location.state as LoginLocationState | null;
      const requestedPath = state?.from?.pathname;
      navigate(requestedPath && requestedPath !== "/login" ? requestedPath : "/", { replace: true });
    } catch (error) {
      setErrorMessage(getLoginError(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <div className="login-brand-mark" aria-hidden="true">360</div>
        <p className="login-eyebrow">Employee 360°</p>
        <h1 id="login-title">Welcome back</h1>
        <p className="login-intro">Sign in with your company account to continue.</p>

        <form className="login-form" onSubmit={handleSubmit}>
          <label htmlFor="email">Work email</label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="username"
            inputMode="email"
            maxLength={255}
            placeholder="you@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />

          <label htmlFor="password">Password</label>
          <div className="password-field">
            <LockKeyhole aria-hidden="true" className="password-lock" size={17} />
            <input
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              maxLength={1024}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
            <button
              className="password-toggle"
              type="button"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
            >
              {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
            </button>
          </div>

          {errorMessage && <p className="form-error" role="alert">{errorMessage}</p>}

          <button className="login-submit" type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Signing in…" : "Sign in"}
            {!isSubmitting && <ArrowRight aria-hidden="true" size={17} />}
          </button>
        </form>
        <p className="login-help">Need access? Contact your company administrator.</p>
        <Link className="login-home-link" to="/">Employee 360° secure access</Link>
      </section>
      <p className="login-footer">Protected company access · Employee 360°</p>
    </main>
  );
}
