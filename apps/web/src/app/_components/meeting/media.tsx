import { useCallback, useEffect, useRef, useState } from "react";
import { AppApiError } from "@/lib/app-api";
import type { Attachment, meetingApi } from "@/lib/meeting-api";
import {
  confirmedUploadRejection,
  errorCode,
  formatTimestamp,
  seekSource,
  workflowMessage,
} from "@/lib/meeting-workflow";
import { redirectIfSignedOut } from "../account-workspace";

type Api = ReturnType<typeof meetingApi>;

export function MediaUpload({
  api,
  refresh,
  attached,
}: {
  api: Api;
  refresh: () => Promise<Attachment | undefined>;
  attached: (value: Attachment) => void;
}) {
  const [file, setFile] = useState<File>();
  const [uploadBlocked, setUploadBlocked] = useState(false);
  const [days, setDays] = useState<30 | 60>(30);
  const [busy, setBusy] = useState(false);
  const [recovery, setRecovery] = useState<"rejected" | "unknown">();
  const [retryAt, setRetryAt] = useState(0);
  const [message, setMessage] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  useEffect(() => {
    if (!retryAt) return;
    let timer: ReturnType<typeof setTimeout>;
    function wait() {
      const remaining = retryAt - performance.now();
      if (remaining <= 0) setRetryAt(0);
      else timer = setTimeout(wait, Math.min(remaining, 2_147_483_647));
    }
    timer = setTimeout(wait, 0);
    return () => clearTimeout(timer);
  }, [retryAt]);

  async function reconcile(outcome: "rejected" | "unknown") {
    const attachment = await refresh();
    if (attachment?.status !== "absent") return;
    if (outcome === "rejected") setRecovery(undefined);
    else
      setMessage(
        "Chưa xác nhận được kết quả tải lên. Kiểm tra lại trạng thái tệp đính kèm.",
      );
  }

  async function upload() {
    if (!file || active.current || recovery || retryAt || uploadBlocked) return;
    if (
      !/\.(wav|mp3|m4a|webm|mp4)$/i.test(file.name) ||
      file.size > 100_000_000 ||
      !file.size
    ) {
      setMessage(
        "Chọn tệp WAV, MP3, M4A, WebM hoặc MP4 có dung lượng từ 1 byte đến 100 MB.",
      );
      return;
    }
    const request = new AbortController();
    active.current = request;
    setBusy(true);
    setMessage("");
    try {
      const result = await api.upload(file, days, request.signal);
      if (!request.signal.aborted) attached({ ...result, status: "attached" });
    } catch (error) {
      if (request.signal.aborted || redirectIfSignedOut(error)) return;
      if (errorCode(error) === "AUDIO_UPLOAD_REQUEST_INVALID") {
        setUploadBlocked(true);
        setMessage(workflowMessage(errorCode(error), ""));
        return;
      }
      const rejected = confirmedUploadRejection(error);
      const outcome = rejected ? "rejected" : "unknown";
      setRecovery(outcome);
      if (error instanceof AppApiError && error.retryAfterMs)
        setRetryAt(performance.now() + error.retryAfterMs);
      setMessage(
        rejected
          ? workflowMessage(
              errorCode(error),
              "Máy chủ đã từ chối tệp. Kiểm tra tệp và thử lại.",
            )
          : errorCode(error) === "AUDIO_ALREADY_ATTACHED"
            ? "Cuộc họp đã có tệp đính kèm hoặc đang chờ xác nhận lần tải trước."
            : "Chưa xác nhận được kết quả tải lên. Kiểm tra lại trạng thái tệp đính kèm.",
      );
      await reconcile(outcome);
    } finally {
      active.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }

  return (
    <section>
      <h2>Tải bản ghi</h2>
      <p>WAV, MP3, M4A, WebM hoặc MP4. Tối đa 100 MB và 60 phút.</p>
      <label>
        Bản ghi{" "}
        <input
          type="file"
          accept=".wav,.mp3,.m4a,.webm,.mp4"
          disabled={busy || !!recovery || uploadBlocked}
          onChange={(event) => {
            setFile(event.target.files?.[0]);
            setMessage("");
          }}
        />
      </label>
      {file && (
        <p>
          {file.name} · {(file.size / 1_000_000).toFixed(2)} MB
        </p>
      )}
      <label>
        Thời gian lưu{" "}
        <select
          value={days}
          disabled={busy || !!recovery || uploadBlocked}
          onChange={(event) => setDays(event.target.value === "60" ? 60 : 30)}
        >
          <option value={30}>30 ngày</option>
          <option value={60}>60 ngày</option>
        </select>
      </label>
      <button
        type="button"
        onClick={upload}
        disabled={!file || busy || !!recovery || !!retryAt || uploadBlocked}
      >
        Tải lên
      </button>
      {busy && <p role="status">Đang tải bản ghi…</p>}
      {message && <p role="alert">{message}</p>}
      {!!retryAt && (
        <p role="status">Đang chờ hết thời gian tạm nghỉ của dịch vụ.</p>
      )}
      {recovery && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void reconcile(recovery)}
        >
          Kiểm tra tệp đính kèm
        </button>
      )}
    </section>
  );
}

