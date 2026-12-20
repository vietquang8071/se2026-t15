import { memo, useEffect, useRef, useState } from "react";
import type {
  meetingApi,
  RevisionEdit,
  Segment,
  Transcript,
} from "@/lib/meeting-api";
import {
  draftFromEdit,
  errorCode,
  formatTimestamp,
  revisionPayload,
  workflowMessage,
  type Draft,
} from "@/lib/meeting-workflow";
import { redirectIfSignedOut } from "../account-workspace";

const emptyDraft: Draft = { speakers: {}, segments: {} };
const pageSize = 100;

const TranscriptRow = memo(function TranscriptRow({
  segment,
  speaker,
  active,
  selected,
  seek,
}: {
  segment: Segment;
  speaker: string;
  active: boolean;
  selected: boolean;
  seek: (segment: Segment) => void;
}) {
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (selected) row.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  return (
    <li
      ref={row}
      data-segment-id={segment.id}
      aria-current={selected || active ? "true" : undefined}
    >
      <button type="button" onClick={() => seek(segment)}>
        {segment.id} · {formatTimestamp(segment.start)}–
        {formatTimestamp(segment.end)}
      </button>
      <p>
        <strong>{speaker}</strong> ({segment.speaker})
      </p>
      <p>{segment.text}</p>
    </li>
  );
});

export function TranscriptViewer({
  transcript,
  active,
  selected,
  seek,
  clearSelection,
}: {
  transcript: Transcript;
  active: string | undefined;
  selected: string | undefined;
  seek: (segment: Segment) => void;
  clearSelection: () => void;
}) {
  const [page, setPage] = useState(0);
  const index = selected
    ? transcript.segments.findIndex(({ id }) => id === selected)
    : -1;
  const currentPage = index >= 0 ? Math.floor(index / pageSize) : page;
  const speakers = new Map(
    transcript.speakers.map(({ id, name }) => [id, name]),
  );
  return (
    <>
      {transcript.warnings.map((warning, i) => (
        <p key={i}>{warning}</p>
      ))}
      {!transcript.segments.length && (
        <p>Không phát hiện lời nói trong bản ghi.</p>
      )}
      <ol className="workspace-transcript" start={currentPage * pageSize + 1}>
        {transcript.segments
          .slice(currentPage * pageSize, (currentPage + 1) * pageSize)
          .map((segment) => (
            <TranscriptRow
              key={segment.id}
              segment={segment}
              speaker={speakers.get(segment.speaker) ?? "Chưa xác định"}
              active={active === segment.id}
              selected={selected === segment.id}
              seek={seek}
            />
          ))}
      </ol>
      {transcript.segments.length > pageSize && (
        <label>
          Trang bản chép lời{" "}
          <select
            value={currentPage}
            onChange={(event) => {
              setPage(Number(event.target.value));
              clearSelection();
            }}
          >
            {Array.from(
              { length: Math.ceil(transcript.segments.length / pageSize) },
              (_, i) => (
                <option value={i} key={i}>
                  {i + 1}
                </option>
              ),
            )}
          </select>
        </label>
      )}
    </>
  );
}

