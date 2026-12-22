import { useEffect, useRef, useState } from "react";
import { AppApiError, connectionMessage } from "@/lib/app-api";
import type { meetingApi, Minutes, MinutesEditInput } from "@/lib/meeting-api";
import { redirectIfSignedOut } from "../account-workspace";
import Icon from "../icon";
import { Button } from "../ui";

type PriorityValue = "" | "High" | "Medium" | "Low";

type DraftState = {
  overview: string;
  keyTopics: Array<{ index: number; topic: string; brief_discussion: string }>;
  actionItems: Array<{
    id: string;
    task: string;
    owner: string;
    due_date: string;
    priority: PriorityValue;
    context: string;
  }>;
  decisionLog: Array<{
    id: string;
    decision: string;
    rationale: string;
    alternatives_considered: string;
  }>;
  openIssues: Array<{
    id: string;
    issue_or_question: string;
    raised_by: string;
    blocker_severity: PriorityValue;
  }>;
};

function draftFromMinutes(minutes: Minutes): DraftState {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  return {
    overview: meeting_summary?.overview ?? "",
    keyTopics:
      meeting_summary?.key_topics.map((topic, index) => ({
        index,
        topic: topic.topic,
        brief_discussion: topic.brief_discussion,
      })) ?? [],
    actionItems:
      action_items?.map((item) => ({
        id: item.id,
        task: item.task,
        owner: item.owner ?? "",
        due_date: item.due_date ?? "",
        priority: item.priority ?? "",
        context: item.context ?? "",
      })) ?? [],
    decisionLog:
      decision_log?.map((item) => ({
        id: item.id,
        decision: item.decision,
        rationale: item.rationale ?? "",
        alternatives_considered: item.alternatives_considered ?? "",
      })) ?? [],
    openIssues:
      open_issues?.map((item) => ({
        id: item.id,
        issue_or_question: item.issue_or_question,
        raised_by: item.raised_by ?? "",
        blocker_severity: item.blocker_severity ?? "",
      })) ?? [],
  };
}

function buildPayload(minutes: Minutes, draft: DraftState): MinutesEditInput {
  const payload: MinutesEditInput = {};
  if (minutes.modules.meeting_summary) {
    payload.meeting_summary = {
      overview: draft.overview.trim(),
      key_topics: draft.keyTopics.map((topic) => ({
        index: topic.index,
        topic: topic.topic.trim(),
        brief_discussion: topic.brief_discussion.trim(),
      })),
    };
  }
  if (minutes.modules.action_items) {
    payload.action_items = draft.actionItems.map((item) => ({
      id: item.id,
      task: item.task.trim(),
      owner: item.owner.trim() || null,
      due_date: item.due_date.trim() || null,
      priority: item.priority || null,
      context: item.context.trim() || null,
    }));
  }
  if (minutes.modules.decision_log) {
    payload.decision_log = draft.decisionLog.map((item) => ({
      id: item.id,
      decision: item.decision.trim(),
      rationale: item.rationale.trim() || null,
      alternatives_considered: item.alternatives_considered.trim() || null,
    }));
  }
  if (minutes.modules.open_issues) {
    payload.open_issues = draft.openIssues.map((item) => ({
      id: item.id,
      issue_or_question: item.issue_or_question.trim(),
      raised_by: item.raised_by.trim() || null,
      blocker_severity: item.blocker_severity || null,
    }));
  }
  return payload;
}

