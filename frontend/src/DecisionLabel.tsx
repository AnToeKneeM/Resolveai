import type { Decision } from "./api";

const LABELS: Record<Decision, string> = {
  allowed: "Allowed",
  denied: "Denied",
  needs_approval: "Needs approval",
};

export function DecisionLabel({ decision }: { decision: Decision }) {
  return <span className={`decision ${decision}`}>{LABELS[decision]}</span>;
}
