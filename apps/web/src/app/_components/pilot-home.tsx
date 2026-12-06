"use client";

import { useState } from "react";
import AccountWorkspace from "./account-workspace";
import CreateMeeting from "./create-meeting";
import MeetingHistory from "./meeting-history";

export default function PilotHome() {
  const [historyVersion, setHistoryVersion] = useState(0);

  return (
    <AccountWorkspace>
      <h1 className="page-title">Cuộc họp của bạn</h1>
      <div className="pilot-grid">
        <CreateMeeting
          onCreated={() => setHistoryVersion((version) => version + 1)}
        />
        <MeetingHistory key={historyVersion} />
      </div>
    </AccountWorkspace>
  );
}
