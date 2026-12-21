import Link from "next/link";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  meetingApi,
  type Attachment,
  type Minutes,
  type RevisionInfo,
  type Segment,
  type Transcript,
} from "@/lib/meeting-api";
import type { MatchTarget } from "@/lib/meeting-search";
import {
  errorCode,
  resolveSegment,
  retryAllowed,
  sourceGone,
  workflowMessage,
  type SourceTarget,
} from "@/lib/meeting-workflow";
import { redirectIfSignedOut } from "../account-workspace";
import { MediaUpload, SourceMediaPlayer, type Seek } from "./media";
import { MinutesActions } from "./minutes-actions";
import { MinutesViewer } from "./minutes";
import { TranscriptEditor, TranscriptViewer } from "./transcript";
import { useProcessing } from "./use-processing";

type Api = ReturnType<typeof meetingApi>;

function ProcessingPanel({
  state,
}: {
  state: ReturnType<typeof useProcessing>;
}) {
  const { job, ready, message, busy, paused, cooling } = state;
  return (
    <section>
      <h2>Tiến độ xử lý</h2>
      {job && (
        <div role="status">
          <p>
            {job.stage === "transcription" ? "Phiên âm" : "Tạo biên bản"} ·{" "}
            {
              {
                queued: "Đang chờ",
                running: "Đang xử lý",
                completed: "Hoàn tất",
                failed: "Thất bại",
              }[job.status]
            }{" "}
            · {job.progress}%
          </p>
          <progress aria-label="Tiến độ xử lý" max={100} value={job.progress} />
          {job.error && (
            <p>
              {workflowMessage(
                job.error.code,
                job.stage === "extraction"
                  ? "Không thể tạo biên bản."
                  : "Không thể phiên âm bản ghi.",
              )}
            </p>
          )}
        </div>
      )}
      {message && <p role="alert">{message}</p>}
      {cooling && (
        <p role="status">Đang chờ hết thời gian tạm nghỉ của dịch vụ.</p>
      )}
      {busy && <p role="status">Đang gửi yêu cầu xử lý…</p>}
      {!ready && !message && !busy && (
        <p role="status">Đang kiểm tra tiến độ…</p>
      )}
      {ready && (!job || job.recovery_available || retryAllowed(job)) && (
        <button
          type="button"
          disabled={busy || cooling}
          onClick={() => state.dispatch(retryAllowed(job))}
        >
          {job?.recovery_available
            ? "Khôi phục yêu cầu xử lý"
            : job
              ? "Thử phiên âm lại"
              : "Bắt đầu xử lý"}
        </button>
      )}
      {paused && (
        <button type="button" disabled={cooling} onClick={state.refresh}>
          Kiểm tra lại tiến độ
        </button>
      )}
    </section>
  );
}

function MinutesPanel({
  api,
  completed,
  sourceUnavailable,
  latest,
  available,
  navigate,
  match,
}: {
  api: Api;
  completed: boolean;
  match?: Exclude<MatchTarget, { source: "transcript" }>;
  sourceUnavailable: boolean;
  latest?: string;
  available: boolean;
  navigate: (target: SourceTarget) => void;
}) {
  const [minutes, setMinutes] = useState<Minutes>();
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const trigger = `${attempt}:${completed}:${sourceUnavailable}`;
  const [settled, setSettled] = useState<string>();
  const loading = settled !== trigger;
  useEffect(() => {
    const request = new AbortController();
    api
      .minutes(request.signal)
      .then((data) => {
        if (!request.signal.aborted) {
          setMinutes(data);
          setError("");
          setSettled(trigger);
        }
      })
      .catch((failure) => {
        if (request.signal.aborted || redirectIfSignedOut(failure)) return;
        const code = errorCode(failure);
        if (code === "MINUTES_NOT_READY") setMinutes(undefined);
        setError(
          match && code === "MINUTES_NOT_READY"
            ? "Biên bản khớp không còn khả dụng."
            : workflowMessage(code, "Không thể tải biên bản."),
        );
        setSettled(trigger);
      });
    return () => request.abort();
  }, [api, match, trigger]);
  return (
    <section className="pilot-card">
      <h2>Biên bản</h2>
      {minutes ? (
        <>
          <MinutesActions
            key={minutes.minutes_id}
            api={api}
            minutes={minutes}
          />
          <MinutesViewer
            minutes={minutes}
            latest={latest}
            available={available}
            navigate={navigate}
            match={match}
          />
        </>
      ) : (
        <p role="status">{error || "Đang tải biên bản…"}</p>
      )}
      {!minutes && error && (
        <button
          type="button"
          disabled={loading}
          onClick={() => setAttempt((value) => value + 1)}
        >
          Tải lại biên bản
        </button>
      )}
    </section>
  );
}

