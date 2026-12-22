import {
  requireObject,
  unexpectedFields,
  validationError,
  type FieldError,
} from "../http/app-error.js";
import type { validateExtractionResponse } from "./llm-response.js";

type ValidatedResponse = ReturnType<typeof validateExtractionResponse>;
type Modules = ValidatedResponse["modules"];
type Summary = NonNullable<Modules["meeting_summary"]>;
type StoredRows<K extends "action_items" | "decision_log" | "open_issues"> =
  Array<
    Omit<NonNullable<Modules[K]>[number], "source_timestamp"> & {
      source_timestamp?: string;
      origin?: "manual";
    }
  > | null;

export type StoredMinutes = Omit<ValidatedResponse, "modules"> & {
  modules: {
    meeting_summary:
      | (Omit<Summary, "key_topics"> & {
          key_topics: Array<
            Summary["key_topics"][number] & { id?: string; origin?: "manual" }
          >;
        })
      | null;
    action_items: StoredRows<"action_items">;
    decision_log: StoredRows<"decision_log">;
    open_issues: StoredRows<"open_issues">;
    follow_up_items: null;
    timeline_events: null;
  };
};

type Priority = "High" | "Medium" | "Low";

const PRIORITIES = new Set<Priority>(["High", "Medium", "Low"]);
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

export interface MinutesEditInput {
  base_minutes_id: string;
  base_version: number;
  meeting_summary?: {
    overview?: string;
    key_topics?: Array<{
      op?: "create" | "delete";
      id?: string;
      index?: number;
      topic?: string;
      brief_discussion?: string;
    }>;
  };
  action_items?: Array<{
    id: string;
    op?: "create" | "delete";
    task?: string;
    owner?: string | null;
    due_date?: string | null;
    priority?: Priority | null;
    context?: string | null;
  }>;
  decision_log?: Array<{
    id: string;
    op?: "create" | "delete";
    decision?: string;
    rationale?: string | null;
    alternatives_considered?: string | null;
  }>;
  open_issues?: Array<{
    id: string;
    op?: "create" | "delete";
    issue_or_question?: string;
    raised_by?: string | null;
    blocker_severity?: Priority | null;
  }>;
}

function isValidIsoDate(value: string) {
  const match = ISO_DATE.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 1 || month < 1 || month > 12 || day < 1 || day > 31) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  );
}

function parseRequiredText(
  value: unknown,
  field: string,
  maxLength: number,
  errors: FieldError[],
): string | undefined {
  if (value === undefined) return undefined;
  if (typeof value !== "string") {
    errors.push({ field, message: "Giá trị phải là chuỗi văn bản." });
    return undefined;
  }
  const trimmed = value.trim();
  if (!trimmed || Array.from(trimmed).length > maxLength) {
    errors.push({
      field,
      message: `Nội dung phải từ 1 đến ${maxLength} ký tự.`,
    });
    return undefined;
  }
  return trimmed;
}

function parseNullableText(
  value: unknown,
  field: string,
  maxLength: number,
  errors: FieldError[],
): string | null | undefined {
  if (value === undefined) return undefined;
  if (value === null) return null;
  if (typeof value !== "string") {
    errors.push({ field, message: "Giá trị phải là chuỗi văn bản hoặc null." });
    return undefined;
  }
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (Array.from(trimmed).length > maxLength) {
    errors.push({
      field,
      message: `Nội dung tối đa ${maxLength} ký tự.`,
    });
    return undefined;
  }
  return trimmed;
}

function parsePriority(
  value: unknown,
  field: string,
  errors: FieldError[],
): Priority | null | undefined {
  if (value === undefined) return undefined;
  if (value === null || value === "") return null;
  if (typeof value === "string" && PRIORITIES.has(value as Priority)) {
    return value as Priority;
  }
  errors.push({
    field,
    message: "Mức độ phải là High, Medium, Low hoặc để trống.",
  });
  return undefined;
}

function parseDueDate(
  value: unknown,
  field: string,
  errors: FieldError[],
): string | null | undefined {
  if (value === undefined) return undefined;
  if (value === null) return null;
  if (typeof value !== "string") {
    errors.push({
      field,
      message: "Ngày hạn phải có định dạng YYYY-MM-DD hoặc để trống.",
    });
    return undefined;
  }
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (!isValidIsoDate(trimmed)) {
    errors.push({
      field,
      message: "Ngày hạn không hợp lệ (định dạng YYYY-MM-DD).",
    });
    return undefined;
  }
  return trimmed;
}

