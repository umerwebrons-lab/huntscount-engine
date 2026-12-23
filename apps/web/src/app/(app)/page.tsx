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
      <Empty title="No research missions yet">
        Research missions are not built yet, and nothing is fetched from Amazon on its own. You can
        already load your own product files into the{" "}
        <Link href="/products" className="underline">Product Explorer</Link> and track how each
        product moves, work out profit and cash needs in the{" "}
        <Link href="/profit-lab" className="underline">Profit Lab</Link>, look up a duty rate,
        recall history and seasonal interest under{" "}
        <Link href="/product-checks" className="underline">Product checks</Link>, and set up your{" "}
        <Link href="/team" className="underline">team</Link>.
      </Empty>
    </div>
  );
}
