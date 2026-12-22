"use client";

import { Suspense, useState } from "react";
import AccountWorkspace from "./account-workspace";
import CreateMeeting from "./create-meeting";
import MeetingHistory from "./meeting-history";

export default function PilotHome() {
  const [historyVersion, setHistoryVersion] = useState(0);

  return (
    <AccountWorkspace>
      <div className="studio-page-header">
        <div>
          <h1 className="page-title">Cuộc họp của bạn</h1>
          <p className="studio-page-subtitle">
            Tạo phiên họp mới, tải bản ghi âm thanh và tìm kiếm xuyên suốt bản
            chép lời cùng biên bản đã lưu.
          </p>
        </div>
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
