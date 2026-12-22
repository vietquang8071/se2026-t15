"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppApiError, connectionMessage, requestApp } from "@/lib/app-api";
import type { MatchTarget } from "@/lib/meeting-search";
import type { Meeting } from "@/lib/app-api";
import { redirectIfSignedOut } from "./account-workspace";
import Icon from "./icon";
import MeetingWorkspace from "./meeting/workspace";
import { Button } from "./ui";

type DetailState =
  | { type: "loading" }
  | { type: "ready"; meeting: Meeting }
  | { type: "missing" }
  | { type: "error"; message: string };

export default function MeetingDetail({
  id,
  backHref,
  detailHref,
  match,
}: {
  id: string;
  backHref: string;
  detailHref: string;
  match?: MatchTarget;
}) {
  const [state, setState] = useState<DetailState>({ type: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        // Dot-only URL segments are normalized by the browser before sending.
        if (id === "." || id === "..") {
          setState({ type: "missing" });
          return;
        }
        const meeting = await requestApp<Meeting>(
          `/api/meetings/${encodeURIComponent(id)}`,
          {
            signal: controller.signal,
          },
        );
        if (!controller.signal.aborted) setState({ type: "ready", meeting });
      } catch (error) {
        if (controller.signal.aborted || redirectIfSignedOut(error)) return;
        if (error instanceof AppApiError && error.status === 404) {
          setState({ type: "missing" });
        } else {
          setState({
            type: "error",
            message: connectionMessage(error, "Không thể tải cuộc họp."),
          });
        }
      }
    }
    void load();
    return () => controller.abort();
  }, [id, attempt]);

  return (
    <>
      <Link className="pilot-back" href={backHref}>
        <Icon name="arrow-left" size={14} /> Lịch sử cuộc họp
      </Link>
      {state.type === "loading" && (
        <p className="studio-status-banner" role="status">
          Đang tải cuộc họp…
        </p>
      )}
      {state.type === "missing" && (
        <div className="pilot-card">
          <h1 className="page-title">Không tìm thấy cuộc họp</h1>
          <p className="studio-card-caption">
            Cuộc họp không tồn tại hoặc không thuộc tài khoản hiện tại.
          </p>
        </div>
      )}
      {state.type === "error" && (
        <div className="pilot-card">
          <p className="studio-status-banner is-alert" role="alert">
            {state.message}
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              setState({ type: "loading" });
              setAttempt(attempt + 1);
            }}
          >
            <Icon name="refresh" size={14} /> Thử lại
          </Button>
        </div>
      )}
      {state.type === "ready" && state.meeting.id === id && (
        <>
          <article className="pilot-card pilot-detail">
            <h1 className="page-title">{state.meeting.title}</h1>
            <dl>
              <div className="pilot-detail-meta-group">
                <dt>Ngày họp</dt>
                <dd>
                  <time dateTime={state.meeting.anchor_date}>
                    {state.meeting.anchor_date}
                  </time>
                </dd>
              </div>
              <div className="pilot-detail-meta-group">
                <dt>Người tham gia</dt>
                <dd>
                  {state.meeting.participants.length ? (
                    <ul>
                      {state.meeting.participants.map((name, index) => (
                        <li key={index}>{name}</li>
                      ))}
                    </ul>
                  ) : (
                    "Chưa có người tham gia."
                  )}
                </dd>
              </div>
            </dl>
          </article>
          <MeetingWorkspace
            key={id}
            id={id}
            match={match}
            detailHref={detailHref}
          />
        </>
      )}
    </>
  );
}
