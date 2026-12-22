import { useEffect, useRef, useState } from "react";
import { AppApiError, connectionMessage } from "@/lib/app-api";
import type { meetingApi, Minutes } from "@/lib/meeting-api";
import { errorCode, workflowMessage } from "@/lib/meeting-workflow";
import {
  buildMinutesPatch,
  draftFromMinutes,
  manualId,
  rebaseMinutesDraft,
  type MinutesDraft,
  type PriorityValue,
} from "@/lib/minutes-edit";
import { redirectIfSignedOut } from "../account-workspace";
import Icon from "../icon";
import { Button } from "../ui";

export function MinutesEditor({
  api,
  minutes,
  reextracting,
  onSaved,
  onLatest,
  onCancel,
}: {
  api: ReturnType<typeof meetingApi>;
  minutes: Minutes;
  reextracting?: boolean;
  onSaved: (updated: Minutes) => void;
  onLatest: (latest: Minutes) => void;
  onCancel: () => void;
}) {
  const [base, setBase] = useState<Minutes>(minutes);
  const [draft, setDraft] = useState<MinutesDraft>(() =>
    draftFromMinutes(minutes),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [latest, setLatest] = useState<Minutes>();
  const pending = useRef<AbortController | null>(null);

  useEffect(() => () => pending.current?.abort(), []);

  const patch = buildMinutesPatch(base, draft);
  const dirty = !!patch;
  useEffect(() => {
    if (!dirty) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function refreshLatest(signal: AbortSignal) {
    try {
      const current = await api.minutes(signal);
      if (!signal.aborted) {
        setLatest(current);
        onLatest(current);
      }
    } catch (failure) {
      if (!signal.aborted && !redirectIfSignedOut(failure)) {
        setError("Chưa tải được biên bản mới nhất. Bản nháp vẫn được giữ.");
      }
    }
  }

  async function loadLatestManual() {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    try {
      await refreshLatest(controller.signal);
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current || conflict || reextracting) return;

    if (base.modules.meeting_summary && !draft.overview.trim()) {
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

    if (!patch) {
      setError("Chưa có thay đổi nào để lưu.");
      return;
    }

    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      const updated = await api.updateMinutes(patch, controller.signal);
      if (!controller.signal.aborted) onSaved(updated);
    } catch (failure) {
      if (controller.signal.aborted || redirectIfSignedOut(failure)) return;
      if (errorCode(failure) === "MINUTES_CONFLICT") {
        setConflict(true);
        setLatest(undefined);
        setError(workflowMessage("MINUTES_CONFLICT", ""));
        await refreshLatest(controller.signal);
      } else {
        setError(
          failure instanceof AppApiError && failure.code === "VALIDATION_ERROR"
            ? "Kiểm tra lại các trường vừa chỉnh sửa (ngày hạn định dạng YYYY-MM-DD và nội dung không để trống)."
            : connectionMessage(
                failure,
                "Không thể lưu biên bản. Vui lòng thử lại.",
              ),
        );
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const disabled = busy || conflict || reextracting;
  const recovery = latest && rebaseMinutesDraft(base, draft, latest);

  function deleteButton(
    group: Exclude<keyof MinutesDraft, "overview">,
    label: string,
    index: number,
  ) {
    const title = `Xóa ${label} ${index + 1}`;
    return (
      <Button
        type="button"
        size="sm"
        variant="secondary"
        disabled={disabled}
        onClick={() => {
          if (window.confirm(`${title} khỏi bản nháp?`))
            setDraft({
              ...draft,
              [group]: draft[group].filter((_, i) => i !== index),
            });
        }}
      >
        {title}
      </Button>
    );
  }

  return (
    <form className="studio-minutes-editor" onSubmit={save} noValidate>
      <div className="studio-minutes-editor-bar">
        <p className="studio-progress-label">
          Chỉnh sửa nội dung biên bản · Chỉ lưu các trường thay đổi và giữ
          nguyên dẫn nguồn gốc.
        </p>
        <div className="studio-editor-actions">
          <Button type="submit" size="sm" disabled={disabled}>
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

      {reextracting && (
        <p role="status">Đang tạo lại biên bản. Bản nháp vẫn được giữ.</p>
      )}
      {conflict && !reextracting && (
        <div className="studio-conflict-box" role="alert">
          <p>
            Biên bản đã thay đổi từ một phiên khác hoặc vừa được tạo lại. Bản
            nháp của bạn vẫn được giữ để đối chiếu.
          </p>
          {latest ? (
            <div className="studio-editor-actions">
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() => {
                  setBase(latest);
                  setDraft(draftFromMinutes(latest));
                  setConflict(false);
                  setLatest(undefined);
                  setError("");
                }}
              >
                Bỏ bản nháp và tải biên bản mới nhất
              </Button>
              {recovery && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy}
                  onClick={() => {
                    if (
                      recovery.overlaps.length &&
                      !window.confirm(
                        `Xung đột với phiên khác: ${recovery.overlaps.join(", ")}. Áp dụng bản nháp cho các xung đột này?`,
                      )
                    )
                      return;
                    setDraft(recovery.resolve());
                    setBase(latest);
                    setConflict(false);
                    setLatest(undefined);
                    setError("");
                  }}
                >
                  Giữ bản nháp và xem lại trước khi lưu
                </Button>
              )}
            </div>
          ) : (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => void loadLatestManual()}
            >
              <Icon name="refresh" size={14} /> Tải biên bản mới nhất
            </Button>
          )}
        </div>
      )}

      {error && !conflict && (
        <p className="studio-status-banner is-alert" role="alert">
          {error}
        </p>
      )}

      {base.modules.meeting_summary && (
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
                disabled={disabled}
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
              <div className="studio-minutes-edit-item" key={topic.id}>
                <label className="studio-editor-field">
                  Chủ đề {String(idx + 1).padStart(2, "0")}
                  <input
                    className="text-input"
                    type="text"
                    disabled={disabled}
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
                    disabled={disabled}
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
                {deleteButton("keyTopics", "chủ đề", idx)}
              </div>
            ))}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={disabled}
              onClick={() =>
                setDraft({
                  ...draft,
                  keyTopics: [
                    ...draft.keyTopics,
                    { id: manualId(), topic: "", brief_discussion: "" },
                  ],
                })
              }
            >
              Thêm chủ đề
            </Button>
          </div>
        </section>
      )}

      {base.modules.action_items && (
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
                <span className="studio-item-id is-action">
                  {item.id.startsWith("M-") ? "Người dùng thêm" : item.id}
                </span>
                <label className="studio-editor-field">
                  Đầu việc
                  <input
                    className="text-input"
                    type="text"
                    disabled={disabled}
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
                      disabled={disabled}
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
                      disabled={disabled}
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
                      disabled={disabled}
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
                    disabled={disabled}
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
                {deleteButton("actionItems", "công việc", idx)}
              </div>
            ))}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={disabled}
              onClick={() =>
                setDraft({
                  ...draft,
                  actionItems: [
                    ...draft.actionItems,
                    {
                      id: manualId(),
                      task: "",
                      owner: "",
                      due_date: "",
                      priority: "",
                      context: "",
                    },
                  ],
                })
              }
            >
              Thêm công việc
            </Button>
          </div>
        </section>
      )}

      {base.modules.decision_log && (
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
                <span className="studio-item-id is-decision">
                  {item.id.startsWith("M-") ? "Người dùng thêm" : item.id}
                </span>
                <label className="studio-editor-field">
                  Quyết định
                  <input
                    className="text-input"
                    type="text"
                    disabled={disabled}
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
                    disabled={disabled}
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
                    disabled={disabled}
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
                {deleteButton("decisionLog", "quyết định", idx)}
              </div>
            ))}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={disabled}
              onClick={() =>
                setDraft({
                  ...draft,
                  decisionLog: [
                    ...draft.decisionLog,
                    {
                      id: manualId(),
                      decision: "",
                      rationale: "",
                      alternatives_considered: "",
                    },
                  ],
                })
              }
            >
              Thêm quyết định
            </Button>
          </div>
        </section>
      )}

      {base.modules.open_issues && (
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
                <span className="studio-item-id is-issue">
                  {item.id.startsWith("M-") ? "Người dùng thêm" : item.id}
                </span>
                <label className="studio-editor-field">
                  Vấn đề / câu hỏi
                  <input
                    className="text-input"
                    type="text"
                    disabled={disabled}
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
                      disabled={disabled}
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
                      disabled={disabled}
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
                {deleteButton("openIssues", "vấn đề", idx)}
              </div>
            ))}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={disabled}
              onClick={() =>
                setDraft({
                  ...draft,
                  openIssues: [
                    ...draft.openIssues,
                    {
                      id: manualId(),
                      issue_or_question: "",
                      raised_by: "",
                      blocker_severity: "",
                    },
                  ],
                })
              }
            >
              Thêm vấn đề
            </Button>
          </div>
        </section>
      )}

      <div className="studio-editor-actions">
        <Button type="submit" size="sm" disabled={disabled}>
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