const manualId =
  /^M-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function operation(
  item: Record<string, unknown>,
  field: string,
  required: string[],
  errors: FieldError[],
) {
  const op = item.op;
  if (op === "create") {
    if (
      typeof item.id !== "string" ||
      !manualId.test(item.id) ||
      required.some((key) => item[key] === undefined)
    ) {
      errors.push({
        field,
        message: "Thiếu nội dung hoặc mã mục mới không hợp lệ.",
      });
    }
  } else if (op === "delete") {
    if (Object.keys(item).length !== 2)
      errors.push({
        field,
        message: "Không thể vừa sửa vừa xóa cùng một mục.",
      });
  } else if (op !== undefined) {
    errors.push({ field, message: "Thao tác không hợp lệ." });
    return {};
  }
  return op === undefined ? {} : { op: op as "create" | "delete" };
}

export function parseMinutesEditInput(body: unknown): MinutesEditInput {
  const data = requireObject(body);
  const errors: FieldError[] = unexpectedFields(data, [
    "base_minutes_id",
    "base_version",
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
  ]);
  const baseMinutesId = parseRequiredText(
    data.base_minutes_id,
    "base_minutes_id",
    128,
    errors,
  );
  if (data.base_minutes_id === undefined) {
    errors.push({
      field: "base_minutes_id",
      message: "Thiếu mã phiên bản biên bản gốc (base_minutes_id).",
    });
  }
  const baseVersion = data.base_version;
  if (
    typeof baseVersion !== "number" ||
    !Number.isInteger(baseVersion) ||
    baseVersion < 0
  ) {
    errors.push({
      field: "base_version",
      message: "Phiên bản chỉnh sửa gốc (base_version) phải là số nguyên >= 0.",
    });
  }

  const parsed: MinutesEditInput = {
    base_minutes_id: baseMinutesId ?? "",
    base_version: typeof baseVersion === "number" ? baseVersion : -1,
  };

  if (data.meeting_summary !== undefined) {
    const summary = requireObject(data.meeting_summary);
    errors.push(
      ...unexpectedFields(summary, ["overview", "key_topics"]).map((item) => ({
        ...item,
        field: `meeting_summary.${item.field}`,
      })),
    );
    const overview = parseRequiredText(
      summary.overview,
      "meeting_summary.overview",
      4000,
      errors,
    );
    let key_topics: NonNullable<
      MinutesEditInput["meeting_summary"]
    >["key_topics"];
    if (summary.key_topics !== undefined) {
      if (!Array.isArray(summary.key_topics)) {
        errors.push({
          field: "meeting_summary.key_topics",
          message: "Danh sách chủ đề không hợp lệ.",
        });
      } else {
        key_topics = summary.key_topics.map((raw, i) => {
          const item = requireObject(raw);
          const prefix = `meeting_summary.key_topics[${i}]`;
          errors.push(
            ...unexpectedFields(item, [
              "op",
              "id",
              "index",
              "topic",
              "brief_discussion",
            ]).map((e) => ({ ...e, field: `${prefix}.${e.field}` })),
          );
          if (
            item.op === "create"
              ? item.index !== undefined
              : item.id !== undefined ||
                typeof item.index !== "number" ||
                !Number.isInteger(item.index) ||
                item.index < 0
          ) {
            errors.push({
              field: `${prefix}.index`,
              message: "Chỉ số chủ đề không hợp lệ.",
            });
          }
          return {
            ...operation(item, prefix, ["topic", "brief_discussion"], errors),
            ...(item.op === "create"
              ? { id: typeof item.id === "string" ? item.id : "" }
              : { index: typeof item.index === "number" ? item.index : -1 }),
            topic: parseRequiredText(
              item.topic,
              `${prefix}.topic`,
              300,
              errors,
            ),
            brief_discussion: parseRequiredText(
              item.brief_discussion,
              `${prefix}.brief_discussion`,
              2000,
              errors,
            ),
          };
        });
      }
    }
    parsed.meeting_summary = {
      ...(overview !== undefined ? { overview } : {}),
      ...(key_topics !== undefined ? { key_topics } : {}),
    };
  }

  if (data.action_items !== undefined) {
    if (!Array.isArray(data.action_items)) {
      errors.push({
        field: "action_items",
        message: "Danh sách công việc không hợp lệ.",
      });
    } else {
      parsed.action_items = data.action_items.map((raw, i) => {
        const item = requireObject(raw);
        const prefix = `action_items[${i}]`;
        errors.push(
          ...unexpectedFields(item, [
            "op",
            "id",
            "task",
            "owner",
            "due_date",
            "priority",
            "context",
          ]).map((e) => ({ ...e, field: `${prefix}.${e.field}` })),
        );
        const id =
          parseRequiredText(item.id ?? "", `${prefix}.id`, 64, errors) ?? "";
        return {
          id,
          ...operation(item, prefix, ["task"], errors),
          task: parseRequiredText(item.task, `${prefix}.task`, 1000, errors),
          owner: parseNullableText(item.owner, `${prefix}.owner`, 200, errors),
          due_date: parseDueDate(item.due_date, `${prefix}.due_date`, errors),
          priority: parsePriority(item.priority, `${prefix}.priority`, errors),
          context: parseNullableText(
            item.context,
            `${prefix}.context`,
            2000,
            errors,
          ),
        };
      });
    }
  }

  if (data.decision_log !== undefined) {
    if (!Array.isArray(data.decision_log)) {
      errors.push({
        field: "decision_log",
        message: "Danh sách quyết định không hợp lệ.",
      });
    } else {
      parsed.decision_log = data.decision_log.map((raw, i) => {
        const item = requireObject(raw);
        const prefix = `decision_log[${i}]`;
        errors.push(
          ...unexpectedFields(item, [
            "op",
            "id",
            "decision",
            "rationale",
            "alternatives_considered",
          ]).map((e) => ({ ...e, field: `${prefix}.${e.field}` })),
        );
        const id =
          parseRequiredText(item.id ?? "", `${prefix}.id`, 64, errors) ?? "";
        return {
          id,
          ...operation(item, prefix, ["decision"], errors),
          decision: parseRequiredText(
            item.decision,
            `${prefix}.decision`,
            1000,
            errors,
          ),
          rationale: parseNullableText(
            item.rationale,
            `${prefix}.rationale`,
            2000,
            errors,
          ),
          alternatives_considered: parseNullableText(
            item.alternatives_considered,
            `${prefix}.alternatives_considered`,
            2000,
            errors,
          ),
        };
      });
    }
  }

  if (data.open_issues !== undefined) {
    if (!Array.isArray(data.open_issues)) {
      errors.push({
        field: "open_issues",
        message: "Danh sách vấn đề còn mở không hợp lệ.",
      });
    } else {
      parsed.open_issues = data.open_issues.map((raw, i) => {
        const item = requireObject(raw);
        const prefix = `open_issues[${i}]`;
        errors.push(
          ...unexpectedFields(item, [
            "op",
            "id",
            "issue_or_question",
            "raised_by",
            "blocker_severity",
          ]).map((e) => ({ ...e, field: `${prefix}.${e.field}` })),
        );
        const id =
          parseRequiredText(item.id ?? "", `${prefix}.id`, 64, errors) ?? "";
        return {
          id,
          ...operation(item, prefix, ["issue_or_question"], errors),
          issue_or_question: parseRequiredText(
            item.issue_or_question,
            `${prefix}.issue_or_question`,
            1000,
            errors,
          ),
          raised_by: parseNullableText(
            item.raised_by,
            `${prefix}.raised_by`,
            200,
            errors,
          ),
          blocker_severity: parsePriority(
            item.blocker_severity,
            `${prefix}.blocker_severity`,
            errors,
          ),
        };
      });
    }
  }

  if (
    parsed.meeting_summary === undefined &&
    parsed.action_items === undefined &&
    parsed.decision_log === undefined &&
    parsed.open_issues === undefined
  ) {
    errors.push({
      field: "body",
      message: "Cần ít nhất một mục biên bản để cập nhật.",
    });
  }

  if (errors.length) throw validationError(errors);
  return parsed;
}

