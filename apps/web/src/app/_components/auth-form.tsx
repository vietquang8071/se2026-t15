"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import Icon from "./icon";
import { Brand, Button, TextField, ThemeToggle } from "./ui";
import { requestApp } from "@/lib/app-api";
import { authErrors } from "@/lib/auth-errors";
import { announceSessionChange } from "@/lib/session-events";
import { validateAuthForm } from "@/lib/auth-validation";
import type { AuthMode, AuthErrors } from "@/lib/auth-validation";

export default function AuthForm({ mode }: { mode: AuthMode }) {
  const isSignUp = mode === "sign-up";
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pilotCode, setPilotCode] = useState("");
  const [errors, setErrors] = useState<AuthErrors>({});
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const request = useRef<AbortController | null>(null);

  useLayoutEffect(() => {
    function resetPending() {
      request.current?.abort();
      request.current = null;
      setPending(false);
      setPassword("");
      setConfirmPassword("");
      setPilotCode("");
    }

    window.addEventListener("pagehide", resetPending);
    return () => {
      window.removeEventListener("pagehide", resetPending);
      resetPending();
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current) return;
    const nextErrors = validateAuthForm(mode, {
      name,
      email,
      password,
      confirmPassword,
      pilotCode,
    });
    setErrors(nextErrors);
    setMessage("");
    if (Object.keys(nextErrors).length > 0) return;

    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    const credentials = { email: email.trim().toLowerCase(), password };
    try {
      await requestApp(isSignUp ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        body: isSignUp
          ? { ...credentials, name: name.trim(), pilot_code: pilotCode }
          : credentials,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setPassword("");
      setConfirmPassword("");
      setPilotCode("");
      announceSessionChange();
      window.location.replace("/");
    } catch (error) {
      if (controller.signal.aborted) return;
      const feedback = authErrors(error);
      setErrors(feedback.fields);
      setMessage(feedback.message);
      setPending(false);
      request.current = null;
    }
  }

  return (
    <div className="auth-layout">
      <aside className="auth-story">
        <Brand />
        <div className="auth-story-content">
          <span className="auth-story-kicker">Audio Intelligence Studio</span>
          <p className="auth-story-headline">
            Từ bản ghi cuộc họp đến biên bản truy ngược được nguồn.
          </p>
          <p>
            Phiên âm phân biệt người nói, chỉnh sửa theo phiên bản và trích xuất
            biên bản có cấu trúc gắn trực tiếp với từng mốc thời gian.
          </p>
          <div
            className="auth-preview"
            aria-label="Bốn phần biên bản có cấu trúc"
          >
            <div className="auth-preview-heading">
              <Icon name="waveform" size={17} /> Biên bản cuộc họp{" "}
              <span>04 phần</span>
            </div>
            <div className="auth-preview-row">
              <span>01</span> Tóm tắt cuộc họp <Icon name="check" size={16} />
            </div>
            <div className="auth-preview-row">
              <span>02</span> Công việc cần làm <Icon name="check" size={16} />
            </div>
            <div className="auth-preview-row">
              <span>03</span> Quyết định <Icon name="check" size={16} />
            </div>
            <div className="auth-preview-row">
              <span>04</span> Vấn đề còn mở <Icon name="check" size={16} />
            </div>
          </div>
        </div>
        <p className="auth-story-footer">
          Phiên âm chuẩn xác · Dẫn nguồn trực tiếp về đoạn ghi âm
        </p>
      </aside>

      <main className="auth-main">
        <div className="auth-topbar">
          <Brand />

          <ThemeToggle />
        </div>
        <div className="auth-panel">
          <h1>{isSignUp ? "Tạo tài khoản" : "Đăng nhập"}</h1>
          <p className="auth-intro">
            {isSignUp
              ? "Sử dụng mã pilot được cấp để tạo tài khoản."
              : "Đăng nhập để mở không gian làm việc của bạn."}
          </p>
          <form
            className="auth-form"
            onSubmit={submit}
            noValidate
            aria-busy={pending}
          >
            {isSignUp && (
              <TextField
                id="auth-name"
                label="Họ và tên"
                type="text"
                autoComplete="name"
                placeholder="Nguyễn Minh Anh"
                value={name}
                required
                disabled={pending}
                error={errors.name}
                onChange={(event) => {
                  setName(event.target.value);
                  setErrors((current) => ({ ...current, name: undefined }));
                }}
              />
            )}
            <TextField
              id="auth-email"
              label="Email"
              type="text"
              inputMode="email"
              autoComplete="email"
              placeholder="ban@congty.com"
              value={email}
              required
              disabled={pending}
              error={errors.email}
              onChange={(event) => {
                setEmail(event.target.value);
                setErrors((current) => ({ ...current, email: undefined }));
              }}
            />
            <TextField
              id="auth-password"
              label="Mật khẩu"
              type="password"
              autoComplete={isSignUp ? "new-password" : "current-password"}
              placeholder={isSignUp ? "Ít nhất 8 ký tự" : "Nhập mật khẩu"}
              value={password}
              required
              disabled={pending}
              error={errors.password}
              hint={isSignUp ? "Dùng ít nhất 8 ký tự." : undefined}
              onChange={(event) => {
                setPassword(event.target.value);
                setErrors((current) => ({
                  ...current,
                  password: undefined,
                }));
              }}
            />
            {isSignUp && (
              <TextField
                id="auth-confirm-password"
                label="Xác nhận mật khẩu"
                type="password"
                autoComplete="new-password"
                placeholder="Nhập lại mật khẩu"
                value={confirmPassword}
                required
                disabled={pending}
                error={errors.confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value);
                  setErrors((current) => ({
                    ...current,
                    confirmPassword: undefined,
                  }));
                }}
              />
            )}
            {isSignUp && (
              <TextField
                id="auth-pilot-code"
                label="Mã pilot"
                type="password"
                autoComplete="off"
                value={pilotCode}
                required
                disabled={pending}
                error={errors.pilotCode}
                onChange={(event) => {
                  setPilotCode(event.target.value);
                  setErrors((current) => ({
                    ...current,
                    pilotCode: undefined,
                  }));
                }}
              />
            )}
            {message && (
              <p className="field-error" role="alert">
                {message}
              </p>
            )}
            <Button className="auth-submit" type="submit" disabled={pending}>
              {pending
                ? "Đang xác thực…"
                : isSignUp
                  ? "Tạo tài khoản"
                  : "Đăng nhập"}
              <Icon name="chevron-right" size={16} />
            </Button>
          </form>
          <p className="auth-switch">
            {isSignUp ? "Đã có tài khoản?" : "Chưa có tài khoản?"}{" "}
            <Link href={isSignUp ? "/sign-in" : "/sign-up"}>
              {isSignUp ? "Đăng nhập" : "Tạo tài khoản"}
            </Link>
          </p>
          <Link href="/demo" className="auth-home-link">
            <Icon name="sparkle" size={15} /> Dùng thử không cần đăng nhập (Bản
            demo)
          </Link>
        </div>
        <p className="auth-footnote">Meeting Minutes Assistant</p>
      </main>
    </div>
  );
}