export function TranscriptEditor({
  api,
  initial,
  onClose,
  onSaved,
  onLatest,
  onError,
}: {
  api: ReturnType<typeof meetingApi>;
  initial: Transcript;
  onClose: () => void;
  onSaved: (revision: Transcript) => void;
  onLatest: (revision: Transcript) => void;
  onError: (error: unknown) => boolean;
}) {
  const [base, setBase] = useState(initial);
  const [draft, setDraft] = useState(emptyDraft);
  const [selected, setSelected] = useState(initial.segments[0]?.id ?? "");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [latest, setLatest] = useState<Transcript>();
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  const segment = base.segments.find(({ id }) => id === selected);
  const edit = draft.segments[selected];

  async function refresh(signal: AbortSignal) {
    try {
      const revision = await api.transcript(signal);
      if (!signal.aborted) {
        onLatest(revision);
        setLatest(revision);
      }
    } catch (error) {
      if (!signal.aborted && !redirectIfSignedOut(error) && !onError(error))
        setMessage("Chưa tải được phiên bản mới nhất. Bản nháp vẫn được giữ.");
    }
  }

  async function run(loadOnly = false) {
    if (pending.current) return;
    const request = new AbortController();
    pending.current = request;
    setBusy(true);
    setMessage("");
    let body: RevisionEdit | undefined;
    try {
      if (loadOnly) {
        await refresh(request.signal);
        return;
      }
      try {
        body = revisionPayload(base, draft);
      } catch (error) {
        setMessage((error as Error).message);
        return;
      }
      const next = await api.edit(body, request.signal);
      if (!request.signal.aborted) onSaved(next);
    } catch (error) {
      if (
        request.signal.aborted ||
        redirectIfSignedOut(error) ||
        onError(error)
      )
        return;
      if (errorCode(error) === "REVISION_CONFLICT" && body) {
        setDraft(draftFromEdit(body));
        setConflict(true);
        setLatest(undefined);
        setMessage(workflowMessage("REVISION_CONFLICT", ""));
        await refresh(request.signal);
      } else {
        setMessage(
          workflowMessage(
            errorCode(error),
            "Không thể lưu. Kiểm tra nội dung, tên người nói và kết nối rồi thử lại.",
          ),
        );
      }
    } finally {
      pending.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run();
      }}
    >
      <p>Đang sửa phiên bản {base.revision_number}.</p>
      {conflict && (
        <div>
          <p>Đối chiếu bản nháp với phiên bản mới trước khi lưu.</p>
          {latest ? (
            <>
              <ul>
                {latest.speakers
                  .filter(({ id }) => id in draft.speakers)
                  .map(({ id, name }) => (
                    <li key={id}>
                      {id} · Tên mới nhất: {name} · Bản nháp:{" "}
                      {draft.speakers[id]}
                    </li>
                  ))}
                {latest.segments
                  .filter(({ id }) => id in draft.segments)
                  .map(({ id, text, speaker }) => (
                    <li key={id}>
                      {id} · Phiên bản mới nhất ({speaker}): {text}
                      <p>
                        Bản nháp: {draft.segments[id].speaker}{" "}
                        {draft.segments[id].text}
                      </p>
                    </li>
                  ))}
              </ul>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setBase(latest);
                  setConflict(false);
                  setLatest(undefined);
                  setMessage("");
                }}
              >
                Tiếp tục đối chiếu trên phiên bản {latest.revision_number}
              </button>
            </>
          ) : (
            <button type="button" disabled={busy} onClick={() => run(true)}>
              Tải phiên bản mới nhất
            </button>
          )}
        </div>
      )}
      <fieldset disabled={busy || conflict}>
        <legend>Người nói</legend>
        {base.speakers
          .filter(({ id }) => id !== "unknown")
          .map(({ id, name }) => (
            <label key={id}>
              {id}{" "}
              <input
                value={draft.speakers[id] ?? name}
                onChange={(event) => {
                  const value = event.target.value;
                  setDraft((previous) => ({
                    ...previous,
                    speakers: { ...previous.speakers, [id]: value },
                  }));
                }}
              />
            </label>
          ))}
      </fieldset>
      <fieldset disabled={busy || conflict}>
        <legend>Nội dung đoạn</legend>
        <label>
          Đoạn cần sửa{" "}
          <select
            value={selected}
            onChange={(event) => setSelected(event.target.value)}
          >
            {base.segments.map(({ id, start }) => (
              <option key={id} value={id}>
                {id} · {formatTimestamp(start)}
              </option>
            ))}
          </select>
        </label>
        {segment && (
          <>
            <label>
              Người nói của đoạn{" "}
              <select
                value={edit?.speaker ?? segment.speaker}
                onChange={(event) => {
                  const speaker = event.target.value;
                  setDraft((previous) => ({
                    ...previous,
                    segments: {
                      ...previous.segments,
                      [selected]: { ...edit, speaker },
                    },
                  }));
                }}
              >
                {!base.speakers.some(({ id }) => id === "unknown") && (
                  <option value="unknown">Chưa xác định</option>
                )}
                {base.speakers.map(({ id, name }) => (
                  <option key={id} value={id}>
                    {name} ({id})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Lời thoại{" "}
              <input
                value={edit?.text ?? segment.text}
                onChange={(event) => {
                  const text = event.target.value;
                  setDraft((previous) => ({
                    ...previous,
                    segments: {
                      ...previous.segments,
                      [selected]: { ...edit, text },
                    },
                  }));
                }}
              />
            </label>
          </>
        )}
      </fieldset>
      <button type="submit" disabled={busy || conflict}>
        {busy ? "Đang xử lý…" : "Lưu phiên bản"}
      </button>
      <button type="button" disabled={busy} onClick={onClose}>
        Hủy chỉnh sửa
      </button>
      {message && <p role="alert">{message}</p>}
    </form>
  );
}
