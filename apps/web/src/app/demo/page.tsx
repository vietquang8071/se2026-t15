import type { Metadata } from "next";
import MeetingWorkspace from "../_components/meeting-workspace";

export const metadata: Metadata = {
  title: "Bản demo | Meeting Minutes Assistant",
};

export default function DemoPage() {
  return <MeetingWorkspace />;
}
