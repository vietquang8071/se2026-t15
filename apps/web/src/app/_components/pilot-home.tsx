"use client";

import { Suspense, useState } from "react";
import AccountWorkspace from "./account-workspace";
import CreateMeeting from "./create-meeting";
import MeetingHistory from "./meeting-history";

export default function PilotHome() {
  const [historyVersion, setHistoryVersion] = useState(0);

  return (
    <AccountWorkspace>
      <div className="page-heading studio-home-heading">
        <div>
          <p className="eyebrow">Không gian làm việc</p>
          <h1 className="page-title">Cuộc họp của bạn</h1>
          <p className="page-description">
            Bắt đầu từ file audio hoặc video cuộc họp để tự động chép lời phân
            biệt người nói và trích xuất biên bản 4 phần truy ngược nguồn.
          </p>
        </div>
        <span className="step-indicator">
          <span className="step-dot" /> 4 phần biên bản MVP
        </span>
      </div>
      <div className="pilot-grid">
        <CreateMeeting
          onCreated={() => setHistoryVersion((version) => version + 1)}
        />
        <Suspense
          fallback={
            <p className="studio-status-banner" role="status">
              Đang mở lịch sử cuộc họp…
            </p>
          }
        >
          <MeetingHistory key={historyVersion} />
        </Suspense>
      </div>
    </AccountWorkspace>
  );
}
