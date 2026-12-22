import type { Minutes, MinutesEditInput } from "./meeting-api.ts";

export type PriorityValue = "" | "High" | "Medium" | "Low";

export type MinutesDraft = {
  overview: string;
  keyTopics: Array<{ id: string; topic: string; brief_discussion: string }>;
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

export function draftFromMinutes(minutes: Minutes): MinutesDraft {
  const { meeting_summary, action_items, decision_log, open_issues } =
    minutes.modules;
  return {
    overview: meeting_summary?.overview ?? "",
    keyTopics:
      meeting_summary?.key_topics.map((topic, index) => ({
        id: topic.id ?? `topic-${index}`,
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

export function manualId() {
  return `M-${crypto.randomUUID()}`;
}

type Row = Record<string, string> & { id: string };

function changes<T extends Row>(base: T[], draft: T[], topics = false) {
  const original = new Map(base.map((row, index) => [row.id, { row, index }]));
  const patches = [];
  for (const item of draft) {
    const before = original.get(item.id);
    original.delete(item.id);
    const fields: Record<string, string | null> = {};
    for (const [key, value] of Object.entries(item)) {
      if (key === "id" || before?.row[key].trim() === value.trim()) continue;
      fields[key] = value.trim() || null;
    }
    if (!before)
      patches.push({ op: "create" as const, id: item.id, ...fields });
    else if (Object.keys(fields).length)
      patches.push({
        ...(topics ? { index: before.index } : { id: item.id }),
        ...fields,
      });
  }
  for (const [id, { index }] of original)
    patches.push({ op: "delete" as const, ...(topics ? { index } : { id }) });
  return patches;
}

export function buildMinutesPatch(
  base: Minutes,
  draft: MinutesDraft,
): MinutesEditInput | null {
  const original = draftFromMinutes(base);
  const patch: MinutesEditInput = {
    base_minutes_id: base.minutes_id,
    base_version: base.edit_version ?? 0,
  };
  if (base.modules.meeting_summary) {
    const overview = draft.overview.trim();
    const topics = changes(original.keyTopics, draft.keyTopics, true);
    if (overview !== original.overview.trim() || topics.length)
      patch.meeting_summary = {
        ...(overview !== original.overview.trim() ? { overview } : {}),
        ...(topics.length ? { key_topics: topics } : {}),
      };
  }
  const actions = changes(original.actionItems, draft.actionItems);
  const decisions = changes(original.decisionLog, draft.decisionLog);
  const issues = changes(original.openIssues, draft.openIssues);
  if (base.modules.action_items && actions.length)
    patch.action_items = actions as MinutesEditInput["action_items"];
  if (base.modules.decision_log && decisions.length)
    patch.decision_log = decisions as MinutesEditInput["decision_log"];
  if (base.modules.open_issues && issues.length)
    patch.open_issues = issues as MinutesEditInput["open_issues"];
  return Object.keys(patch).length > 2 ? patch : null;
}

export function rebaseMinutesDraft(
  base: Minutes,
  draft: MinutesDraft,
  latest: Minutes,
) {
  if (latest.minutes_id !== base.minutes_id) return null;
  const original = draftFromMinutes(base);
  const merged = draftFromMinutes(latest);
  const overlaps: string[] = [];

  function merge(before: string, local: string, remote: string, field: string) {
    if (local.trim() === before.trim()) return remote;
    if (remote.trim() !== before.trim() && remote.trim() !== local.trim())
      overlaps.push(field);
    return local;
  }

  merged.overview = merge(
    original.overview,
    draft.overview,
    merged.overview,
    "Tổng quan",
  );
  const restored: Row[] = [];
  function mergeRows<T extends Row>(
    baseRows: T[],
    localRows: T[],
    remoteRows: T[],
  ) {
    const originals = new Map(baseRows.map((row) => [row.id, row]));
    const locals = new Map(localRows.map((row) => [row.id, row]));
    const result = remoteRows.filter((remote) => {
      const before = originals.get(remote.id);
      const local = locals.get(remote.id);
      locals.delete(remote.id);
      const label = remote.id;
      if (!local) {
        if (!before) return true;
        if (changes([before], [remote]).length)
          overlaps.push(`${label} · xóa mục đã được sửa`);
        return false;
      }
      if (!before) {
        if (changes([remote], [local]).length) {
          overlaps.push(`${label} · hai mục mới trùng mã`);
          Object.assign(remote, local);
        }
        return true;
      }
      const target: Row = remote;
      for (const [key, value] of Object.entries(local)) {
        if (key !== "id")
          target[key] = merge(
            before[key],
            value,
            remote[key],
            `${label} · ${key}`,
          );
      }
      return true;
    });
    for (const local of locals.values()) {
      const before = originals.get(local.id);
      const copy = { ...local };
      if (before) {
        if (!changes([before], [local]).length) continue;
        overlaps.push(
          `${local.id} · tạo lại mục đã xóa dưới dạng thủ công, không có dẫn nguồn`,
        );
        restored.push(copy);
      }
      result.push(copy);
    }
    return result;
  }
  merged.keyTopics = mergeRows(
    original.keyTopics,
    draft.keyTopics,
    merged.keyTopics,
  );
  merged.actionItems = mergeRows(
    original.actionItems,
    draft.actionItems,
    merged.actionItems,
  );
  merged.decisionLog = mergeRows(
    original.decisionLog,
    draft.decisionLog,
    merged.decisionLog,
  );
  merged.openIssues = mergeRows(
    original.openIssues,
    draft.openIssues,
    merged.openIssues,
  );
  return {
    draft: merged,
    overlaps,
    resolve() {
      for (const row of restored) row.id = manualId();
      return merged;
    },
  };
}
