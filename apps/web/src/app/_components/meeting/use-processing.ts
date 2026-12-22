import { useEffect, useRef, useState } from "react";
import { AppApiError } from "@/lib/app-api";
import { meetingApi, type Processing } from "@/lib/meeting-api";
import {
  errorCode,
  readProcessing,
  terminal,
  workflowMessage,
} from "@/lib/meeting-workflow";
import { redirectIfSignedOut } from "../account-workspace";

export function useProcessing(
  api: ReturnType<typeof meetingApi>,
  unavailable: (error: unknown) => boolean,
  enabled = true,
  transcriptDirty = false,
) {
  const [job, setJob] = useState<Processing | null>(null);
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [paused, setPaused] = useState(false);
  const [until, setUntil] = useState(0);
  const cooldown = useRef(0);
  const read = useRef<AbortController | null>(null);
  const mutation = useRef<AbortController | null>(null);

  useEffect(() => () => mutation.current?.abort(), []);
  useEffect(() => {
    if (!until) return;
    const timer = setTimeout(
      () => setUntil(0),
      Math.min(Math.max(0, until - Date.now()), 2_147_483_647),
    );
    return () => clearTimeout(timer);
  }, [until]);

  useEffect(() => {
    if (!enabled || busy || paused) return;
    const request = new AbortController();
    read.current = request;
    let timer: ReturnType<typeof setTimeout>;
    let failures = 0;
    function schedule(ms: number) {
      timer = setTimeout(check, Math.min(ms, 2_147_483_647));
    }
    async function check() {
      if (request.signal.aborted) return;
      if (Date.now() < cooldown.current) {
        schedule(cooldown.current - Date.now());
        return;
      }
      try {
        const result = await readProcessing(api.processing, request.signal);
        if (request.signal.aborted) return;
        if (
          result.error?.code === "EXTRACTION_SOURCE_EXPIRED" &&
          unavailable(new AppApiError(410, result.error.code))
        )
          return;
        setJob(result);
        setReady(true);
        setMessage("");
        failures = 0;
        if (!terminal(result)) schedule(1500);
      } catch (error) {
        if (
          request.signal.aborted ||
          redirectIfSignedOut(error) ||
          unavailable(error)
        )
          return;
        if (errorCode(error) === "JOB_NOT_FOUND") {
          setReady(true);
          setJob(null);
          setMessage("");
          return;
        }
        setReady(false);
        const delay =
          error instanceof AppApiError ? error.retryAfterMs : undefined;
        if (delay !== undefined) {
          cooldown.current = Date.now() + delay;
          setUntil(cooldown.current);
        }
        setMessage(
          workflowMessage(
            errorCode(error),
            "Không thể kiểm tra tiến độ. Kiểm tra kết nối.",
          ),
        );
        if (errorCode(error) === "AUDIO_JOB_NOT_FOUND") return;
        if (++failures >= 5) setPaused(true);
        else
          schedule(
            Math.max(delay ?? 0, Math.min(1000 * 2 ** failures, 15_000)),
          );
      }
    }
    void check();
    return () => {
      request.abort();
      clearTimeout(timer);
    };
  }, [api, attempt, busy, enabled, paused, unavailable]);

  async function dispatch(
    retry: boolean,
    options?: { pauseBeforeExtraction?: boolean },
  ) {
    if (transcriptDirty || mutation.current || Date.now() < cooldown.current)
      return;
    const request = new AbortController();
    mutation.current = request;
    read.current?.abort();
    setBusy(true);
    setReady(false);
    setMessage("");
    try {
      const result = await api.dispatch(retry, request.signal, options);
      if (!request.signal.aborted) setJob(result);
    } catch (error) {
      if (
        request.signal.aborted ||
        redirectIfSignedOut(error) ||
        unavailable(error)
      )
        return;
      if (error instanceof AppApiError && error.retryAfterMs !== undefined) {
        cooldown.current = Date.now() + error.retryAfterMs;
        setUntil(cooldown.current);
      }
      setMessage(
        workflowMessage(
          errorCode(error),
          "Chưa xác nhận được yêu cầu xử lý. Đang kiểm tra trạng thái.",
        ),
      );
    } finally {
      mutation.current = null;
      if (!request.signal.aborted) {
        setPaused(false);
        setBusy(false);
      }
    }
  }

  async function reextract(revisionId?: string) {
    if (transcriptDirty || mutation.current || Date.now() < cooldown.current)
      return false;
    const request = new AbortController();
    mutation.current = request;
    read.current?.abort();
    setBusy(true);
    setReady(false);
    setMessage("");
    try {
      const result = await api.reextract(revisionId, request.signal);
      if (!request.signal.aborted) {
        setJob(result);
        setReady(true);
        return true;
      }
      return false;
    } catch (error) {
      if (
        request.signal.aborted ||
        redirectIfSignedOut(error) ||
        unavailable(error)
      )
        return false;
      if (error instanceof AppApiError && error.retryAfterMs !== undefined) {
        cooldown.current = Date.now() + error.retryAfterMs;
        setUntil(cooldown.current);
      }
      setMessage(
        workflowMessage(
          errorCode(error),
          "Không thể tạo lại biên bản. Vui lòng thử lại.",
        ),
      );
      return false;
    } finally {
      mutation.current = null;
      if (!request.signal.aborted) {
        setPaused(false);
        setBusy(false);
      }
    }
  }

  return {
    job,
    ready,
    message,
    busy,
    paused,
    cooling: until > 0,
    dispatch,
    reextract,
    refresh: () => {
      setPaused(false);
      setAttempt((value) => value + 1);
    },
  };
}