export function MinutesEditor({
  api,
  minutes,
  onSaved,
  onCancel,
}: {
  api: ReturnType<typeof meetingApi>;
  minutes: Minutes;
  onSaved: (updated: Minutes) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<DraftState>(() =>
    draftFromMinutes(minutes),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController | null>(null);

  useEffect(() => () => pending.current?.abort(), []);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;

    if (minutes.modules.meeting_summary && !draft.overview.trim()) {
      setError("Phần tổng quan cuộc họp không được để trống.");
      return;
    }
    if (
      draft.keyTopics.some(
        (topic) => !topic.topic.trim() || !topic.brief_discussion.trim(),
      )
    ) {
      setError("Tiêu đề và nội dung chủ đề không được để trống.");
      return;
    }
    if (draft.actionItems.some((item) => !item.task.trim())) {
      setError("Nội dung công việc không được để trống.");
      return;
    }
    if (draft.decisionLog.some((item) => !item.decision.trim())) {
      setError("Nội dung quyết định không được để trống.");
      return;
    }
    if (draft.openIssues.some((item) => !item.issue_or_question.trim())) {
      setError("Nội dung vấn đề còn mở không được để trống.");
      return;
    }

    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      const updated = await api.updateMinutes(
        buildPayload(minutes, draft),
        controller.signal,
      );
      if (!controller.signal.aborted) onSaved(updated);
    } catch (failure) {
      if (controller.signal.aborted || redirectIfSignedOut(failure)) return;
      setError(
        failure instanceof AppApiError && failure.code === "VALIDATION_ERROR"
          ? "Kiểm tra lại các trường vừa chỉnh sửa (ngày hạn định dạng YYYY-MM-DD và nội dung không để trống)."
          : connectionMessage(
              failure,
              "Không thể lưu biên bản. Vui lòng thử lại.",
            ),
      );
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <form className="studio-minutes-editor" onSubmit={save} noValidate>
      <div className="studio-minutes-editor-bar">
        <p className="studio-progress-label">
          Chỉnh sửa nội dung biên bản · Dẫn nguồn và mốc thời gian vẫn được giữ
          nguyên.
        </p>
        <div className="studio-editor-actions">
          <Button type="submit" size="sm" disabled={busy}>
            <Icon name="check" size={14} />
            {busy ? "Đang lưu…" : "Lưu biên bản"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={onCancel}
          >
            Hủy chỉnh sửa
          </Button>
        </div>
      </div>

      {error && (
        <p className="studio-status-banner is-alert" role="alert">
          {error}
        </p>
      )}

      {minutes.modules.meeting_summary && (
        <section className="studio-module-card is-summary">
          <div className="studio-module-header">
            <span className="studio-module-badge">01</span>
            <h3>Tóm tắt cuộc họp</h3>
          </div>
          <div className="studio-module-body">
            <label className="studio-editor-field">
              Tổng quan cuộc họp
              <textarea
                className="studio-editor-textarea"
                rows={4}
                disabled={busy}
                value={draft.overview}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    overview: event.target.value,
                  }))
                }
              />
            </label>
            {draft.keyTopics.map((topic, idx) => (
              <div className="studio-minutes-edit-item" key={topic.index}>
                <label className="studio-editor-field">
                  Chủ đề {String(idx + 1).padStart(2, "0")}
                  <input
                    className="text-input"
                    type="text"
                    disabled={busy}
                    value={topic.topic}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        keyTopics: current.keyTopics.map((item, i) =>
                          i === idx ? { ...item, topic: value } : item,
                        ),
                      }));
                    }}
                  />
                </label>
                <label className="studio-editor-field">
                  Nội dung thảo luận
                  <textarea
                    className="studio-editor-textarea"
                    rows={2}
                    disabled={busy}
                    value={topic.brief_discussion}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        keyTopics: current.keyTopics.map((item, i) =>
                          i === idx
                            ? { ...item, brief_discussion: value }
                            : item,
                        ),
                      }));
                    }}
                  />
                </label>
              </div>
            ))}
          </div>
        </section>
      )}

      {minutes.modules.action_items && draft.actionItems.length > 0 && (
        <section className="studio-module-card is-actions">
          <div className="studio-module-header">
            <span className="studio-module-badge">02</span>
            <h3>Công việc</h3>
            <span className="studio-module-count">
              {draft.actionItems.length}
            </span>
          </div>
          <div className="studio-module-body">
            {draft.actionItems.map((item, idx) => (
              <div className="studio-minutes-edit-item" key={item.id}>
                <span className="studio-item-id is-action">{item.id}</span>
                <label className="studio-editor-field">
                  Đầu việc
                  <input
                    className="text-input"
                    type="text"
                    disabled={busy}
                    value={item.task}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        actionItems: current.actionItems.map((entry, i) =>
                          i === idx ? { ...entry, task: value } : entry,
                        ),
                      }));
                    }}
                  />
                </label>
                <div className="studio-minutes-edit-grid">
                  <label className="studio-editor-field">
                    Người phụ trách
                    <input
                      className="text-input"
                      type="text"
                      placeholder="Để trống nếu chưa xác định"
                      disabled={busy}
                      value={item.owner}
                      onChange={(event) => {
                        const value = event.target.value;
                        setDraft((current) => ({
                          ...current,
                          actionItems: current.actionItems.map((entry, i) =>
                            i === idx ? { ...entry, owner: value } : entry,
                          ),
                        }));
                      }}
                    />
                  </label>
                  <label className="studio-editor-field">
                    Hạn hoàn thành
                    <input
                      className="text-input"
                      type="date"
                      min="0001-01-01"
                      max="9999-12-31"
                      disabled={busy}
                      value={item.due_date}
                      onChange={(event) => {
                        const value = event.target.value;
                        setDraft((current) => ({
                          ...current,
                          actionItems: current.actionItems.map((entry, i) =>
                            i === idx ? { ...entry, due_date: value } : entry,
                          ),
                        }));
                      }}
                    />
                  </label>
                  <label className="studio-editor-field">
                    Mức ưu tiên
                    <select
                      className="studio-select"
                      disabled={busy}
                      value={item.priority}
                      onChange={(event) => {
                        const value = event.target.value as PriorityValue;
                        setDraft((current) => ({
                          ...current,
                          actionItems: current.actionItems.map((entry, i) =>
                            i === idx ? { ...entry, priority: value } : entry,
                          ),
                        }));
                      }}
                    >
                      <option value="">Chưa đặt</option>
                      <option value="High">Cao</option>
                      <option value="Medium">Trung bình</option>
                      <option value="Low">Thấp</option>
                    </select>
                  </label>
                </div>
                <label className="studio-editor-field">
                  Ghi chú / ngữ cảnh
                  <textarea
                    className="studio-editor-textarea"
                    rows={2}
                    placeholder="Có thể để trống"
                    disabled={busy}
                    value={item.context}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        actionItems: current.actionItems.map((entry, i) =>
                          i === idx ? { ...entry, context: value } : entry,
                        ),
                      }));
                    }}
                  />
                </label>
              </div>
            ))}
          </div>
        </section>
      )}

      {minutes.modules.decision_log && draft.decisionLog.length > 0 && (
        <section className="studio-module-card is-decisions">
          <div className="studio-module-header">
            <span className="studio-module-badge">03</span>
            <h3>Quyết định</h3>
            <span className="studio-module-count">
              {draft.decisionLog.length}
            </span>
          </div>
          <div className="studio-module-body">
            {draft.decisionLog.map((item, idx) => (
              <div className="studio-minutes-edit-item" key={item.id}>
                <span className="studio-item-id is-decision">{item.id}</span>
                <label className="studio-editor-field">
                  Quyết định
                  <input
                    className="text-input"
                    type="text"
                    disabled={busy}
                    value={item.decision}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        decisionLog: current.decisionLog.map((entry, i) =>
                          i === idx ? { ...entry, decision: value } : entry,
                        ),
                      }));
                    }}
                  />
                </label>
                <label className="studio-editor-field">
                  Lý do / căn cứ
                  <textarea
                    className="studio-editor-textarea"
                    rows={2}
                    placeholder="Có thể để trống"
                    disabled={busy}
                    value={item.rationale}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        decisionLog: current.decisionLog.map((entry, i) =>
                          i === idx ? { ...entry, rationale: value } : entry,
                        ),
                      }));
                    }}
                  />
                </label>
                <label className="studio-editor-field">
                  Phương án đã cân nhắc
                  <input
                    className="text-input"
                    type="text"
                    placeholder="Có thể để trống"
                    disabled={busy}
                    value={item.alternatives_considered}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        decisionLog: current.decisionLog.map((entry, i) =>
                          i === idx
                            ? { ...entry, alternatives_considered: value }
                            : entry,
                        ),
                      }));
                    }}
                  />
                </label>
              </div>
            ))}
          </div>
        </section>
      )}

      {minutes.modules.open_issues && draft.openIssues.length > 0 && (
        <section className="studio-module-card is-issues">
          <div className="studio-module-header">
            <span className="studio-module-badge">04</span>
            <h3>Vấn đề còn mở</h3>
            <span className="studio-module-count">
              {draft.openIssues.length}
            </span>
          </div>
          <div className="studio-module-body">
            {draft.openIssues.map((item, idx) => (
              <div className="studio-minutes-edit-item" key={item.id}>
                <span className="studio-item-id is-issue">{item.id}</span>
                <label className="studio-editor-field">
                  Vấn đề / câu hỏi
                  <input
                    className="text-input"
                    type="text"
                    disabled={busy}
                    value={item.issue_or_question}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((current) => ({
                        ...current,
                        openIssues: current.openIssues.map((entry, i) =>
                          i === idx
                            ? { ...entry, issue_or_question: value }
                            : entry,
                        ),
                      }));
                    }}
                  />
                </label>
                <div className="studio-minutes-edit-grid">
                  <label className="studio-editor-field">
                    Người nêu
                    <input
                      className="text-input"
                      type="text"
                      placeholder="Để trống nếu chưa xác định"
                      disabled={busy}
                      value={item.raised_by}
                      onChange={(event) => {
                        const value = event.target.value;
                        setDraft((current) => ({
                          ...current,
                          openIssues: current.openIssues.map((entry, i) =>
                            i === idx ? { ...entry, raised_by: value } : entry,
                          ),
                        }));
                      }}
                    />
                  </label>
                  <label className="studio-editor-field">
                    Mức độ ảnh hưởng
                    <select
                      className="studio-select"
                      disabled={busy}
                      value={item.blocker_severity}
                      onChange={(event) => {
                        const value = event.target.value as PriorityValue;
                        setDraft((current) => ({
                          ...current,
                          openIssues: current.openIssues.map((entry, i) =>
                            i === idx
                              ? { ...entry, blocker_severity: value }
                              : entry,
                          ),
                        }));
                      }}
                    >
                      <option value="">Chưa đặt</option>
                      <option value="High">Cao</option>
                      <option value="Medium">Trung bình</option>
                      <option value="Low">Thấp</option>
                    </select>
                  </label>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="studio-editor-actions">
        <Button type="submit" size="sm" disabled={busy}>
          <Icon name="check" size={14} />
          {busy ? "Đang lưu…" : "Lưu biên bản"}
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={busy}
          onClick={onCancel}
        >
          Hủy chỉnh sửa
        </Button>
      </div>
    </form>
  );
}
