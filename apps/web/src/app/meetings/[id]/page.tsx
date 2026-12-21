import { Suspense } from "react";
import type { Metadata } from "next";
import {
  historyHref,
  readMatchTarget,
  readMeetingSearch,
  searchParams,
} from "@/lib/meeting-search";
import AccountWorkspace from "../../_components/account-workspace";
import MeetingDetail from "../../_components/meeting-detail";

export const metadata: Metadata = {
  title: "Chi tiết cuộc họp | Meeting Minutes Assistant",
};

async function Detail({
  params,
  searchParams: query,
}: PageProps<"/meetings/[id]">) {
  const [{ id }, raw] = await Promise.all([params, query]);
  const values = new URLSearchParams();
  for (const [name, value] of Object.entries(raw)) {
    if (typeof value === "string") values.set(name, value);
  }
  const history = searchParams(readMeetingSearch(values));
  const backHref = historyHref(history);
  const detailHref = `/meetings/${encodeURIComponent(id)}${history.size ? `?${history}` : ""}`;
  return (
    <AccountWorkspace key={id}>
      <MeetingDetail
        key={values.toString()}
        id={id}
        backHref={backHref}
        detailHref={detailHref}
        match={readMatchTarget(id, values)}
      />
    </AccountWorkspace>
  );
}

export default function MeetingPage(props: PageProps<"/meetings/[id]">) {
  return (
    <Suspense
      fallback={
        <main className="pilot-main">
          <p role="status">Đang mở trang cuộc họp…</p>
        </main>
      }
    >
      <Detail {...props} />
    </Suspense>
  );
}
