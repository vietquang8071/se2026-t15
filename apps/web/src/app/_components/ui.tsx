"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes } from "react";
import Icon from "./icon";

const themeStorageKey = "meeting-minutes-theme";
const themeEventName = "meeting-minutes-theme-change";

function subscribeTheme(callback: () => void) {
  window.addEventListener(themeEventName, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(themeEventName, callback);
    window.removeEventListener("storage", callback);
  };
}

function getThemeSnapshot(): "light" | "dark" {
  if (typeof document === "undefined") return "light";
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function getServerThemeSnapshot(): "light" | "dark" {
  return "light";
}

export function Brand() {
  return (
    <Link className="brand" href="/">
      <span className="brand-mark">
        <Icon name="waveform" size={18} strokeWidth={2.2} />
      </span>
      <span className="brand-copy">
        <span className="brand-name">Meeting Minutes</span>
        <span className="brand-caption">STUDIO</span>
      </span>
    </Link>
  );
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(
    subscribeTheme,
    getThemeSnapshot,
    getServerThemeSnapshot,
  );
  const dark = theme === "dark";

  function toggleTheme() {
    const current = getThemeSnapshot();
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      window.localStorage.setItem(themeStorageKey, next);
    } catch {
      // Keep the selected theme for this page when storage is unavailable.
    }
    window.dispatchEvent(new Event(themeEventName));
  }

  return (
    <button
      className="theme-toggle"
      type="button"
      aria-pressed={dark}
      aria-label="Chuyển giao diện sáng hoặc tối"
      title={dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
      onClick={toggleTheme}
    >
      <span className="theme-icon-light">
        <Icon name="moon" size={17} />
      </span>
      <span className="theme-icon-dark">
        <Icon name="sun" size={17} />
      </span>
    </button>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
  size?: "sm" | "md";
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...props
}: ButtonProps) {
  const sizeClass = size === "sm" ? "button-sm" : "";
  return (
    <button
      className={`${variant}-button ${sizeClass} ${className}`.trim()}
      {...props}
    >
      {children}
    </button>
  );
}

type TextFieldProps = Omit<InputHTMLAttributes<HTMLInputElement>, "id"> & {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  required?: boolean;
  fullWidth?: boolean;
};

export function TextField({
  id,
  label,
  hint,
  error,
  required,
  fullWidth,
  className = "",
  ...props
}: TextFieldProps) {
  const describedBy =
    [hint ? `${id}-hint` : null, error ? `${id}-error` : null]
      .filter(Boolean)
      .join(" ") || undefined;
  return (
    <div className={`field${fullWidth ? " field-full" : ""}`}>
      <label className="field-label" htmlFor={id}>
        {label}
        {required && (
          <span className="field-required" aria-hidden="true">
            *
          </span>
        )}
      </label>
      <div className="field-control">
        <input
          id={id}
          className={`text-input ${className}`.trim()}
          required={required}
          aria-required={required || undefined}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          {...props}
        />
      </div>
      {hint && (
        <p id={`${id}-hint`} className="field-hint">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
