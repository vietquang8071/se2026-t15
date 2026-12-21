"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  AppApiError,
  connectionMessage,
  requestApp,
  type MeetingPage,
  type MeetingResult,
} from "@/lib/app-api";
import {
  appendMeetingPage,
  historyHref,
  matchLabels,
  meetingSearchPath,
  readMeetingSearch,
  resultHref,
  searchParams,
  validateMeetingSearch,
  type MeetingSearch,
} from "@/lib/meeting-search";
import { redirectIfSignedOut } from "./account-workspace";
import { Button } from "./ui";

export default function MeetingHistory() {
  const params = useSearchParams();
  const scope = searchParams(readMeetingSearch(params)).toString();
  return <SearchHistory key={scope} scope={scope} />;
}

function SearchHistory({ scope }: { scope: string }) {
  const [submitted] = useState(() =>
    readMeetingSearch(new URLSearchParams(scope)),
  );
  const [draft, setDraft] = useState(submitted);
  const [validation, setValidation] = useState("");
  const invalidScope = validateMeetingSearch(submitted);

  function submit(next: MeetingSearch) {
    const search = { ...next, q: next.q.trim() };
    const error = validateMeetingSearch(search);
    setDraft(next);
    setValidation(error);
    if (!error) {
      const params = searchParams(search);
      if (params.toString() !== scope)
        window.history.pushState(null, "", historyHref(params));
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit(draft);
  }

  return (
    <section className="pilot-card" aria-labelledby="meeting-history-heading">
      <h2 id="meeting-history-heading">Lịch sử cuộc họp</h2>
      <form
        className="pilot-form meeting-search"
        role="search"
        aria-label="Tìm cuộc họp"
        onSubmit={onSubmit}
      >
        <label className="field">
          Từ khóa
          <input
            className="text-input"
            type="search"
            value={draft.q}
            onChange={(event) => setDraft({ ...draft, q: event.target.value })}
          />
        </label>
        <div className="meeting-search-dates">
          <label className="field">
            Từ ngày
            <input
              className="text-input"
              type="date"
              value={draft.from}
              onChange={(event) =>
                setDraft({ ...draft, from: event.target.value })
              }
            />
          </label>
          <label className="field">
            Đến ngày
            <input
              className="text-input"
              type="date"
              value={draft.to}
              onChange={(event) =>
                setDraft({ ...draft, to: event.target.value })
              }
            />
          </label>
        </div>
        {(validation || invalidScope) && (
          <p role="alert" className="field-error">
            {validation || invalidScope}
          </p>
        )}
        <div className="meeting-search-actions">
          <Button type="submit">Tìm kiếm</Button>
          {(draft.q || submitted.q) && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => submit({ ...submitted, q: "" })}
            >
              Xóa từ khóa
            </Button>
          )}
          {(draft.from || draft.to || submitted.from || submitted.to) && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => submit({ ...submitted, from: "", to: "" })}
            >
              Đặt lại bộ lọc ngày
            </Button>
          )}
        </div>
      </form>
      {!invalidScope && (
        <SearchResults
          search={submitted}
          onOpenMeeting={() => {
            setDraft(submitted);
            setValidation("");
          }}
        />
      )}
    </section>
  );
}

function SearchResults({
  search,
  onOpenMeeting,
}: {
  search: MeetingSearch;
  onOpenMeeting: () => void;
}) {
  const [items, setItems] = useState<MeetingResult[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [pending, setPending] = useState(true);
  const [message, setMessage] = useState("");
  const request = useRef<AbortController | null>(null);
  const searching = !!(search.q || search.from || search.to);

  const load = useCallback(
    (after: string | null) => {
      if (request.current) return;
      const controller = new AbortController();
      request.current = controller;
      if (after === null) {
        setItems([]);
        setCursor(null);
      }
      setPending(true);
      setMessage("");
      void requestApp<MeetingPage>(meetingSearchPath(search, after), {
        signal: controller.signal,
      })
        .then(
          (data) => {
            if (controller.signal.aborted) return;
            setItems((current) =>
              appendMeetingPage(after === null ? [] : current, data.items),
            );
            setCursor(data.next_cursor);
          },
          (error: unknown) => {
            if (controller.signal.aborted || redirectIfSignedOut(error)) return;
            setMessage(
              error instanceof AppApiError && error.fields.includes("q")
                ? "Từ khóa phải có tối đa 200 ký tự hợp lệ."
                : connectionMessage(error, "Không thể tải danh sách cuộc họp."),
            );
          },
        )
        .finally(() => {
          if (controller.signal.aborted) return;
          request.current = null;
          setPending(false);
        });
    },
    [search],
  );

  useLayoutEffect(() => {
    const timer = setTimeout(() => load(null), 0);
    return () => {
      clearTimeout(timer);
      request.current?.abort();
      request.current = null;
    };
  }, [load]);

  return (
    <div aria-busy={pending}>
      {items.length > 0 && (
        <ul className="pilot-meetings">
          {items.map((meeting) => (
            <li key={meeting.id}>
              <div className="meeting-result-heading">
                <Link
                  href={resultHref(meeting, search)}
                  onNavigate={onOpenMeeting}
                >
                  {meeting.title}
                </Link>
                <time dateTime={meeting.anchor_date}>
                  {meeting.anchor_date}
                </time>
              </div>
              <p>
                Người tham gia: {meeting.participants.join(", ") || "Chưa có"}
              </p>
              {meeting.match && (
                <p>
                  <strong>{matchLabels[meeting.match.source]}</strong> ·{" "}
                  {meeting.match.snippet}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {pending && <p role="status">Đang tải lịch sử cuộc họp…</p>}
      {message && <p role="alert">{message}</p>}
      {!pending && !message && items.length === 0 && (
        <p role="status">
          {searching
            ? "Không tìm thấy cuộc họp phù hợp."
            : "Bạn chưa có cuộc họp nào."}
        </p>
      )}
      {(message || cursor !== null) && (
        <Button
          type="button"
          variant="secondary"
          disabled={pending}
          onClick={() => load(cursor)}
        >
          {message ? "Thử lại" : "Xem thêm cuộc họp"}
        </Button>
      )}
    </div>
  );
}
