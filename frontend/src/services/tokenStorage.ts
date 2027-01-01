const TOKEN_KEY = "employee360.accessToken";

// The API currently issues bearer tokens, not HttpOnly cookies. Keep the token
// for this tab session only; JavaScript can still read it, so XSS remains a risk.
export const tokenStorage = {
  get: () => window.sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => window.sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => window.sessionStorage.removeItem(TOKEN_KEY),
};
