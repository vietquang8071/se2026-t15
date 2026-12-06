"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { connectionMessage, requestApp } from "@/lib/app-api";
import type { Meeting, MeetingPage } from "@/lib/app-api";
import { redirectIfSignedOut } from "./account-workspace";
import { Button } from "./ui";

export default function MeetingHistory() {
  const [items, setItems] = useState<Meeting[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [pending, setPending] = useState(true);
  const [message, setMessage] = useState("");
  const request = useRef<AbortController | null>(null);

  const load = useCallback((after: string | null) => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    void requestApp<MeetingPage>(
      after
        ? `/api/meetings?cursor=${encodeURIComponent(after)}`
        : "/api/meetings",
      { signal: controller.signal },
    )
      .then(
        (data) => {
          if (controller.signal.aborted) return;
          setItems((current) =>
            after ? [...current, ...data.items] : data.items,
          );
          setCursor(data.next_cursor);
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          if (redirectIfSignedOut(error)) {
            setItems([]);
            setCursor(null);
            return;
          }
          setMessage(
            connectionMessage(error, "Không thể tải lịch sử cuộc họp."),
          );
        },
      )
      .finally(() => {
        if (controller.signal.aborted) return;
        request.current = null;
        setPending(false);
      });
  }, []);

  useEffect(() => {
    load(null);
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, [load]);

  return (
    <section className="pilot-card" aria-labelledby="meeting-history-heading">
      <h2 id="meeting-history-heading">Lịch sử cuộc họp</h2>
      {items.length > 0 && (
        <ul className="pilot-meetings">
          {items.map((meeting) => (
            <li key={meeting.id}>
              <Link href={`/meetings/${encodeURIComponent(meeting.id)}`}>
                {meeting.title}
              </Link>
              <time dateTime={meeting.anchor_date}>{meeting.anchor_date}</time>
            </li>
          ))}
        </ul>
      )}
      {pending && <p role="status">Đang tải lịch sử cuộc họp…</p>}
      {message && <p role="alert">{message}</p>}
      {!pending && !message && items.length === 0 && (
        <p>Bạn chưa có cuộc họp nào.</p>
      )}
      {(message || cursor) && (
        <Button
          type="button"
          variant="secondary"
          disabled={pending}
          onClick={() => {
            setPending(true);
            setMessage("");
            load(cursor);
          }}
        >
          {message ? "Thử lại" : "Xem thêm cuộc họp"}
        </Button>
      )}
    </section>
  );
}
