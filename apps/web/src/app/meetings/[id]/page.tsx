import { Suspense } from "react";
import type { Metadata } from "next";
import AccountWorkspace from "../../_components/account-workspace";
import MeetingDetail from "../../_components/meeting-detail";

export const metadata: Metadata = {
  title: "Chi tiết cuộc họp | Meeting Minutes Assistant",
};

async function Detail({ params }: Pick<PageProps<"/meetings/[id]">, "params">) {
  const { id } = await params;
  return (
    <AccountWorkspace key={id}>
      <MeetingDetail id={id} />
    </AccountWorkspace>
  );
}

export default function MeetingPage({ params }: PageProps<"/meetings/[id]">) {
  return (
    <Suspense
      fallback={
        <main className="pilot-main">
          <p role="status">Đang mở trang cuộc họp…</p>
        </main>
      }
    >
      <Detail params={params} />
    </Suspense>
  );
}
