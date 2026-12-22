import type { MinutesView } from "../extraction/extraction-execution.service.js";

type Metadata = {
  title: string;
  anchor_date: string;
  participants: string[];
};

type Review = { needs_review: boolean; review_reasons: string[] };
type Source = {
  origin?: "manual";
  source_segment_ids: string[];
  source_timestamp?: string;
};

const reviewReasons: Record<string, string> = {
  owner_unconfirmed: "Chưa xác nhận người phụ trách",
  date_range_needs_confirmation: "Cần xác nhận khoảng ngày",
  temporal_unresolved: "Chưa xác định thời hạn",
  evidence_unverified: "Chưa xác minh được dẫn nguồn",
  conflicting_statements: "Các phát biểu mâu thuẫn",
  speaker_unmapped: "Chưa xác định người nói",
  claim_uncertain: "Nội dung còn chưa chắc chắn",
};
const priorities: Record<string, string> = {
  High: "Cao",
  Medium: "Trung bình",
  Low: "Thấp",
};

const linkLike =
  /:\/\/|(?:javascript|vbscript|data|mailto):|@|[\p{L}\p{N}][.。．｡][\p{L}]/iu;
const entities: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
};

function literal(line: string) {
  return line
    .split(/(\S+)/u)
    .map((token) => {
      if (linkLike.test(token)) {
        // Linkifiers can run after Markdown unescaping. Code spans keep these
        // tokens literal even in viewers with automatic URL detection.
        let width = 1;
        for (const [backticks] of token.matchAll(/`+/g)) {
          width = Math.max(width, backticks.length + 1);
        }
        const fence = "`".repeat(width);
        return `${fence} ${token} ${fence}`;
      }
      return token.replace(
        /[&<>\\`*_{}\[\]()!~|#]/g,
        (character) => entities[character] ?? `\\${character}`,
      );
    })
    .join("")
    .replace(
      /^([-+=]|\d+[.)])/,
      (marker) => `${marker.slice(0, -1)}\\${marker.at(-1)}`,
    )
    .replace(/[ \t]+/g, (spacing: string, offset: number, text: string) =>
      offset === 0 || offset + spacing.length === text.length
        ? Array.from(spacing, (character) =>
            character === " " ? "&#32;" : "&#9;",
          ).join("")
        : spacing,
    );
}

function field(label: string, value: string | null | undefined) {
  if (!value?.trim()) return [];
  const text = value.split(/\r\n|[\n\r\u2028\u2029]/).map(literal);
  // Two spaces indent continuations inside the bullet. Hard breaks preserve
  // lines without letting stored content start a new Markdown block.
  return [`- **${label}:** ${text.join("  \n  ")}`];
}

function review(value: Review) {
  if (!value.needs_review) return [];
  return field(
    "Cần rà soát",
    value.review_reasons
      .map((reason) => reviewReasons[reason] ?? reason)
      .join(", ") || "Có",
  );
}

function provenance(value: Source) {
  if (value.origin === "manual") return field("Nguồn", "Người dùng thêm");
  return [
    ...field("Mốc nguồn", value.source_timestamp),
    ...field("Đoạn nguồn", value.source_segment_ids.join(", ")),
  ];
}

function section<T extends { id: string }>(
  minutes: MinutesView,
  module: keyof MinutesView["modules"],
  title: string,
  items: readonly T[] | null,
  fields: (item: T) => string[],
) {
  if (!minutes.requested_modules.includes(module)) return [];
  return [
    `## ${title}`,
    "",
    ...(items?.length
      ? items.flatMap((item) => [
          `### ${literal(item.id)}`,
          "",
          ...fields(item),
          "",
        ])
      : ["Không có mục nào.", ""]),
  ];
}

export function formatMinutesMarkdown(
  meeting: Metadata,
  minutes: MinutesView,
): string {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  const lines = [
    "# Biên bản cuộc họp",
    "",
    ...field("Tiêu đề", meeting.title),
    ...field("Ngày họp", meeting.anchor_date),
    ...field("Người tham gia", meeting.participants.join(", ") || "Chưa có"),
    ...field("Mã biên bản", minutes.minutes_id),
    ...field("Thời điểm lưu", minutes.persisted_at?.toISOString()),
    ...field("Phiên bản hợp đồng", minutes.contract_version),
    ...field("Phiên bản bản chép lời", minutes.transcript_revision_id),
    "",
  ];
  if (minutes.requested_modules.includes("meeting_summary")) {
    lines.push("## Tóm tắt cuộc họp", "");
    if (meeting_summary) {
      lines.push(
        ...field("Tổng quan", meeting_summary.overview),
        ...review(meeting_summary),
        ...provenance(meeting_summary),
        "",
      );
      if (meeting_summary.key_topics.length) {
        lines.push("### Chủ đề chính", "");
        for (const topic of meeting_summary.key_topics) {
          lines.push(
            ...field("Chủ đề", topic.topic),
            ...field("Thảo luận", topic.brief_discussion),
            ...review(topic),
            ...provenance(topic),
            "",
          );
        }
      }
    } else {
      lines.push("Không có nội dung tóm tắt.", "");
    }
  }

  lines.push(
    ...section(minutes, "action_items", "Công việc", action_items, (item) => {
      const when = item.due_date_resolution;
      const manualDue = item.due_date_source === "manual";
      const aiOriginalDue = manualDue
        ? [
            item.raw_due_expression,
            when?.resolved_date ? `AI phân giải: ${when.resolved_date}` : null,
          ]
            .filter(Boolean)
            .join(" — ")
        : null;
      return [
        ...field("Công việc", item.task),
        ...field("Phụ trách", item.owner ?? "Chưa xác định"),
        ...(manualDue
          ? [
              ...field("Hạn (đã chỉnh sửa)", item.due_date ?? "Chưa nêu"),
              ...field("Thời hạn AI trích xuất từ bản ghi", aiOriginalDue),
            ]
          : [
              ...field(
                "Hạn",
                item.due_date ??
                  (when?.status === "date_range" &&
                  when.start_date &&
                  when.end_date
                    ? `${when.start_date} – ${when.end_date}`
                    : item.raw_due_expression || when
                      ? "Chưa xác định"
                      : "Chưa nêu"),
              ),
              ...field("Thời hạn trong bản ghi", item.raw_due_expression),
            ]),
        ...field("Ngữ cảnh", item.context),
        ...field(
          "Mức ưu tiên",
          item.priority ? priorities[item.priority] : null,
        ),
        ...review(item),
        ...field(
          "Rà soát thời hạn",
          !manualDue && when?.needs_review ? "Cần xác nhận" : null,
        ),
        ...field("Đoạn nguồn thời hạn", when?.source_segment_ids.join(", ")),
        ...provenance(item),
      ];
    }),
    ...section(minutes, "decision_log", "Quyết định", decision_log, (item) => [
      ...field("Quyết định", item.decision),
      ...field("Lý do", item.rationale),
      ...field("Phương án đã cân nhắc", item.alternatives_considered),
      ...review(item),
      ...provenance(item),
    ]),
    ...section(minutes, "open_issues", "Vấn đề còn mở", open_issues, (item) => [
      ...field("Vấn đề", item.issue_or_question),
      ...field("Người nêu", item.raised_by),
      ...field(
        "Mức độ ảnh hưởng",
        item.blocker_severity ? priorities[item.blocker_severity] : null,
      ),
      ...review(item),
      ...provenance(item),
    ]),
  );
  return `${lines.join("\n").trimEnd()}\n`;
}

export function markdownDisposition(title: string): string {
  const slug = Array.from(
    title
      .normalize("NFC")
      .replace(/[^\p{L}\p{M}\p{N}]+/gu, "-")
      .replace(/^-+|-+$/g, ""),
  )
    .slice(0, 80)
    .join("");
  const ascii = slug
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[đĐ]/g, (letter) => (letter === "đ" ? "d" : "D"))
    .replace(/[^a-z0-9-]/gi, "")
    .replace(/^-+|-+$/g, "");
  const filename = (suffix: string) =>
    `bien-ban${suffix ? `-${suffix}` : ""}.md`;
  return `attachment; filename="${filename(ascii)}"; filename*=UTF-8''${encodeURIComponent(filename(slug))}`;
}
