import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, loadSandbox, loadSession, saveSandbox, saveSession } from "./lib";

const AuthContext = createContext(null);

// Who is using the app (an account, or a guest passenger) and which private demo they are in.
export function AuthProvider({ children }) {
  const [session, setSession] = useState(loadSession);
  const [sandbox, setSandbox] = useState(loadSandbox);
  const [sandboxError, setSandboxError] = useState(null);

  // Make sure this browser has its own private demo (created once, kept in this browser).
  const newDemo = useCallback(async () => {
    const { code } = await api("/api/sandbox", { method: "POST" });
    saveSandbox(code);
    setSandbox(code);
    return code;
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (sandbox) {
          try {
            await api(`/api/sandbox/${sandbox}`);
            return;
          } catch (e) {
            if (e.status !== 404) return;          // offline or server busy: keep the code we have
          }
        }
        if (!cancelled) await newDemo();
      } catch (e) {
        if (!cancelled) setSandboxError(e);
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const value = useMemo(() => {
    const token = session?.token;
    const store = (s) => {
      saveSession(s);
      setSession(s);
      return s.user;
    };
    return {
      user: session?.user || null,
      guest: !!session?.guest,
      entered: !!(session?.user || session?.guest),   // logged in, or chose to continue as a guest
      token,
      isOperator: ["OPERATOR", "ADMIN"].includes(session?.user?.role),
      sandbox,
      sandboxError,
      newDemo,
      joinDemo: async (code) => {
        const info = await api(`/api/sandbox/${encodeURIComponent(code.trim().toUpperCase())}`);
        saveSandbox(info.code);
        setSandbox(info.code);
        return info;
      },
      login: async (email, password) => store(await api("/api/auth/login", { method: "POST", body: { email, password } })),
      register: async (name, email, password) =>
        store(await api("/api/auth/register", { method: "POST", body: { name, email, password } })),
      continueAsGuest: () => store({ guest: true, user: null }),
      logout: () => {
        saveSession(null);
        setSession(null);
      },
      // API call with the session token; on an expired session the user is sent back to log in.
      call: async (path, opts = {}) => {
        try {
          return await api(path, { ...opts, token });
        } catch (e) {
          if (e.status === 401 && token) {
            saveSession(null);
            setSession(null);
          }
          throw e;
        }
      },
    };
  }, [session, sandbox, sandboxError, newDemo]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
