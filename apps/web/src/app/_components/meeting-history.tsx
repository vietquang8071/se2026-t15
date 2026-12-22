"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  useCallback,
  useLayoutEffect,
  useMemo,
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
import Icon from "./icon";
import { Button } from "./ui";

export default function MeetingHistory() {
  const params = useSearchParams();
  const scope = searchParams(readMeetingSearch(params)).toString();
  return <SearchHistory scope={scope} />;
}

function SearchHistory({ scope }: { scope: string }) {
  const submitted = useMemo(
    () => readMeetingSearch(new URLSearchParams(scope)),
    [scope],
  );
  const [observedScope, setObservedScope] = useState(scope);
  const [form, setForm] = useState({ scope, draft: submitted, validation: "" });
  const { draft, validation } = form;
  const invalidScope = validateMeetingSearch(submitted);

  if (scope !== observedScope) {
    setObservedScope(scope);
    // A local submission can reach the address bar before the router commits.
    // Keep edits made in that interval. External history changes restore the URL.
    if (scope !== form.scope) {
      setForm({ scope, draft: submitted, validation: "" });
    }
  }

  function edit(field: keyof MeetingSearch, value: string) {
    setForm((current) => ({
      ...current,
      validation: "",
      draft: { ...current.draft, [field]: value },
    }));
  }

  function submit(next: MeetingSearch) {
    const search = { ...next, q: next.q.trim() };
    const error = validateMeetingSearch(search);
    if (error) {
      setForm((current) => ({ ...current, draft: next, validation: error }));
      return;
    }
    const params = searchParams(search);
    setForm({ scope: params.toString(), draft: search, validation: "" });
    const href = historyHref(params);
    if (href !== window.location.pathname + window.location.search) {
      window.history.pushState(null, "", href);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit(draft);
  }

  return (
    <section className="pilot-card" aria-labelledby="meeting-history-heading">
      <div className="studio-card-header">
        <h2 id="meeting-history-heading">
          <Icon name="clock" size={16} /> Lịch sử cuộc họp
        </h2>
      </div>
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
            placeholder="Tìm theo tiêu đề, bản chép lời hoặc biên bản…"
            value={draft.q}
            onChange={(event) => edit("q", event.target.value)}
          />
        </label>
        <div className="meeting-search-dates">
          <label className="field">
            Từ ngày
            <input
              className="text-input"
              type="date"
              min="0001-01-01"
              max="9999-12-31"
              value={draft.from}
              onChange={(event) => edit("from", event.target.value)}
            />
          </label>
          <label className="field">
            Đến ngày
            <input
              className="text-input"
              type="date"
              min="0001-01-01"
              max="9999-12-31"
              value={draft.to}
              onChange={(event) => edit("to", event.target.value)}
            />
          </label>
        </div>
        {(validation || invalidScope) && (
          <p role="alert" className="field-error">
            {validation || invalidScope}
          </p>
        )}
        <div className="meeting-search-actions">
          <Button type="submit" size="sm">
            <Icon name="search" size={14} /> Tìm kiếm
          </Button>
          {(draft.q || submitted.q) && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => submit({ ...submitted, q: "" })}
            >
              Xóa từ khóa
            </Button>
          )}
          {(draft.from || draft.to || submitted.from || submitted.to) && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => submit({ ...submitted, from: "", to: "" })}
            >
              Đặt lại bộ lọc ngày
            </Button>
          )}
        </div>
      </form>
      {!invalidScope && (
        <SearchResults
          key={scope}
          search={submitted}
          onOpenMeeting={() =>
            setForm({ scope, draft: submitted, validation: "" })
          }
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
                <p className="meeting-match-snippet">
                  <strong>{matchLabels[meeting.match.source]}</strong> ·{" "}
                  {meeting.match.snippet}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {pending && (
        <p className="studio-status-banner" role="status">
          Đang tải lịch sử cuộc họp…
        </p>
      )}
      {message && (
        <p className="studio-status-banner is-alert" role="alert">
          {message}
        </p>
      )}
      {!pending && !message && items.length === 0 && (
        <p className="studio-empty-state" role="status">
          {searching
            ? "Không tìm thấy cuộc họp phù hợp."
            : "Bạn chưa có cuộc họp nào."}
        </p>
      )}
      {(message || cursor !== null) && (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={pending}
          onClick={() => load(cursor)}
        >
          {message ? "Thử lại" : "Xem thêm cuộc họp"}
        </Button>
      )}
    </div>
  );
}
