"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/client";
import type { RuleSet } from "@/lib/rules";

/** The rule set products are checked against. Null until it has loaded, and when it cannot be read. */
export function useRuleSet(orgId: string): RuleSet | null {
  const [found, setFound] = useState<RuleSet | null>(null);
  useEffect(() => {
    let current = true;
    api<RuleSet>("compliance/rules", { orgId }).then(
      (set) => {
        if (current) setFound(set);
      },
      () => {
        if (current) setFound(null);
      },
    );
    return () => {
      current = false;
    };
  }, [orgId]);
  return found;
}
