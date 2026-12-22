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
import Icon from "../icon";
import { Button } from "../ui";
import { MediaUpload, SourceMediaPlayer, type Seek } from "./media";
import { MinutesActions } from "./minutes-actions";
import { MinutesViewer } from "./minutes";
import { TranscriptEditor, TranscriptViewer } from "./transcript";
import { useProcessing } from "./use-processing";

type Api = ReturnType<typeof meetingApi>;

function ProcessingPanel({
  state,
  onReextract,
}: {
  state: ReturnType<typeof useProcessing>;
  onReextract?: () => void;
}) {
  const { job, ready, message, busy, paused, cooling } = state;
  const sttStep = !job
    ? ""
    : job.stage === "extraction"
      ? " is-done"
      : job.status === "failed"
        ? " is-failed"
        : " is-active";
  const llmStep = !job
    ? ""
    : job.stage === "extraction" && job.status === "completed"
      ? " is-done"
      : job.stage === "extraction" && job.status === "failed"
        ? " is-failed"
        : job.stage === "extraction"
          ? " is-active"
          : "";

  return (
    <section className="studio-processing">
      <div className="studio-processing-header">
        <h2>Tiến độ xử lý</h2>
      </div>
      <div className="studio-pipeline-steps" aria-hidden="true">
        <span className="studio-step-pill is-done">1. Bản ghi</span>
        <span className={`studio-step-pill${sttStep}`}>2. Phiên âm</span>
        <span className={`studio-step-pill${llmStep}`}>3. Biên bản AI</span>
      </div>
      {job && (
        <div className="studio-progress-row" role="status">
          <p className="studio-progress-label">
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
          <progress
            className="studio-progress-bar"
            aria-label="Tiến độ xử lý"
            max={100}
            value={job.progress}
          />
          {job.error && (
            <p className="studio-status-banner is-alert">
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
      {message && (
        <p className="studio-status-banner is-alert" role="alert">
          {message}
        </p>
      )}
      {cooling && (
        <p className="studio-status-banner is-warning" role="status">
          Đang chờ hết thời gian tạm nghỉ của dịch vụ.
        </p>
      )}
      {busy && (
        <p className="studio-status-banner" role="status">
          Đang gửi yêu cầu xử lý…
        </p>
      )}
      {!ready && !message && !busy && (
        <p className="studio-status-banner" role="status">
          Đang kiểm tra tiến độ…
        </p>
      )}
      <div className="meeting-search-actions">
        {ready && (!job || job.recovery_available || retryAllowed(job)) && (
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={busy || cooling}
            onClick={() => state.dispatch(retryAllowed(job))}
          >
            <Icon name="sparkle" size={14} />
            {job?.recovery_available
              ? "Khôi phục yêu cầu xử lý"
              : job
                ? "Thử phiên âm lại"
                : "Bắt đầu xử lý"}
          </Button>
        )}
        {ready &&
          job?.stage === "extraction" &&
          job.status === "failed" &&
          onReextract && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || cooling}
              onClick={onReextract}
            >
              <Icon name="refresh" size={14} /> Thử tạo biên bản lại
            </Button>
          )}
        {paused && (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={cooling}
            onClick={state.refresh}
          >
            <Icon name="refresh" size={14} /> Kiểm tra lại tiến độ
          </Button>
        )}
      </div>
    </section>
  );
}

function MinutesPanel({
  api,
  completedVersion,
  sourceUnavailable,
  latest,
  available,
  navigate,
  match,
  onReextract,
  reextracting,
}: {
  api: Api;
  completedVersion: number;
  match?: Exclude<MatchTarget, { source: "transcript" }>;
  sourceUnavailable: boolean;
  latest?: string;
  available: boolean;
  navigate: (target: SourceTarget) => void;
  onReextract?: (revisionId: string) => void;
  reextracting?: boolean;
}) {
  const [minutes, setMinutes] = useState<Minutes>();
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const trigger = `${attempt}:${completedVersion}:${sourceUnavailable}`;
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
    <section className="pilot-card studio-minutes-panel">
      <div className="studio-minutes-panel-header">
        <h2>
          <Icon name="document" size={16} /> Biên bản
        </h2>
        {minutes && (
          <MinutesActions
            key={minutes.minutes_id}
            api={api}
            minutes={minutes}
          />
        )}
      </div>
      {minutes ? (
        <MinutesViewer
          minutes={minutes}
          latest={latest}
          available={available}
          navigate={navigate}
          match={match}
          onReextract={onReextract}
          reextracting={reextracting}
        />
      ) : (
        <p className="studio-empty-state" role="status">
          {error || "Đang tải biên bản…"}
        </p>
      )}
      {!minutes && error && (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={loading}
          onClick={() => setAttempt((value) => value + 1)}
        >
          <Icon name="refresh" size={14} /> Tải lại biên bản
        </Button>
      )}
    </section>
  );
}

function SourceWorkspace({
  api,
  meetingId,
  expiresAt,
  reextractSignal,
  onError,
  onLatest,
  onCompletedChange,
  onReextractBusy,
  verifyingSource,
  target,
  waitForTarget,
}: {
  api: Api;
  meetingId: string;
  expiresAt?: string;
  reextractSignal: { id: number; revisionId?: string } | null;
  onError: (error: unknown) => boolean;
  onLatest: (id: string) => void;
  onCompletedChange: (completed: boolean) => void;
  onReextractBusy: (busy: boolean) => void;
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
  const lastReextract = useRef<number>(0);
  const reextractFn = processing.reextract;
  useEffect(() => {
    onReextractBusy(
      processing.busy ||
        (job?.stage === "extraction" && job.status === "running"),
    );
  }, [job?.stage, job?.status, onReextractBusy, processing.busy]);
  useEffect(() => {
    if (!reextractSignal || reextractSignal.id === lastReextract.current)
      return;
    lastReextract.current = reextractSignal.id;
    void reextractFn(reextractSignal.revisionId);
  }, [reextractFn, reextractSignal]);
  const [latest, setLatest] = useState<Transcript>();
  const [historical, setHistorical] = useState<Transcript>();
  const [revisions, setRevisions] = useState<RevisionInfo[]>([]);
  const [selection, setSelection] = useState("");
  const [segmentId, setSegmentId] = useState<string>();
  const [active, setActive] = useState<string>();
  const [seek, setSeek] = useState<Seek | null>(null);
  const [editing, setEditing] = useState<Transcript>();
  const [transcriptTab, setTranscriptTab] = useState<"view" | "edit">("view");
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
    onCompletedChange(status === "completed");
  }, [status, onCompletedChange]);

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
      className="studio-column studio-source-column"
      hidden={verifyingSource}
    >
      {!verifyingSource && (!waitForTarget || verifiedTarget) && (
        <section className="pilot-card">
          {(!waitForTarget || target === verifiedTarget) && (
            <SourceMediaPlayer
              api={api}
              target={seek}
              expiresAt={expiresAt}
              onTime={onTime}
              onError={onError}
            />
          )}
          <ProcessingPanel
            state={processing}
            onReextract={() => void processing.reextract(latest?.revision_id)}
          />
        </section>
      )}
      <section className="pilot-card">
        <div className="studio-transcript-toolbar">
          <h2>
            <Icon name="mic" size={16} /> Bản chép lời
          </h2>
          {(revisions.length > 0 || selection) && (
            <label className="studio-select-field">
              Phiên bản
              <select
                className="studio-select"
                value={selection}
                onChange={(event) =>
                  setNavigation({ revision: event.target.value })
                }
              >
                <option value="">Mới nhất</option>
                {revisions.map((revision) => (
                  <option
                    key={revision.revision_id}
                    value={revision.revision_id}
                  >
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
        </div>
        {sourceMessage && (
          <p className="studio-status-banner is-alert" role="alert">
            {sourceMessage}
          </p>
        )}
        {loading && (
          <p className="studio-status-banner" role="status">
            Đang mở phiên bản nguồn…
          </p>
        )}
        {message && (
          <>
            <p className="studio-status-banner is-alert" role="alert">
              {message}
            </p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setReload((value) => value + 1)}
            >
              <Icon name="refresh" size={14} /> Tải lại bản chép lời
            </Button>
          </>
        )}
        {!transcript && !message && (
          <p className="studio-empty-state" role="status">
            {noSpeech
              ? "Không phát hiện lời nói trong bản ghi."
              : "Bản chép lời chưa sẵn sàng."}
          </p>
        )}
        {transcript && (
          <>
            <div className="studio-transcript-subbar">
              <p className="studio-revision-meta">
                <span>
                  Phiên bản {transcript.revision_number}{" "}
                  {historical
                    ? "· Chỉ đọc"
                    : loading || latestUnconfirmed
                      ? "· Chưa xác nhận mới nhất"
                      : "· Mới nhất"}
                </span>
              </p>
              {!historical &&
                !loading &&
                !latestUnconfirmed &&
                transcript.segments.length > 0 && (
                  <div
                    className="studio-transcript-tabs"
                    role="group"
                    aria-label="Chế độ bản chép lời"
                  >
                    <button
                      type="button"
                      className={`studio-transcript-tab${!(editing && transcriptTab === "edit") ? " is-active" : ""}`}
                      aria-pressed={!(editing && transcriptTab === "edit")}
                      onClick={() => setTranscriptTab("view")}
                    >
                      Xem bản chép lời
                    </button>
                    <button
                      type="button"
                      className={`studio-transcript-tab${editing && transcriptTab === "edit" ? " is-active" : ""}`}
                      aria-pressed={Boolean(
                        editing && transcriptTab === "edit",
                      )}
                      onClick={() => {
                        if (!editing) setEditing(transcript);
                        setTranscriptTab("edit");
                      }}
                    >
                      <Icon name="edit" size={13} /> Chỉnh sửa bản chép lời
                    </button>
                  </div>
                )}
            </div>
            {editing && (
              <div
                className="studio-editor-panel"
                hidden={!!historical || transcriptTab !== "edit"}
              >
                <TranscriptEditor
                  api={api}
                  initial={editing}
                  onClose={() => {
                    setEditing(undefined);
                    setTranscriptTab("view");
                  }}
                  onLatest={observeLatest}
                  onError={onError}
                  onSaved={(next) => {
                    observeLatest(next);
                    setEditing(undefined);
                    setTranscriptTab("view");
                    setNavigation({ revision: "" });
                  }}
                />
              </div>
            )}
            <div
              className={
                editing && !historical && transcriptTab === "edit"
                  ? "studio-transcript-reference"
                  : undefined
              }
            >
              {editing && !historical && transcriptTab === "edit" && (
                <p className="studio-reference-label">
                  Bản chép lời tham chiếu
                </p>
              )}
              <TranscriptViewer
                key={transcript.revision_id}
                transcript={transcript}
                active={active}
                selected={segmentId}
                seek={jump}
                clearSelection={() => setSegmentId(undefined)}
              />
            </div>
          </>
        )}
        {latestUnconfirmed && !historical && (
          <div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setNavigation({ revision: "" })}
            >
              <Icon name="refresh" size={14} /> Kiểm tra phiên bản mới nhất
            </Button>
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
  const [completedVersion, setCompletedVersion] = useState(0);
  const [reextractSignal, setReextractSignal] = useState<{
    id: number;
    revisionId?: string;
  } | null>(null);
  const [reextracting, setReextracting] = useState(false);
  const wasCompleted = useRef(false);
  const onCompletedChange = useCallback((isCompleted: boolean) => {
    if (isCompleted && !wasCompleted.current) {
      setCompletedVersion((value) => value + 1);
    }
    wasCompleted.current = isCompleted;
  }, []);
  const triggerReextract = useCallback((revisionId?: string) => {
    setReextractSignal((current) => ({
      id: (current?.id ?? 0) + 1,
      revisionId,
    }));
  }, []);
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
  const expiresAt =
    attachment?.status === "attached" ? attachment.expires_at : undefined;
  return (
    <div className="meeting-workspace">
      {!attachment && !message && (
        <p className="studio-status-banner" role="status">
          Đang kiểm tra bản ghi…
        </p>
      )}
      {message && (
        <div className="pilot-card">
          <p className="studio-status-banner is-alert" role="alert">
            {message}
          </p>
          <Button type="button" variant="secondary" size="sm" onClick={refresh}>
            <Icon name="refresh" size={14} /> Kiểm tra lại
          </Button>
        </div>
      )}
      {attachment?.status === "absent" && (
        <div className="pilot-card">
          <MediaUpload api={api} refresh={refresh} attached={attach} />
        </div>
      )}
      {attachment?.status === "reserved" && (
        <section className="pilot-card">
          <p className="studio-status-banner is-warning" role="status">
            Đang chờ xác nhận tệp tải lên.
          </p>
          <Button type="button" variant="secondary" size="sm" onClick={refresh}>
            <Icon name="refresh" size={14} /> Kiểm tra tệp đính kèm
          </Button>
        </section>
      )}
      {(lost || attachment?.status === "expired") && (
        <p className="studio-status-banner is-warning" role="status">
          {lost || "Bản ghi và bản chép lời đã hết hạn."}
        </p>
      )}
      {verifyingSource && (
        <div className="pilot-card">
          <p className="studio-status-banner" role="status">
            Đang xác minh bản ghi còn khả dụng.
          </p>
          {!message && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={refresh}
            >
              <Icon name="refresh" size={14} /> Kiểm tra tệp đính kèm
            </Button>
          )}
        </div>
      )}
      {transcriptMatch && attachment && (!attached || !match.target) && (
        <p className="studio-status-banner is-warning" role="status">
          Nguồn của kết quả tìm kiếm không còn khả dụng.
        </p>
      )}
      {match && (
        <div>
          <Link className="pilot-back" href={detailHref}>
            <Icon name="layers" size={14} /> Mở chi tiết cuộc họp
          </Link>
        </div>
      )}
      <div
        className={`studio-split-grid${attached && showSource ? " has-source" : ""}`}
      >
        {attached && showSource && (
          <SourceWorkspace
            api={api}
            meetingId={id}
            expiresAt={expiresAt}
            reextractSignal={reextractSignal}
            target={target}
            waitForTarget={!!match}
            onError={onError}
            onLatest={setLatest}
            onCompletedChange={onCompletedChange}
            onReextractBusy={setReextracting}
            verifyingSource={!available}
          />
        )}
        <div className="studio-column">
          <MinutesPanel
            api={api}
            completedVersion={completedVersion}
            sourceUnavailable={!!lost || attachment?.status === "expired"}
            latest={latest}
            available={!!available}
            navigate={setTarget}
            match={minutesMatch}
            onReextract={triggerReextract}
            reextracting={reextracting}
          />
        </div>
      </div>
    </div>
  );
}
