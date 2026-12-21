import { useEffect, useId, useRef, useState } from "react";
import { connectionMessage } from "@/lib/app-api";
import type { meetingApi, Minutes } from "@/lib/meeting-api";
import { markdownFilename, summaryText } from "@/lib/minutes-output";
import { redirectIfSignedOut } from "../account-workspace";

type Feedback =
  { kind: "idle" | "pending" } | { kind: "success" | "error"; message: string };

export function MinutesActions({
  api,
  minutes,
}: {
  api: ReturnType<typeof meetingApi>;
  minutes: Minutes;
}) {
  const summary = summaryText(minutes);
  const fallbackId = useId();
  const [download, setDownload] = useState<Feedback>({ kind: "idle" });
  const [copy, setCopy] = useState<Feedback>({ kind: "idle" });
  const request = useRef<AbortController | null>(null);
  const copying = useRef(false);

  useEffect(() => () => request.current?.abort(), []);

  async function downloadMarkdown() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setDownload({ kind: "pending" });
    try {
      const response = await api.exportMinutes(controller.signal);
      if (
        response.headers.get("Content-Type")?.split(";")[0] !== "text/markdown"
      ) {
        throw new Error("Unexpected export content type");
      }
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      try {
        link.href = url;
        link.download = markdownFilename(
          response.headers.get("Content-Disposition"),
        );
        document.body.append(link);
        link.click();
        setDownload({ kind: "success", message: "Đã bắt đầu tải Markdown." });
      } finally {
        link.remove();
        // Let the browser consume the URL even if the workspace closes.
        window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
      }
    } catch (error) {
      if (!controller.signal.aborted && !redirectIfSignedOut(error)) {
        setDownload({
          kind: "error",
          message: connectionMessage(
            error,
            "Không thể tải Markdown. Vui lòng thử lại.",
          ),
        });
      }
    } finally {
      request.current = null;
    }
  }

  async function copySummary() {
    if (copying.current || !summary) return;
    copying.current = true;
    setCopy({ kind: "pending" });
    try {
      await navigator.clipboard.writeText(summary);
      setCopy({ kind: "success", message: "Đã sao chép tóm tắt." });
    } catch {
      setCopy({
        kind: "error",
        message:
          "Không thể sao chép tự động. Hãy chọn văn bản bên dưới để sao chép.",
      });
    } finally {
      copying.current = false;
    }
  }

  return (
    <div>
      <div className="workspace-references">
        <button
          type="button"
          disabled={download.kind === "pending"}
          onClick={downloadMarkdown}
        >
          Tải Markdown
        </button>
        {summary && (
          <button
            type="button"
            disabled={copy.kind === "pending"}
            onClick={copySummary}
          >
            Sao chép tóm tắt
          </button>
        )}
      </div>
      <p role="status">
        {download.kind === "pending"
          ? "Đang chuẩn bị Markdown…"
          : download.kind === "success"
            ? download.message
            : ""}
      </p>
      {download.kind === "error" && <p role="alert">{download.message}</p>}
      {summary && (
        <>
          <p role="status">
            {copy.kind === "pending"
              ? "Đang sao chép tóm tắt…"
              : copy.kind === "success"
                ? copy.message
                : ""}
          </p>
          {copy.kind === "error" && (
            <>
              <p role="alert">{copy.message}</p>
              <label htmlFor={fallbackId}>Tóm tắt để sao chép</label>
              <textarea
                className="workspace-copy-summary"
                id={fallbackId}
                readOnly
                rows={6}
                value={summary}
                onFocus={(event) => event.currentTarget.select()}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