export function applyMinutesEdit(
  current: StoredMinutes,
  edit: MinutesEditInput,
): StoredMinutes {
  const next = structuredClone(current);
  const {
    meeting_summary: summary,
    action_items,
    decision_log,
    open_issues,
  } = next.modules;
  const ids = new Set(
    [
      ...(action_items ?? []),
      ...(decision_log ?? []),
      ...(open_issues ?? []),
      ...(summary?.key_topics ?? []),
    ].map((row) => row.id),
  );

  function invalid(field: string): never {
    throw validationError([
      {
        field,
        message: "Mục không tồn tại, bị trùng hoặc không thuộc biên bản.",
      },
    ]);
  }

  function applyRows<
    T extends { id?: string },
    P extends { id?: string; index?: number; op?: "create" | "delete" },
  >(
    field: string,
    rows: T[] | null,
    patches: P[] | undefined,
    create: (patch: P) => T,
    update: (target: T, patch: P) => void,
  ) {
    if (!patches) return;
    if (!rows) invalid(field);
    const byId = new Map(rows.map((row) => [row.id, row]));
    const touched = new Set<T>();
    const deleted = new Set<T>();
    const additions: T[] = [];
    for (const patch of patches) {
      if (patch.op === "create") {
        if (!patch.id || ids.has(patch.id)) invalid(field);
        ids.add(patch.id);
        additions.push(create(patch));
        continue;
      }
      const target =
        patch.index === undefined ? byId.get(patch.id) : rows[patch.index];
      if (!target || touched.has(target)) invalid(field);
      touched.add(target);
      if (patch.op === "delete") deleted.add(target);
      else update(target, patch);
    }
    if (deleted.size) {
      // Freeze legacy topic identities before compacting the original indices.
      rows.forEach((row, i) => (row.id ??= `topic-${i}`));
      rows.splice(0, rows.length, ...rows.filter((row) => !deleted.has(row)));
    }
    rows.push(...additions);
  }

  function manual(id: string) {
    return {
      id,
      origin: "manual" as const,
      source_segment_ids: [],
      needs_review: false,
      review_reasons: [],
    };
  }
  if (edit.meeting_summary) {
    if (!summary) invalid("meeting_summary");
    summary.overview = edit.meeting_summary.overview ?? summary.overview;
    applyRows(
      "meeting_summary.key_topics",
      summary.key_topics,
      edit.meeting_summary.key_topics,
      (p) => ({
        ...manual(p.id!),
        topic: p.topic!,
        brief_discussion: p.brief_discussion!,
      }),
      (row, p) => {
        row.topic = p.topic ?? row.topic;
        row.brief_discussion = p.brief_discussion ?? row.brief_discussion;
      },
    );
  }
  applyRows(
    "action_items",
    action_items,
    edit.action_items,
    (p) => ({
      ...manual(p.id),
      task: p.task!,
      owner: p.owner ?? null,
      due_date: p.due_date ?? null,
      ...(p.due_date ? { due_date_source: "manual" as const } : {}),
      raw_due_expression: null,
      due_date_resolution: null,
      priority: p.priority ?? null,
      context: p.context ?? null,
    }),
    (target, patch) => {
      if (patch.task !== undefined) target.task = patch.task;
      if (patch.owner !== undefined && patch.owner !== target.owner) {
        target.owner = patch.owner;
        if (patch.owner) {
          target.review_reasons = target.review_reasons.filter(
            (reason) =>
              reason !== "owner_unconfirmed" && reason !== "speaker_unmapped",
          );
        }
      }
      if (patch.due_date !== undefined && patch.due_date !== target.due_date) {
        target.due_date = patch.due_date;
        const resolution = target.due_date_resolution;
        const aiResolved = resolution?.resolved_date ?? null;
        if (patch.due_date === aiResolved) {
          delete target.due_date_source;
          if (resolution?.needs_review) {
            const reason =
              resolution.status === "date_range"
                ? "date_range_needs_confirmation"
                : "temporal_unresolved";
            if (!target.review_reasons.includes(reason))
              target.review_reasons.push(reason);
          }
        } else {
          target.due_date_source = "manual";
        }
        // Without a resolution, temporal_unresolved is the only record of rejected evidence.
        if (patch.due_date && resolution) {
          target.review_reasons = target.review_reasons.filter(
            (reason) =>
              reason !== "temporal_unresolved" &&
              reason !== "date_range_needs_confirmation",
          );
        }
      }
      if (patch.priority !== undefined) target.priority = patch.priority;
      if (patch.context !== undefined) target.context = patch.context;
      target.needs_review = target.review_reasons.length > 0;
    },
  );
  applyRows(
    "decision_log",
    decision_log,
    edit.decision_log,
    (p) => ({
      ...manual(p.id),
      decision: p.decision!,
      rationale: p.rationale ?? null,
      alternatives_considered: p.alternatives_considered ?? null,
    }),
    (target, patch) => {
      if (patch.decision !== undefined) target.decision = patch.decision;
      if (patch.rationale !== undefined) target.rationale = patch.rationale;
      if (patch.alternatives_considered !== undefined)
        target.alternatives_considered = patch.alternatives_considered;
    },
  );
  applyRows(
    "open_issues",
    open_issues,
    edit.open_issues,
    (p) => ({
      ...manual(p.id),
      issue_or_question: p.issue_or_question!,
      raised_by: p.raised_by ?? null,
      blocker_severity: p.blocker_severity ?? null,
      status: "Unresolved",
    }),
    (target, patch) => {
      if (patch.issue_or_question !== undefined)
        target.issue_or_question = patch.issue_or_question;
      if (patch.raised_by !== undefined) target.raised_by = patch.raised_by;
      if (patch.blocker_severity !== undefined)
        target.blocker_severity = patch.blocker_severity;
    },
  );
  return next;
}