function SourceWorkspace({
  api,
  meetingId,
  onError,
  onLatest,
  onCompleted,
  verifyingSource,
  target,
  waitForTarget,
}: {
  api: Api;
  meetingId: string;
  onError: (error: unknown) => boolean;
  onLatest: (id: string) => void;
  onCompleted: (completed: boolean) => void;
  verifyingSource: boolean;
  target: SourceTarget | null;
  waitForTarget: boolean;
}) {
  const [verifiedTarget, setVerifiedTarget] = useState<SourceTarget>();
  const processing = useProcessing(
    api,
    onError,
    !waitForTarget || !!verifiedTarget,
  );
  const job = processing.job;
  const [latest, setLatest] = useState<Transcript>();
  const [historical, setHistorical] = useState<Transcript>();
  const [revisions, setRevisions] = useState<RevisionInfo[]>([]);
  const [selection, setSelection] = useState("");
  const [segmentId, setSegmentId] = useState<string>();
  const [active, setActive] = useState<string>();
  const [seek, setSeek] = useState<Seek | null>(null);
  const [editing, setEditing] = useState<Transcript>();
  const [message, setMessage] = useState("");
  const [sourceMessage, setSourceMessage] = useState("");
  const [reload, setReload] = useState(0);
  const [loading, setLoading] = useState(false);
  const [historyRefresh, setHistoryRefresh] = useState(0);
  const [latestUnconfirmed, setLatestUnconfirmed] = useState(false);
  const [navigation, setNavigation] = useState<{
    revision: string;
    target?: SourceTarget;
  }>();
  const handled = useRef<SourceTarget | null>(null);
  const transcript = historical ?? latest;
  const stage = job?.stage;
  const status = job?.status;
  const noSpeech = job?.error?.code === "NO_SPEECH";

  const observeLatest = useCallback((revision: Transcript) => {
    setLatest((previous) =>
      !previous || revision.revision_number > previous.revision_number
        ? revision
        : previous,
    );
  }, []);

  useEffect(() => {
    onCompleted(status === "completed");
  }, [status, onCompleted]);

  useEffect(() => {
    if (
      verifyingSource ||
      (waitForTarget && !verifiedTarget) ||
      !processing.ready ||
      !status ||
      (stage !== "extraction" && !noSpeech)
    )
      return;
    const request = new AbortController();
    api
      .transcript(request.signal)
      .then((revision) => {
        if (request.signal.aborted) return;
        observeLatest(revision);
        setMessage("");
      })
      .catch((error) => {
        if (
          !request.signal.aborted &&
          !redirectIfSignedOut(error) &&
          !onError(error)
        )
          setMessage(
            workflowMessage(errorCode(error), "Không thể tải bản chép lời."),
          );
      });
    return () => request.abort();
  }, [
    api,
    noSpeech,
    observeLatest,
    onError,
    processing.ready,
    reload,
    stage,
    status,
    verifiedTarget,
    verifyingSource,
    waitForTarget,
  ]);

  useEffect(() => {
    if (!latest || verifyingSource) return;
    onLatest(latest.revision_id);
    const request = new AbortController();
    api
      .revisions(request.signal)
      .then(({ items }) => {
        if (!request.signal.aborted) setRevisions(items);
      })
      .catch((error) => {
        if (
          !request.signal.aborted &&
          !redirectIfSignedOut(error) &&
          !onError(error)
        )
          setSourceMessage("Không thể tải danh sách phiên bản.");
      });
    return () => request.abort();
  }, [api, historyRefresh, latest, onError, onLatest, verifyingSource]);

  const jump = useCallback((segment: Segment) => {
    setSegmentId(segment.id);
    setSeek({ seconds: segment.start });
  }, []);

  useEffect(() => {
    if (!target || target.meetingId !== meetingId || handled.current === target)
      return;
    handled.current = target;
    setNavigation({ revision: target.revisionId, target });
  }, [meetingId, target]);

  useLayoutEffect(() => {
    if (!navigation || verifyingSource) return;
    const request = new AbortController();
    async function open() {
      if (!navigation) return;
      setSourceMessage("");
      setLoading(true);
      try {
        const revision = await api.transcript(
          request.signal,
          navigation.revision || undefined,
        );
        if (request.signal.aborted) return;
        const segment =
          navigation.target && resolveSegment(revision, navigation.target);
        if (navigation.target && !segment) {
          setSourceMessage(
            "Không tìm thấy đoạn dẫn nguồn trong phiên bản này.",
          );
          if (waitForTarget) return;
        }
        // An explicit revision remains read-only even if it also happens to be latest.
        setSelection(navigation.revision);
        setHistorical(navigation.revision ? revision : undefined);
        if (!navigation.revision) {
          observeLatest(revision);
          setLatestUnconfirmed(false);
          setHistoryRefresh((value) => value + 1);
        }
        setSegmentId(undefined);
        setActive(undefined);
        if (navigation.target && segment) {
          setVerifiedTarget(navigation.target);
          jump(segment);
        }
      } catch (error) {
        if (!request.signal.aborted && !navigation.revision)
          setLatestUnconfirmed(true);
        if (
          !request.signal.aborted &&
          !redirectIfSignedOut(error) &&
          !onError(error)
        )
          setSourceMessage(
            workflowMessage(
              errorCode(error),
              navigation.revision
                ? "Không thể mở phiên bản nguồn."
                : "Không thể xác nhận phiên bản mới nhất.",
            ),
          );
      } finally {
        if (!request.signal.aborted) setLoading(false);
      }
    }
    const timer = setTimeout(open, 0);
    return () => {
      clearTimeout(timer);
      request.abort();
    };
  }, [
    api,
    jump,
    navigation,
    observeLatest,
    onError,
    verifyingSource,
    waitForTarget,
  ]);

  const onTime = useCallback(
    (time: number) => {
      const segment = transcript?.segments.find(
        ({ start, end }) => start <= time && time < end,
      );
      setActive(segment?.id);
    },
    [transcript],
  );

  return (
    <div
      hidden={verifyingSource}
      style={verifyingSource ? undefined : { display: "contents" }}
    >
      {!verifyingSource && (!waitForTarget || verifiedTarget) && (
        <section className="pilot-card">
          {(!waitForTarget || target === verifiedTarget) && (
            <SourceMediaPlayer
              api={api}
              target={seek}
              onTime={onTime}
              onError={onError}
            />
          )}
          <ProcessingPanel state={processing} />
        </section>
      )}
      <section className="pilot-card">
        <h2>Bản chép lời</h2>
        {sourceMessage && <p role="alert">{sourceMessage}</p>}
        {loading && <p role="status">Đang mở phiên bản nguồn…</p>}
        {message && (
          <>
            <p role="alert">{message}</p>
            <button
              type="button"
              onClick={() => setReload((value) => value + 1)}
            >
              Tải lại bản chép lời
            </button>
          </>
        )}
        {!transcript && !message && (
          <p role="status">
            {noSpeech
              ? "Không phát hiện lời nói trong bản ghi."
              : "Bản chép lời chưa sẵn sàng."}
          </p>
        )}
        {(revisions.length > 0 || selection) && (
          <label>
            Phiên bản{" "}
            <select
              value={selection}
              onChange={(event) =>
                setNavigation({ revision: event.target.value })
              }
            >
              <option value="">Mới nhất</option>
              {revisions.map((revision) => (
                <option key={revision.revision_id} value={revision.revision_id}>
                  Phiên bản {revision.revision_number}
                </option>
              ))}
              {historical &&
                !revisions.some(
                  ({ revision_id }) => revision_id === historical.revision_id,
                ) && (
                  <option value={historical.revision_id}>
                    Phiên bản {historical.revision_number}
                  </option>
                )}
            </select>
          </label>
        )}
        {transcript && (
          <>
            <p>
              Phiên bản {transcript.revision_number}{" "}
              {historical
                ? "· Chỉ đọc"
                : loading || latestUnconfirmed
                  ? "· Chưa xác nhận mới nhất"
                  : "· Mới nhất"}{" "}
              <code>{transcript.revision_id}</code>
            </p>
            <TranscriptViewer
              key={transcript.revision_id}
              transcript={transcript}
              active={active}
              selected={segmentId}
              seek={jump}
              clearSelection={() => setSegmentId(undefined)}
            />
            {!historical &&
              !editing &&
              !loading &&
              !latestUnconfirmed &&
              transcript.segments.length > 0 && (
                <button type="button" onClick={() => setEditing(transcript)}>
                  Chỉnh sửa bản chép lời
                </button>
              )}
          </>
        )}
        {latestUnconfirmed && !historical && (
          <button type="button" onClick={() => setNavigation({ revision: "" })}>
            Kiểm tra phiên bản mới nhất
          </button>
        )}
        {editing && (
          <div hidden={!!historical}>
            <TranscriptEditor
              api={api}
              initial={editing}
              onClose={() => setEditing(undefined)}
              onLatest={observeLatest}
              onError={onError}
              onSaved={(next) => {
                observeLatest(next);
                setEditing(undefined);
                setNavigation({ revision: "" });
              }}
            />
          </div>
        )}
      </section>
    </div>
  );
}