export type Seek = { seconds: number };

export function SourceMediaPlayer({
  api,
  target,
  onTime,
  onError,
}: {
  api: Api;
  target: Seek | null;
  onTime: (time: number) => void;
  onError: (error: unknown) => boolean;
}) {
  const [kind, setKind] = useState<"video" | "audio">();
  const [message, setMessage] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const player = useRef<HTMLMediaElement | null>(null);
  const probe = useRef<AbortController | null>(null);
  const applied = useRef<Seek | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    probe.current = controller;
    api
      .mediaKind(controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) setKind(value);
      })
      .catch((error) => {
        if (
          !controller.signal.aborted &&
          !redirectIfSignedOut(error) &&
          !onError(error)
        )
          setMessage("Không thể tải bản ghi nguồn.");
      });
    return () => controller.abort();
  }, [api, attempt, onError]);

  const bindPlayer = useCallback(
    (node: HTMLMediaElement | null) => {
      player.current = node;
      if (node) node.setAttribute("src", api.media);
      return () => {
        node?.pause();
        node?.removeAttribute("src");
        node?.load();
        player.current = null;
      };
    },
    [api.media],
  );

  const seek = useCallback(() => {
    if (!player.current || !target || applied.current === target) return;
    try {
      if (seekSource(player.current, target.seconds)) applied.current = target;
    } catch {
      setMessage("Không thể tua đến vị trí nguồn.");
    }
  }, [target]);
  useEffect(() => {
    const timer = setTimeout(seek, 0);
    return () => clearTimeout(timer);
  }, [seek]);

  const props = {
    controls: true,
    preload: "metadata",
    "aria-label": "Bản ghi nguồn",
    onLoadedMetadata: () => {
      setLoaded(true);
      setDuration(player.current?.duration ?? 0);
      seek();
    },
    onCanPlay: seek,
    onTimeUpdate: () => {
      if (!player.current) return;
      setPosition(player.current.currentTime);
      onTime(player.current.currentTime);
    },
    onError: () => {
      setMessage("Không thể phát bản ghi nguồn.");
      const signal = probe.current?.signal;
      if (signal && !signal.aborted)
        void api.mediaKind(signal).catch((error) => {
          if (!signal.aborted && !redirectIfSignedOut(error)) onError(error);
        });
    },
  };

  return (
    <section>
      <h2>Bản ghi nguồn</h2>
      {kind === "video" && <video {...props} ref={bindPlayer} />}
      {kind === "audio" && <audio {...props} ref={bindPlayer} />}
      {!loaded && !message && <p role="status">Đang tải bản ghi…</p>}
      {loaded && (
        <p>
          {formatTimestamp(position)} / {formatTimestamp(duration)}
        </p>
      )}
      {message && (
        <>
          <p role="alert">{message}</p>
          <button
            type="button"
            onClick={() => {
              setKind(undefined);
              setLoaded(false);
              setMessage("");
              applied.current = null;
              setAttempt((value) => value + 1);
            }}
          >
            Tải lại bản ghi
          </button>
        </>
      )}
    </section>
  );
}
