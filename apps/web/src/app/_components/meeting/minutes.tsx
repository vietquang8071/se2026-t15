import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  matchLabels,
  resolveMinutesMatch,
  type MatchTarget,
} from "@/lib/meeting-search";
import type { Minutes, Reviewed, Source } from "@/lib/meeting-api";
import {
  formatClock,
  moduleState,
  type SourceTarget,
} from "@/lib/meeting-workflow";
import Icon from "../icon";
import { Button } from "../ui";

const reviewReasons: Record<string, string> = {
  owner_unconfirmed: "Chưa xác nhận người phụ trách",
  date_range_needs_confirmation: "Cần xác nhận khoảng ngày",
  temporal_unresolved: "Chưa xác định thời hạn",
  evidence_unverified: "Chưa xác minh được dẫn nguồn",
  conflicting_statements: "Các phát biểu mâu thuẫn",
  speaker_unmapped: "Chưa xác định người nói",
  claim_uncertain: "Nội dung còn chưa chắc chắn",
};
const priority: Record<string, string> = {
  High: "Cao",
  Medium: "Trung bình",
  Low: "Thấp",
};

type MinutesTab =
  "all" | "summary" | "action_items" | "decision_log" | "open_issues";

type ModuleTone = "summary" | "actions" | "decisions" | "issues";

function priorityClass(level?: string | null) {
  if (level === "High") return " is-high";
  if (level === "Medium") return " is-medium";
  return "";
}

function Review({ value }: { value: Reviewed }) {
  return value.needs_review ? (
    <p className="studio-review-pill">
      <Icon name="alert" size={12} />
      <span>
        Cần rà soát{" "}
        {value.review_reasons
          .map((reason) => reviewReasons[reason] ?? "Cần xác nhận thêm")
          .join(", ")}
      </span>
    </p>
  ) : null;
}

