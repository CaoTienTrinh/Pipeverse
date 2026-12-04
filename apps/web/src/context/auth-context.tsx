"use client";

import { Code2, Database, LogOut } from "lucide-react";
import Link from "next/link";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  api,
  getStoredToken,
  setStoredToken,
  type AuthUser,
  type AuthWorkspace,
} from "@/lib/api";

interface AuthContextValue {
  user: AuthUser | null;
  workspaces: AuthWorkspace[];
  loading: boolean;
  setSession: (
    token: string,
    user: AuthUser,
    workspaces: AuthWorkspace[],
  ) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [workspaces, setWorkspaces] = useState<AuthWorkspace[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (cancelled) return;
      const token = getStoredToken();
      if (!token) {
        setLoading(false);
        return;
      }
      api
        .me()
        .then((res) => {
          if (cancelled) return;
          setUser(res.user);
          setWorkspaces(res.workspaces);
        })
        .catch(() => {
          if (!cancelled) setStoredToken(null);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const setSession = useCallback(
    (token: string, nextUser: AuthUser, nextWorkspaces: AuthWorkspace[]) => {
      setStoredToken(token);
      setUser(nextUser);
      setWorkspaces(nextWorkspaces);
    },
    [],
  );

  const logout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setWorkspaces([]);
  }, []);

  const value = useMemo(
    () => ({ user, workspaces, loading, setSession, logout }),
    [user, workspaces, loading, setSession, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}

export function TopNav() {
  const { user, workspaces, loading, logout } = useAuth();
  const activeWorkspace = workspaces[0];

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/85 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="inline-flex size-7 items-center justify-center rounded-lg bg-primary text-xs font-bold text-primary-foreground">
              <Database className="size-4" />
            </span>
            <span className="text-base font-semibold tracking-tight">
              Pipeverse
            </span>
          </Link>
          <nav className="flex items-center gap-1">
            <Link
              href="/"
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              Datasets & Catalog
            </Link>
            <Link
              href="/developer"
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              <Code2 className="size-3.5" />
              API & MCP Tools
            </Link>
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          {loading ? (
            <span className="text-xs text-muted-foreground">Đang tải...</span>
          ) : user ? (
            <>
              <Badge variant="secondary" className="hidden sm:inline-flex">
                {activeWorkspace?.name ?? "Workspace"} • {user.email}
              </Badge>
              <Button variant="outline" size="sm" onClick={logout}>
                <LogOut className="size-3.5" />
                Đăng xuất
              </Button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                Đăng nhập
              </Link>
              <Link
                href="/register"
                className={buttonVariants({ variant: "default", size: "sm" })}
              >
                Đăng ký
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
