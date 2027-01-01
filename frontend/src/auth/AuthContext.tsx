import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { getCurrentUser, login as loginRequest } from "../services/authService";
import { tokenStorage } from "../services/tokenStorage";
import type { CurrentUser, LoginCredentials } from "../types/auth";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const logout = useCallback(() => {
    tokenStorage.clear();
    setUser(null);
    setIsLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    const restoreSession = async () => {
      if (!tokenStorage.get()) {
        if (active) setIsLoading(false);
        return;
      }
      try {
        const currentUser = await getCurrentUser();
        if (active) setUser(currentUser);
      } catch {
        tokenStorage.clear();
        if (active) setUser(null);
      } finally {
        if (active) setIsLoading(false);
      }
    };
    const onUnauthorized = () => logout();
    const onForbidden = () => navigate("/forbidden");
    window.addEventListener("employee360:unauthorized", onUnauthorized);
    window.addEventListener("employee360:forbidden", onForbidden);
    void restoreSession();
    return () => {
      active = false;
      window.removeEventListener("employee360:unauthorized", onUnauthorized);
      window.removeEventListener("employee360:forbidden", onForbidden);
    };
  }, [logout, navigate]);

  const authenticate = useCallback(async (credentials: LoginCredentials) => {
    setIsLoading(true);
    try {
      const tokenResponse = await loginRequest(credentials);
      tokenStorage.set(tokenResponse.access_token);
      const currentUser = await getCurrentUser();
      setUser(currentUser);
    } catch (error) {
      tokenStorage.clear();
      setUser(null);
      throw error;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const value = useMemo(
    () => ({ user, isLoading, login: authenticate, logout }),
    [user, isLoading, authenticate, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
