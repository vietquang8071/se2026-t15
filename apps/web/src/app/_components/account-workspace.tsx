"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AppApiError, connectionMessage, requestApp } from "@/lib/app-api";
import type { User } from "@/lib/app-api";
import { Brand, Button, ThemeToggle } from "./ui";

export function redirectIfSignedOut(error: unknown) {
  if (!(error instanceof AppApiError) || error.status !== 401) return false;
  window.location.replace("/sign-in");
  return true;
}

export default function AccountWorkspace({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User>();
  const [checking, setChecking] = useState(true);
  const [sessionError, setSessionError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const content = useRef<HTMLDivElement>(null);
  const sessionRequest = useRef<AbortController | null>(null);
  const logoutRequest = useRef<AbortController | null>(null);

  async function readSession() {
    if (logoutRequest.current) return;
    sessionRequest.current?.abort();
    const controller = new AbortController();
    sessionRequest.current = controller;
    try {
      const current = await requestApp<User>("/api/auth/session", { signal: controller.signal });
      if (controller.signal.aborted) return;
      setUser(current);
      setChecking(false);
    } catch (error) {
      if (controller.signal.aborted) return;
      setUser(undefined);
      if (redirectIfSignedOut(error)) return;
      setSessionError(connectionMessage(error, "Không thể xác minh phiên đăng nhập."));
      setChecking(false);
    }
  }

  function checkSession() {
    if (logoutRequest.current) return;
    setChecking(true);
    setSessionError("");
    void readSession();
  }

  useEffect(() => {
    function hidePrivateContent() {
      sessionRequest.current?.abort();
      // Hide the DOM synchronously before a document can enter the back/forward cache.
      if (content.current) content.current.hidden = true;
    }

    function onVisibilityChange() {
      if (document.visibilityState === "hidden") hidePrivateContent();
      else checkSession();
    }

    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) checkSession();
    }

    void readSession();
    window.addEventListener("pagehide", hidePrivateContent);
    window.addEventListener("pageshow", onPageShow);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      sessionRequest.current?.abort();
      logoutRequest.current?.abort();
      window.removeEventListener("pagehide", hidePrivateContent);
      window.removeEventListener("pageshow", onPageShow);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, []);

  async function logout() {
    if (logoutRequest.current) return;
    sessionRequest.current?.abort();
    const controller = new AbortController();
    logoutRequest.current = controller;
    setLoggingOut(true);
    setLogoutError("");
    try {
      await requestApp<void>("/api/auth/logout", { method: "POST", signal: controller.signal });
      if (controller.signal.aborted) return;
      setUser(undefined);
      window.location.replace("/sign-in");
    } catch (error) {
      if (controller.signal.aborted) return;
      setLogoutError(connectionMessage(error, "Không thể đăng xuất. Vui lòng thử lại."));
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
            <Button variant="secondary" type="button" disabled={loggingOut} onClick={logout}>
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
            <Button type="button" variant="secondary" onClick={checkSession}>Thử lại</Button>
          </div>
        )}
        {logoutError && <p role="alert" className="field-error">{logoutError}</p>}
        <div ref={content} hidden={checking || loggingOut || !user}>
          {user && (
            <div key={user.id}>
              <p className="pilot-account">Đã đăng nhập với tên <strong>{user.name}</strong></p>
              {children}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
