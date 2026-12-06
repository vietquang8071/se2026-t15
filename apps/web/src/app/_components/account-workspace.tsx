"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { ReactNode } from "react";
import { AppApiError, connectionMessage, requestApp } from "@/lib/app-api";
import type { User } from "@/lib/app-api";
import {
  announceSessionChange,
  subscribeToSessionChanges,
} from "@/lib/session-events";
import { Brand, Button, ThemeToggle } from "./ui";

export function redirectIfSignedOut(error: unknown) {
  if (!(error instanceof AppApiError) || error.status !== 401) return false;
  window.location.replace("/sign-in");
  return true;
}

export default function AccountWorkspace({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] = useState<User>();
  const [checking, setChecking] = useState(true);
  const [sessionError, setSessionError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const content = useRef<HTMLDivElement>(null);
  const sessionRequest = useRef<AbortController | null>(null);
  const logoutRequest = useRef<AbortController | null>(null);

  const readSession = useCallback(() => {
    if (logoutRequest.current) return;
    sessionRequest.current?.abort();
    const controller = new AbortController();
    sessionRequest.current = controller;
    void requestApp<User>("/api/auth/session", {
      signal: controller.signal,
    }).then(
      (current) => {
        if (controller.signal.aborted) return;
        setUser(current);
        setChecking(false);
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setUser(undefined);
        if (redirectIfSignedOut(error)) return;
        setSessionError(
          connectionMessage(error, "Không thể xác minh phiên đăng nhập."),
        );
        setChecking(false);
      },
    );
  }, []);

  const checkSession = useCallback(() => {
    if (logoutRequest.current) return;
    setChecking(true);
    setSessionError("");
    readSession();
  }, [readSession]);

  const hidePrivateContent = useCallback(() => {
    sessionRequest.current?.abort();
    // Hide old metadata before the browser or React can cache the current page.
    if (content.current) content.current.hidden = true;
    setChecking(true);
  }, []);

  useLayoutEffect(
    () => () => {
      hidePrivateContent();
      logoutRequest.current?.abort();
      logoutRequest.current = null;
      setLoggingOut(false);
    },
    [hidePrivateContent],
  );

  useEffect(() => {
    function onVisibilityChange() {
      if (document.visibilityState === "hidden") hidePrivateContent();
      else checkSession();
    }

    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) checkSession();
    }

    const unsubscribe = subscribeToSessionChanges(() => {
      hidePrivateContent();
      setUser(undefined);
      checkSession();
    });
    readSession();
    window.addEventListener("pagehide", hidePrivateContent);
    window.addEventListener("pageshow", onPageShow);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      unsubscribe();
      sessionRequest.current?.abort();
      window.removeEventListener("pagehide", hidePrivateContent);
      window.removeEventListener("pageshow", onPageShow);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [checkSession, hidePrivateContent, readSession]);

  async function logout() {
    if (logoutRequest.current) return;
    sessionRequest.current?.abort();
    const controller = new AbortController();
    logoutRequest.current = controller;
    setLoggingOut(true);
    setLogoutError("");
    try {
      await requestApp<void>("/api/auth/logout", {
        method: "POST",
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setUser(undefined);
      announceSessionChange();
      window.location.replace("/sign-in");
    } catch (error) {
      if (controller.signal.aborted) return;
      setLogoutError(
        connectionMessage(error, "Không thể đăng xuất. Vui lòng thử lại."),
      );
      setLoggingOut(false);
      logoutRequest.current = null;
      checkSession();
    }
  }

  return (
    <div className="pilot-workspace">
      <header className="pilot-header">
        <Brand />
        <div className="pilot-actions">
          <Link href="/demo">Bản demo</Link>
          <ThemeToggle />
          {user && !checking && (
            <Button
              variant="secondary"
              type="button"
              disabled={loggingOut}
              onClick={logout}
            >
              {loggingOut ? "Đang đăng xuất…" : "Đăng xuất"}
            </Button>
          )}
        </div>
      </header>
      <main className="pilot-main">
        {checking && <p role="status">Đang kiểm tra phiên đăng nhập…</p>}
        {sessionError && (
          <div className="pilot-card">
            <p role="alert">{sessionError}</p>
            <Button type="button" variant="secondary" onClick={checkSession}>
              Thử lại
            </Button>
          </div>
        )}
        {logoutError && (
          <p role="alert" className="field-error">
            {logoutError}
          </p>
        )}
        <div ref={content} hidden={checking || loggingOut || !user}>
          {user && (
            <div key={user.id}>
              <p className="pilot-account">
                Đã đăng nhập với tên <strong>{user.name}</strong>
              </p>
              {children}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
