import { useEffect, useRef, type ReactNode } from "react";
import {
  matchLabels,
  resolveMinutesMatch,
  type MatchTarget,
} from "@/lib/meeting-search";
import type { Minutes, Reviewed, Source } from "@/lib/meeting-api";
import { moduleState, type SourceTarget } from "@/lib/meeting-workflow";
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

function priorityClass(level?: string | null) {
  if (level === "High") return " is-high";
  if (level === "Medium") return " is-medium";
  return "";
}

function Review({ value }: { value: Reviewed }) {
  return value.needs_review ? (
    <p className="studio-review-pill">
      <Icon name="alert" size={13} />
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
  title,
  items,
  children,
  selected,
}: {
  title: string;
  selected?: boolean;
  items?: readonly unknown[] | null;
  children: ReactNode;
}) {
  const state = moduleState(items === undefined ? [children] : items);
  if (state === "unrequested") return null;
  return (
    <section
      className="studio-module-card"
      aria-current={selected ? "true" : undefined}
      tabIndex={selected ? -1 : undefined}
    >
      <h3>
        <span>{title}</span>
        {Array.isArray(items) && (
          <span className="studio-module-count">{items.length}</span>
        )}
      </h3>
      {state === "empty" ? (
        <p className="studio-card-caption">Không có mục nào.</p>
      ) : (
        children
      )}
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
}: {
  minutes: Minutes;
  match?: Exclude<MatchTarget, { source: "transcript" }>;
  latest?: string;
  available: boolean;
  navigate: (target: SourceTarget) => void;
  onReextract?: (revisionId: string) => void;
  reextracting?: boolean;
}) {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  const selection = match && resolveMinutesMatch(minutes, match);
  const matchRoot = useRef<HTMLDivElement>(null);
  const selectedModule = selection?.module;
  const selectedItem = selection?.item;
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
      <div className="workspace-references">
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
      <p className="studio-revision-meta">
        <span>Phiên bản nguồn</span>
        <code>{minutes.transcript_revision_id}</code>
      </p>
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
              disabled={reextracting}
              onClick={() => onReextract(latest)}
            >
              <Icon name="sparkle" size={14} />
              {reextracting
                ? "Đang gửi yêu cầu…"
                : "Tạo lại biên bản theo phiên bản mới"}
            </Button>
          )}
        </div>
      )}
      {meeting_summary && (
        <Module
          title={matchLabels.summary}
          selected={selectedModule === "summary"}
        >
          <p className="studio-overview-text">{meeting_summary.overview}</p>
          <Review value={meeting_summary} />
          {references(meeting_summary)}
          {meeting_summary.key_topics.map((topic, index) => (
            <section className="studio-artifact-card" key={index}>
              <h4>{topic.topic}</h4>
              <p>{topic.brief_discussion}</p>
              <Review value={topic} />
              {references(topic)}
            </section>
          ))}
        </Module>
      )}
      <Module
        title={matchLabels.action_items}
        items={action_items}
        selected={selectedModule === "action_items" && !selectedItem}
      >
        {action_items?.map((item) => (
          <section
            className="studio-artifact-card"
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
              {item.id} · {item.task}
            </h4>
            <div className="studio-artifact-meta">
              <span className="studio-meta-pill">
                <Icon name="users" size={12} /> Phụ trách:{" "}
                {item.owner ?? "Chưa xác định"}
              </span>
              <span className="studio-meta-pill">
                <Icon name="calendar" size={12} /> Hạn:{" "}
                {item.due_date ??
                  (item.due_date_resolution?.status === "date_range"
                    ? `${item.due_date_resolution.start_date} – ${item.due_date_resolution.end_date} (cần xác nhận)`
                    : item.raw_due_expression
                      ? "Chưa xác định"
                      : "Chưa nêu")}
              </span>
              {item.priority && (
                <span
                  className={`studio-meta-pill${priorityClass(item.priority)}`}
                >
                  Mức ưu tiên: {priority[item.priority]}
                </span>
              )}
              <span className="studio-time-pill">
                Mốc nguồn {item.source_timestamp}
              </span>
            </div>
            {item.raw_due_expression && (
              <p>Thời hạn trong bản ghi: {item.raw_due_expression}</p>
            )}
            {item.context && <p>{item.context}</p>}
            <Review value={item} />
            {references(item)}
            {item.due_date_resolution && (
              <div>
                <p className="studio-card-caption">Nguồn thời hạn</p>
                {references(item.due_date_resolution)}
              </div>
            )}
          </section>
        ))}
      </Module>
      <Module
        title={matchLabels.decision_log}
        items={decision_log}
        selected={selectedModule === "decision_log" && !selectedItem}
      >
        {decision_log?.map((item) => (
          <section
            className="studio-artifact-card"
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
              {item.id} · {item.decision}
            </h4>
            {item.rationale && <p>{item.rationale}</p>}
            {item.alternatives_considered && (
              <p>Phương án đã cân nhắc: {item.alternatives_considered}</p>
            )}
            <div className="studio-artifact-meta">
              <span className="studio-time-pill">
                Mốc nguồn {item.source_timestamp}
              </span>
            </div>
            <Review value={item} />
            {references(item)}
          </section>
        ))}
      </Module>
      <Module
        title={matchLabels.open_issues}
        items={open_issues}
        selected={selectedModule === "open_issues" && !selectedItem}
      >
        {open_issues?.map((item) => (
          <section
            className="studio-artifact-card"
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
              {item.id} · {item.issue_or_question}
            </h4>
            <div className="studio-artifact-meta">
              <span className="studio-meta-pill">
                <Icon name="users" size={12} /> Người nêu:{" "}
                {item.raised_by ?? "Chưa xác định"}
              </span>
              {item.blocker_severity && (
                <span
                  className={`studio-meta-pill${priorityClass(item.blocker_severity)}`}
                >
                  Mức độ ảnh hưởng: {priority[item.blocker_severity]}
                </span>
              )}
              <span className="studio-time-pill">
                Mốc nguồn {item.source_timestamp}
              </span>
            </div>
            <Review value={item} />
            {references(item)}
          </section>
        ))}
      </Module>
    </div>
  );
}
