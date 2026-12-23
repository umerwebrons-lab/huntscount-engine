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
      <Empty title="Where to start">
        Load your own product files into the{" "}
        <Link href="/products" className="underline">Product Explorer</Link> and track how each
        product moves. Then start a{" "}
        <Link href="/research" className="underline">research mission</Link> to see which of them
        fit your budget, price band and categories; it works inside limits you set and asks before
        it changes them. It then scores what fits, shows the most each product may cost you to
        land, and argues against its own results before you rely on them. You can also work
        out profit and cash needs in the{" "}
        <Link href="/profit-lab" className="underline">Profit Lab</Link>, look up a duty rate,
        recall history and seasonal interest under{" "}
        <Link href="/product-checks" className="underline">Product checks</Link>, and set up your{" "}
        <Link href="/team" className="underline">team</Link>.
      </Empty>
    </div>
  );
}