function Module({
  number,
  tone,
  title,
  items,
  children,
  selected,
  forceExpanded,
}: {
  number: string;
  tone: ModuleTone;
  title: string;
  selected?: boolean;
  forceExpanded?: boolean;
  items?: readonly unknown[] | null;
  children: ReactNode;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const state = moduleState(items === undefined ? [children] : items);
  if (state === "unrequested") return null;
  const isCollapsed = collapsed && !selected && !forceExpanded;
  return (
    <section
      className={`studio-module-card is-${tone}${isCollapsed ? " is-collapsed" : ""}`}
      aria-current={selected ? "true" : undefined}
      tabIndex={selected ? -1 : undefined}
    >
      <div className="studio-module-header">
        <span className="studio-module-badge">{number}</span>
        <h3>{title}</h3>
        {Array.isArray(items) && (
          <span className="studio-module-count">{items.length}</span>
        )}
        <button
          type="button"
          className="studio-module-toggle"
          aria-expanded={!isCollapsed}
          aria-label={isCollapsed ? `Mở rộng ${title}` : `Thu gọn ${title}`}
          title={isCollapsed ? "Mở rộng" : "Thu gọn"}
          onClick={() => setCollapsed((value) => !value)}
        >
          <Icon name="chevron-right" size={14} />
        </button>
      </div>
      {!isCollapsed &&
        (state === "empty" ? (
          <p className="studio-module-empty">Không có mục nào.</p>
        ) : (
          <div className="studio-module-body">{children}</div>
        ))}
    </section>
  );
}

export function MinutesViewer({
  minutes,
  latest,
  available,
  navigate,
  match,
  onReextract,
  reextracting,
  transcriptDirty,
}: {
  minutes: Minutes;
  match?: Exclude<MatchTarget, { source: "transcript" }>;
  latest?: string;
  available: boolean;
  navigate: (target: SourceTarget) => void;
  onReextract?: (revisionId: string) => void;
  reextracting?: boolean;
  transcriptDirty?: boolean;
}) {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  const [selectedTab, setSelectedTab] = useState<MinutesTab>("all");
  const selection = match && resolveMinutesMatch(minutes, match);
  const matchRoot = useRef<HTMLDivElement>(null);
  const selectedModule = selection?.module;
  const selectedItem = selection?.item;
  const activeTab: MinutesTab = selectedModule ? "all" : selectedTab;

  useEffect(() => {
    if (!selectedModule) return;
    const section = matchRoot.current?.querySelector<HTMLElement>(
      '[aria-current="true"]',
    );
    section?.focus();
  }, [selectedModule, selectedItem]);

  function references(source: Source) {
    if (!source.source_segment_ids.length) return null;
    return (
      <div className="workspace-references studio-evidence-strip">
        {source.source_segment_ids.map((segmentId) => (
          <button
            className="studio-evidence-chip"
            key={segmentId}
            type="button"
            disabled={!available || selection?.evidenceUnavailable}
            onClick={() =>
              navigate({
                meetingId: minutes.meeting_id,
                revisionId: minutes.transcript_revision_id,
                segmentId,
              })
            }
          >
            <Icon name="play" size={9} /> Nguồn {segmentId}
          </button>
        ))}
      </div>
    );
  }

  const outdated = Boolean(latest && latest !== minutes.transcript_revision_id);
  const tabs: Array<{ id: MinutesTab; label: string; count?: number }> = [
    { id: "all", label: "Tất cả" },
    ...(meeting_summary
      ? [
          {
            id: "summary" as const,
            label: "Tóm tắt",
            count: meeting_summary.key_topics.length,
          },
        ]
      : []),
    ...(action_items != null
      ? [
          {
            id: "action_items" as const,
            label: "Công việc",
            count: action_items.length,
          },
        ]
      : []),
    ...(decision_log != null
      ? [
          {
            id: "decision_log" as const,
            label: "Quyết định",
            count: decision_log.length,
          },
        ]
      : []),
    ...(open_issues != null
      ? [
          {
            id: "open_issues" as const,
            label: "Vấn đề mở",
            count: open_issues.length,
          },
        ]
      : []),
  ];

  const showSummary = activeTab === "all" || activeTab === "summary";
  const showActions = activeTab === "all" || activeTab === "action_items";
  const showDecisions = activeTab === "all" || activeTab === "decision_log";
  const showIssues = activeTab === "all" || activeTab === "open_issues";

  return (
    <div ref={matchRoot} className="workspace-minutes-content">
      {selection?.stale && (
        <p className="studio-status-banner is-warning" role="status">
          Kết quả đã thay đổi.{" "}
          {selectedModule
            ? "Đang hiển thị mục biên bản hiện có."
            : "Đang hiển thị biên bản hiện có."}
        </p>
      )}
      {selection?.evidenceUnavailable && (
        <p className="studio-status-banner is-warning" role="status">
          Dẫn nguồn của kết quả tìm kiếm không còn khả dụng.
        </p>
      )}
      {outdated && (
        <div className="studio-reextract-banner">
          <div className="studio-reextract-copy">
            <p>Biên bản được tạo từ phiên bản bản chép lời trước đó.</p>
            <span>
              Tạo lại biên bản để cập nhật tên người nói và nội dung bản chép
              lời mới nhất.
            </span>
          </div>
          {available && onReextract && latest && (
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={reextracting || transcriptDirty}
              onClick={() => onReextract(latest)}
            >
              <Icon name="sparkle" size={14} />
              {reextracting
                ? "Đang gửi yêu cầu…"
                : "Tạo lại biên bản theo phiên bản mới"}
            </Button>
          )}
          {transcriptDirty && (
            <p className="studio-status-banner is-warning" role="status">
              Bạn có thay đổi bản chép lời chưa lưu. Hãy lưu phiên bản hoặc hủy
              chỉnh sửa trước khi tạo lại biên bản.
            </p>
          )}
        </div>
      )}
      {tabs.length > 2 && (
        <div
          className="studio-minutes-tabs"
          role="tablist"
          aria-label="Lọc mục biên bản"
        >
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              className={`studio-minutes-tab${activeTab === tab.id ? " is-active" : ""}`}
              onClick={() => setSelectedTab(tab.id)}
            >
              <span>{tab.label}</span>
              {typeof tab.count === "number" && (
                <span className="studio-tab-count">{tab.count}</span>
              )}
            </button>
          ))}
        </div>
      )}
      {showSummary && meeting_summary && (
        <Module
          number="01"
          tone="summary"
          title={matchLabels.summary}
          selected={selectedModule === "summary"}
        >
          <div className="studio-overview-callout">
            <span className="studio-overview-label">Tổng quan cuộc họp</span>
            <p className="studio-overview-text">{meeting_summary.overview}</p>
            <Review value={meeting_summary} />
            {references(meeting_summary)}
          </div>
          {meeting_summary.key_topics.length > 0 && (
            <div className="studio-artifact-list">
              {meeting_summary.key_topics.map((topic, index) => (
                <section
                  className="studio-artifact-row studio-topic-row"
                  key={topic.id ?? index}
                >
                  <h4>
                    <span className="studio-topic-index" aria-hidden="true">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span>{topic.topic}</span>
                  </h4>
                  <p className="studio-artifact-body">
                    {topic.brief_discussion}
                  </p>
                  {topic.origin === "manual" && (
                    <span className="studio-meta-pill">Người dùng thêm</span>
                  )}
                  <Review value={topic} />
                  {references(topic)}
                </section>
              ))}
            </div>
          )}
        </Module>
      )}
      {showActions && (
        <Module
          number="02"
          tone="actions"
          title={matchLabels.action_items}
          items={action_items}
          selected={selectedModule === "action_items" && !selectedItem}
          forceExpanded={selectedModule === "action_items"}
        >
          <div className="studio-artifact-list">
            {action_items?.map((item) => (
              <section
                className="studio-artifact-row studio-action-row"
                key={item.id}
                aria-current={
                  selectedModule === "action_items" && selectedItem === item.id
                    ? "true"
                    : undefined
                }
                tabIndex={
                  selectedModule === "action_items" && selectedItem === item.id
                    ? -1
                    : undefined
                }
              >
                <h4>
                  <span className="studio-item-id is-action">
                    {item.origin === "manual" ? item.id.slice(0, 10) : item.id}
                  </span>
                  {" · "}
                  {item.task}
                </h4>
                <div className="studio-artifact-meta">
                  <span
                    className={`studio-meta-pill${item.owner ? " is-owner" : ""}`}
                  >
                    <Icon name="users" size={12} /> Phụ trách:{" "}
                    <strong>{item.owner ?? "Chưa xác định"}</strong>
                  </span>
                  <span
                    className={`studio-meta-pill${item.due_date ? " is-due" : ""}`}
                  >
                    <Icon name="calendar" size={12} />{" "}
                    {item.due_date_source === "manual"
                      ? "Hạn (đã chỉnh sửa): "
                      : "Hạn: "}
                    <strong>
                      {item.due_date ??
                        (item.due_date_source === "manual"
                          ? "Chưa nêu"
                          : item.due_date_resolution?.status === "date_range"
                            ? `${item.due_date_resolution.start_date} – ${item.due_date_resolution.end_date} (cần xác nhận)`
                            : item.raw_due_expression
                              ? "Chưa xác định"
                              : "Chưa nêu")}
                    </strong>
                  </span>
                  {item.priority && (
                    <span
                      className={`studio-meta-pill${priorityClass(item.priority)}`}
                    >
                      Mức ưu tiên: {priority[item.priority]}
                    </span>
                  )}
                  <span className="studio-time-pill">
                    {item.origin === "manual"
                      ? "Người dùng thêm"
                      : item.source_timestamp &&
                        `Mốc nguồn ${formatClock(item.source_timestamp)}`}
                  </span>
                </div>
                {item.raw_due_expression && (
                  <p className="studio-artifact-note">
                    {item.due_date_source === "manual"
                      ? `Thời hạn AI trích xuất từ bản ghi: ${item.raw_due_expression}${item.due_date_resolution?.resolved_date ? ` (${item.due_date_resolution.resolved_date})` : ""}`
                      : `Thời hạn trong bản ghi: ${item.raw_due_expression}`}
                  </p>
                )}
                {item.context && (
                  <p className="studio-artifact-body">{item.context}</p>
                )}
                <Review value={item} />
                {references(item)}
                {item.due_date_resolution && (
                  <div className="studio-sub-references">
                    <span className="studio-card-caption">Nguồn thời hạn:</span>
                    {references(item.due_date_resolution)}
                  </div>
                )}
              </section>
            ))}
          </div>
        </Module>
      )}
      {showDecisions && (
        <Module
          number="03"
          tone="decisions"
          title={matchLabels.decision_log}
          items={decision_log}
          selected={selectedModule === "decision_log" && !selectedItem}
          forceExpanded={selectedModule === "decision_log"}
        >
          <div className="studio-artifact-list">
            {decision_log?.map((item) => (
              <section
                className="studio-artifact-row studio-decision-row"
                key={item.id}
                aria-current={
                  selectedModule === "decision_log" && selectedItem === item.id
                    ? "true"
                    : undefined
                }
                tabIndex={
                  selectedModule === "decision_log" && selectedItem === item.id
                    ? -1
                    : undefined
                }
              >
                <h4>
                  <span className="studio-decision-icon" aria-hidden="true">
                    <Icon name="check" size={12} />
                  </span>
                  <span className="studio-item-id is-decision">
                    {item.origin === "manual" ? item.id.slice(0, 10) : item.id}
                  </span>
                  {" · "}
                  {item.decision}
                </h4>
                {item.rationale && (
                  <p className="studio-artifact-body">{item.rationale}</p>
                )}
                {item.alternatives_considered && (
                  <p className="studio-artifact-note">
                    Phương án đã cân nhắc: {item.alternatives_considered}
                  </p>
                )}
                <div className="studio-artifact-meta">
                  <span className="studio-time-pill">
                    {item.origin === "manual"
                      ? "Người dùng thêm"
                      : item.source_timestamp &&
                        `Mốc nguồn ${formatClock(item.source_timestamp)}`}
                  </span>
                </div>
                <Review value={item} />
                {references(item)}
              </section>
            ))}
          </div>
        </Module>
      )}
      {showIssues && (
        <Module
          number="04"
          tone="issues"
          title={matchLabels.open_issues}
          items={open_issues}
          selected={selectedModule === "open_issues" && !selectedItem}
          forceExpanded={selectedModule === "open_issues"}
        >
          <div className="studio-artifact-list">
            {open_issues?.map((item) => (
              <section
                className={`studio-artifact-row studio-issue-row${item.blocker_severity === "High" ? " is-high" : ""}`}
                key={item.id}
                aria-current={
                  selectedModule === "open_issues" && selectedItem === item.id
                    ? "true"
                    : undefined
                }
                tabIndex={
                  selectedModule === "open_issues" && selectedItem === item.id
                    ? -1
                    : undefined
                }
              >
                <h4>
                  <span className="studio-item-id is-issue">
                    {item.origin === "manual" ? item.id.slice(0, 10) : item.id}
                  </span>
                  {" · "}
                  {item.issue_or_question}
                </h4>
                <div className="studio-artifact-meta">
                  <span className="studio-meta-pill">
                    <Icon name="users" size={12} /> Người nêu:{" "}
                    <strong>{item.raised_by ?? "Chưa xác định"}</strong>
                  </span>
                  {item.blocker_severity && (
                    <span
                      className={`studio-meta-pill${priorityClass(item.blocker_severity)}`}
                    >
                      Mức độ ảnh hưởng: {priority[item.blocker_severity]}
                    </span>
                  )}
                  <span className="studio-time-pill">
                    {item.origin === "manual"
                      ? "Người dùng thêm"
                      : item.source_timestamp &&
                        `Mốc nguồn ${formatClock(item.source_timestamp)}`}
                  </span>
                </div>
                <Review value={item} />
                {references(item)}
              </section>
            ))}
          </div>
        </Module>
      )}
    </div>
  );
}
