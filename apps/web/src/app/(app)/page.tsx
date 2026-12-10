"use client";

import Link from "next/link";
import { useWorkspace } from "@/components/shell";
import { Empty } from "@/components/states";

export default function Dashboard() {
  const { org, role } = useWorkspace();
  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-semibold">{org.name}</h1>
      <p className="muted">Your role: {role}</p>
      <Empty title="No research yet">
        Product data and research missions are not built yet. You can set up your{" "}
        <Link href="/team" className="underline">team</Link> now.
      </Empty>
    </div>
  );
}