export default function MeetingWorkspace({
  id,
  match,
  detailHref,
}: {
  id: string;
  match?: MatchTarget;
  detailHref: string;
}) {
  const api = useMemo(() => meetingApi(id), [id]);
  const [attachment, setAttachment] = useState<Attachment>();
  const [message, setMessage] = useState("");
  const [lost, setLost] = useState("");
  const [latest, setLatest] = useState<string>();
  const [completed, setCompleted] = useState(false);
  const [target, setTarget] = useState<SourceTarget | null>(
    match?.source === "transcript" ? match.target : null,
  );
  const transcriptMatch = match?.source === "transcript";
  const minutesMatch = transcriptMatch ? undefined : match;
  const showSource = !match || !!target;
  const [verifyingSource, setVerifyingSource] = useState(false);
  const knownAttachment = useRef<Attachment>(undefined);
  const sourceUnavailable = useRef(false);
  const pending = useRef<{
    controller: AbortController;
    read: Promise<Attachment | undefined>;
  }>(null);

  const loseSource = useCallback((reason: string) => {
    sourceUnavailable.current = true;
    pending.current?.controller.abort();
    pending.current = null;
    setVerifyingSource(false);
    setLost(reason);
    setTarget(null);
  }, []);

  const refresh = useCallback(() => {
    if (sourceUnavailable.current) return Promise.resolve(undefined);
    if (pending.current) return pending.current.read;

    const controller = new AbortController();
    const started = performance.now();
    const read = api
      .attachment(controller.signal)
      .then((data) => {
        if (controller.signal.aborted || sourceUnavailable.current) return;
        const wasAttached = knownAttachment.current?.status === "attached";
        const lifetime =
          data.status === "attached" ? data.expires_in_ms : undefined;
        const remaining =
          typeof lifetime === "number" && Number.isFinite(lifetime)
            ? Math.max(0, lifetime - (performance.now() - started))
            : 0;
        const snapshot =
          data.status === "attached"
            ? { ...data, expires_in_ms: remaining }
            : data;
        knownAttachment.current = snapshot;
        setAttachment(snapshot);
        setMessage("");
        setVerifyingSource(data.status === "attached" && remaining === 0);
        if (data.status === "expired")
          loseSource(workflowMessage("AUDIO_EXPIRED", ""));
        else if (wasAttached && data.status !== "attached")
          loseSource(workflowMessage("AUDIO_NOT_FOUND", ""));
        return data;
      })
      .catch((error) => {
        if (!controller.signal.aborted && !redirectIfSignedOut(error))
          setMessage("Không thể kiểm tra tệp đính kèm.");
        return undefined;
      })
      .finally(() => {
        if (pending.current?.controller === controller) pending.current = null;
      });
    pending.current = { controller, read };
    return read;
  }, [api, loseSource]);

  const attach = useCallback(
    (data: Attachment) => {
      if (sourceUnavailable.current) return;
      pending.current?.controller.abort();
      pending.current = null;
      knownAttachment.current = data;
      setVerifyingSource(true);
      setAttachment(data);
      setMessage("");
      void refresh();
    },
    [refresh],
  );

  useEffect(() => {
    void refresh();
    return () => {
      pending.current?.controller.abort();
      pending.current = null;
    };
  }, [refresh]);

  const onError = useCallback(
    (error: unknown) => {
      if (!sourceGone(error)) return false;
      loseSource(workflowMessage(errorCode(error), ""));
      return true;
    },
    [loseSource],
  );

  useEffect(() => {
    if (attachment?.status !== "attached" || lost) return;
    const remaining = attachment.expires_in_ms;
    let timer: ReturnType<typeof setTimeout>;
    if (remaining !== undefined && remaining > 0) {
      const deadline = performance.now() + remaining;
      function revalidateAtDeadline() {
        const delay = deadline - performance.now();
        if (delay > 0) {
          timer = setTimeout(
            revalidateAtDeadline,
            Math.min(delay, 2_147_483_647),
          );
          return;
        }
        setVerifyingSource(true);
        void refresh();
      }
      timer = setTimeout(
        revalidateAtDeadline,
        Math.min(remaining, 2_147_483_647),
      );
    }
    function resume() {
      if (document.visibilityState === "visible") void refresh();
    }
    window.addEventListener("focus", resume);
    window.addEventListener("pageshow", resume);
    document.addEventListener("visibilitychange", resume);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", resume);
      window.removeEventListener("pageshow", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [attachment, lost, refresh]);

  const attached = attachment?.status === "attached" && !lost;
  const available =
    attached && !verifyingSource && (attachment.expires_in_ms ?? 0) > 0;
  return (
    <div className="meeting-workspace">
      {!attachment && !message && <p role="status">Đang kiểm tra bản ghi…</p>}
      {message && (
        <div className="pilot-card">
          <p role="alert">{message}</p>
          <button type="button" onClick={refresh}>
            Kiểm tra lại
          </button>
        </div>
      )}
      {attachment?.status === "absent" && (
        <div className="pilot-card">
          <MediaUpload api={api} refresh={refresh} attached={attach} />
        </div>
      )}
      {attachment?.status === "reserved" && (
        <section className="pilot-card">
          <p role="status">Đang chờ xác nhận tệp tải lên.</p>
          <button type="button" onClick={refresh}>
            Kiểm tra tệp đính kèm
          </button>
        </section>
      )}
      {(lost || attachment?.status === "expired") && (
        <p role="status">{lost || "Bản ghi và bản chép lời đã hết hạn."}</p>
      )}
      {verifyingSource && (
        <div>
          <p role="status">Đang xác minh bản ghi còn khả dụng.</p>
          {!message && (
            <button type="button" onClick={refresh}>
              Kiểm tra tệp đính kèm
            </button>
          )}
        </div>
      )}
      {transcriptMatch && attachment && (!attached || !match.target) && (
        <p role="status">Nguồn của kết quả tìm kiếm không còn khả dụng.</p>
      )}
      {match && (
        <Link className="pilot-back" href={detailHref}>
          Mở chi tiết cuộc họp
        </Link>
      )}
      {attached && showSource && (
        <SourceWorkspace
          api={api}
          meetingId={id}
          target={target}
          waitForTarget={!!match}
          onError={onError}
          onLatest={setLatest}
          onCompleted={setCompleted}
          verifyingSource={!available}
        />
      )}
      <MinutesPanel
        api={api}
        completed={completed}
        sourceUnavailable={!!lost || attachment?.status === "expired"}
        latest={latest}
        available={!!available}
        navigate={setTarget}
        match={minutesMatch}
      />
    </div>
  );
}
