import type { Minutes, MinutesEditInput } from "./meeting-api.ts";

export type PriorityValue = "" | "High" | "Medium" | "Low";

export type MinutesDraft = {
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

export function draftFromMinutes(minutes: Minutes): MinutesDraft {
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

function nullableTrim(value: string) {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

export function buildMinutesPatch(
  base: Minutes,
  draft: MinutesDraft,
): MinutesEditInput | null {
  const payload: MinutesEditInput = {
    base_minutes_id: base.minutes_id,
    base_version: base.edit_version ?? 0,
  };
  let changed = false;

  if (base.modules.meeting_summary) {
    const summary = base.modules.meeting_summary;
    const summaryPatch: NonNullable<MinutesEditInput["meeting_summary"]> = {};
    const nextOverview = draft.overview.trim();
    if (nextOverview !== summary.overview) {
      summaryPatch.overview = nextOverview;
    }
    const topicPatches: NonNullable<
      NonNullable<MinutesEditInput["meeting_summary"]>["key_topics"]
    > = [];
    for (const topic of draft.keyTopics) {
      const original = summary.key_topics[topic.index];
      if (!original) continue;
      const nextTopic = topic.topic.trim();
      const nextDiscussion = topic.brief_discussion.trim();
      if (
        nextTopic !== original.topic ||
        nextDiscussion !== original.brief_discussion
      ) {
        topicPatches.push({
          index: topic.index,
          ...(nextTopic !== original.topic ? { topic: nextTopic } : {}),
          ...(nextDiscussion !== original.brief_discussion
            ? { brief_discussion: nextDiscussion }
            : {}),
        });
      }
    }
    if (topicPatches.length) summaryPatch.key_topics = topicPatches;
    if (
      summaryPatch.overview !== undefined ||
      summaryPatch.key_topics !== undefined
    ) {
      payload.meeting_summary = summaryPatch;
      changed = true;
    }
  }

  if (base.modules.action_items) {
    const originals = new Map(
      base.modules.action_items.map((item) => [item.id, item]),
    );
    const patches: NonNullable<MinutesEditInput["action_items"]> = [];
    for (const item of draft.actionItems) {
      const original = originals.get(item.id);
      if (!original) continue;
      const nextTask = item.task.trim();
      const nextOwner = nullableTrim(item.owner);
      const nextDue = nullableTrim(item.due_date);
      const nextPriority = item.priority || null;
      const nextContext = nullableTrim(item.context);
      const patch: NonNullable<MinutesEditInput["action_items"]>[number] = {
        id: item.id,
      };
      let itemChanged = false;
      if (nextTask !== original.task) {
        patch.task = nextTask;
        itemChanged = true;
      }
      if (nextOwner !== original.owner) {
        patch.owner = nextOwner;
        itemChanged = true;
      }
      if (nextDue !== original.due_date) {
        patch.due_date = nextDue;
        itemChanged = true;
      }
      if (nextPriority !== original.priority) {
        patch.priority = nextPriority;
        itemChanged = true;
      }
      if (nextContext !== original.context) {
        patch.context = nextContext;
        itemChanged = true;
      }
      if (itemChanged) patches.push(patch);
    }
    if (patches.length) {
      payload.action_items = patches;
      changed = true;
    }
  }

  if (base.modules.decision_log) {
    const originals = new Map(
      base.modules.decision_log.map((item) => [item.id, item]),
    );
    const patches: NonNullable<MinutesEditInput["decision_log"]> = [];
    for (const item of draft.decisionLog) {
      const original = originals.get(item.id);
      if (!original) continue;
      const nextDecision = item.decision.trim();
      const nextRationale = nullableTrim(item.rationale);
      const nextAlternatives = nullableTrim(item.alternatives_considered);
      const patch: NonNullable<MinutesEditInput["decision_log"]>[number] = {
        id: item.id,
      };
      let itemChanged = false;
      if (nextDecision !== original.decision) {
        patch.decision = nextDecision;
        itemChanged = true;
      }
      if (nextRationale !== original.rationale) {
        patch.rationale = nextRationale;
        itemChanged = true;
      }
      if (nextAlternatives !== original.alternatives_considered) {
        patch.alternatives_considered = nextAlternatives;
        itemChanged = true;
      }
      if (itemChanged) patches.push(patch);
    }
    if (patches.length) {
      payload.decision_log = patches;
      changed = true;
    }
  }

  if (base.modules.open_issues) {
    const originals = new Map(
      base.modules.open_issues.map((item) => [item.id, item]),
    );
    const patches: NonNullable<MinutesEditInput["open_issues"]> = [];
    for (const item of draft.openIssues) {
      const original = originals.get(item.id);
      if (!original) continue;
      const nextIssue = item.issue_or_question.trim();
      const nextRaisedBy = nullableTrim(item.raised_by);
      const nextSeverity = item.blocker_severity || null;
      const patch: NonNullable<MinutesEditInput["open_issues"]>[number] = {
        id: item.id,
      };
      let itemChanged = false;
      if (nextIssue !== original.issue_or_question) {
        patch.issue_or_question = nextIssue;
        itemChanged = true;
      }
      if (nextRaisedBy !== original.raised_by) {
        patch.raised_by = nextRaisedBy;
        itemChanged = true;
      }
      if (nextSeverity !== original.blocker_severity) {
        patch.blocker_severity = nextSeverity;
        itemChanged = true;
      }
      if (itemChanged) patches.push(patch);
    }
    if (patches.length) {
      payload.open_issues = patches;
      changed = true;
    }
  }

  return changed ? payload : null;
}

// A minutes edit cannot add, delete or reorder topics. Other rows have stable IDs.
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
  type Row = Record<string, string | number>;
  const rowKey = (row: Row) => row.id ?? row.index;
  for (const group of [
    "keyTopics",
    "actionItems",
    "decisionLog",
    "openIssues",
  ] as const) {
    const originals = new Map(original[group].map((row) => [rowKey(row), row]));
    const targets = new Map(merged[group].map((row) => [rowKey(row), row]));
    for (const local of draft[group]) {
      const before: Row | undefined = originals.get(rowKey(local));
      const remote: Row | undefined = targets.get(rowKey(local));
      if (!before || !remote) return null;
      const label = "id" in local ? local.id : `Chủ đề ${local.index + 1}`;
      for (const [key, value] of Object.entries(local)) {
        if (key === "id" || key === "index") continue;
        const previous = before[key];
        const current = remote[key];
        if (
          typeof previous !== "string" ||
          typeof current !== "string" ||
          typeof value !== "string"
        )
          return null;
        remote[key] = merge(previous, value, current, `${label} · ${key}`);
      }
    }
  }
  return { draft: merged, overlaps };
}
