import type { Minutes } from "./meeting-api.ts";

export function summaryText(
  minutes: Pick<Minutes, "modules" | "requested_modules">,
) {
  const summary = minutes.modules.meeting_summary;
  if (
    !minutes.requested_modules.includes("meeting_summary") ||
    !summary?.overview.trim()
  ) {
    return null;
  }
  return [
    "Tóm tắt cuộc họp",
    summary.overview,
    ...(summary.key_topics.length > 0
      ? [
          "Chủ đề chính",
          ...summary.key_topics.map(
            ({ topic, brief_discussion }) =>
              `Chủ đề: ${topic}\nThảo luận: ${brief_discussion}`,
          ),
        ]
      : []),
  ].join("\n\n");
}

const safeFilename = /^bien-ban(?:-[\p{L}\p{M}\p{N}-]+)?\.md$/u;

export function markdownFilename(disposition: string | null): string {
  const encoded = /(?:^|;)\s*filename\*=UTF-8''([^;]+)/i.exec(
    disposition ?? "",
  )?.[1];
  if (encoded) {
    try {
      const decoded = decodeURIComponent(encoded.trim());
      if (safeFilename.test(decoded)) return decoded;
    } catch {
      // The ASCII filename remains usable if the extended parameter is malformed.
    }
  }
  const fallback = /(?:^|;)\s*filename="([^"]+)"/i.exec(disposition ?? "")?.[1];
  return fallback && safeFilename.test(fallback) ? fallback : "bien-ban.md";
}
