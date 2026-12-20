import type { ReactNode } from "react";
import type { Minutes, Reviewed, Source } from "@/lib/meeting-api";
import { moduleState, type SourceTarget } from "@/lib/meeting-workflow";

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

function Review({ value }: { value: Reviewed }) {
  return value.needs_review ? (
    <p>
      Cần rà soát{" "}
      {value.review_reasons
        .map((reason) => reviewReasons[reason] ?? "Cần xác nhận thêm")
        .join(", ")}
    </p>
  ) : null;
}

function Module({
  title,
  items,
  children,
}: {
  title: string;
  items?: readonly unknown[] | null;
  children: ReactNode;
}) {
  const state = moduleState(items === undefined ? [children] : items);
  if (state === "unrequested") return null;
  return (
    <section>
      <h3>{title}</h3>
      {state === "empty" ? <p>Không có mục nào.</p> : children}
    </section>
  );
}

export function MinutesViewer({
  minutes,
  latest,
  available,
  navigate,
}: {
  minutes: Minutes;
  latest?: string;
  available: boolean;
  navigate: (target: SourceTarget) => void;
}) {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  function references(source: Source) {
    if (!source.source_segment_ids.length) return null;
    return (
      <div className="workspace-references">
        {source.source_segment_ids.map((segmentId) => (
          <button
            key={segmentId}
            type="button"
            disabled={!available}
            onClick={() =>
              navigate({
                meetingId: minutes.meeting_id,
                revisionId: minutes.transcript_revision_id,
                segmentId,
              })
            }
          >
            Nguồn {segmentId}
          </button>
        ))}
      </div>
    );
  }
  return (
    <>
      <p>
        Phiên bản nguồn <code>{minutes.transcript_revision_id}</code>
      </p>
      {latest && latest !== minutes.transcript_revision_id && (
        <p>Biên bản được tạo từ phiên bản bản chép lời trước đó.</p>
      )}
      {meeting_summary && (
        <Module title="Tóm tắt cuộc họp">
          <p>{meeting_summary.overview}</p>
          <Review value={meeting_summary} />
          {references(meeting_summary)}
          {meeting_summary.key_topics.map((topic, index) => (
            <section key={index}>
              <h4>{topic.topic}</h4>
              <p>{topic.brief_discussion}</p>
              <Review value={topic} />
              {references(topic)}
            </section>
          ))}
        </Module>
      )}
      {
        <Module title="Công việc" items={action_items}>
          {action_items?.map((item) => (
            <section key={item.id}>
              <h4>
                {item.id} · {item.task}
              </h4>
              <p>Phụ trách: {item.owner ?? "Chưa xác định"}</p>
              <p>
                Hạn:{" "}
                {item.due_date ??
                  (item.due_date_resolution?.status === "date_range"
                    ? `${item.due_date_resolution.start_date} – ${item.due_date_resolution.end_date} (cần xác nhận)`
                    : item.raw_due_expression
                      ? "Chưa xác định"
                      : "Chưa nêu")}
              </p>
              {item.raw_due_expression && (
                <p>Thời hạn trong bản ghi: {item.raw_due_expression}</p>
              )}
              {item.priority && <p>Mức ưu tiên: {priority[item.priority]}</p>}
              {item.context && <p>{item.context}</p>}
              <p>Mốc nguồn {item.source_timestamp}</p>
              <Review value={item} />
              {references(item)}
              {item.due_date_resolution && (
                <div>Nguồn thời hạn {references(item.due_date_resolution)}</div>
              )}
            </section>
          ))}
        </Module>
      }
      {
        <Module title="Quyết định" items={decision_log}>
          {decision_log?.map((item) => (
            <section key={item.id}>
              <h4>
                {item.id} · {item.decision}
              </h4>
              {item.rationale && <p>{item.rationale}</p>}
              {item.alternatives_considered && (
                <p>Phương án đã cân nhắc: {item.alternatives_considered}</p>
              )}
              <p>Mốc nguồn {item.source_timestamp}</p>
              <Review value={item} />
              {references(item)}
            </section>
          ))}
        </Module>
      }
      {
        <Module title="Vấn đề còn mở" items={open_issues}>
          {open_issues?.map((item) => (
            <section key={item.id}>
              <h4>
                {item.id} · {item.issue_or_question}
              </h4>
              <p>Người nêu: {item.raised_by ?? "Chưa xác định"}</p>
              {item.blocker_severity && (
                <p>Mức độ ảnh hưởng: {priority[item.blocker_severity]}</p>
              )}
              <p>Mốc nguồn {item.source_timestamp}</p>
              <Review value={item} />
              {references(item)}
            </section>
          ))}
        </Module>
      }
    </>
  );
}
