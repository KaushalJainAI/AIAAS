/**
 * The running turn's cost, beside its timer (B12).
 *
 * Props only. Fed by the latest `turn_usage` frame, which is cumulative, so
 * this is "spent so far", not a rate. Nothing renders until the first model
 * call has answered, and an unpriced model shows the same dash the receipt
 * does: unknown, never zero. The saved reply's receipt has the final figure,
 * which also counts the follow-up suggestions made after the answer.
 */
import type { LiveTurnUsage } from '../hooks/useChatStream';
import { costQualifier, formatCost, type MaybeCostSource } from '@/lib/cost';

export default function LiveTurnCost({ usage }: { usage: LiveTurnUsage | null }) {
  if (!usage) return null;
  const source = usage.costSource as MaybeCostSource;
  const figure = `${formatCost(usage.costUsd, source)} ${costQualifier(source)}`.trim();
  return (
    <span
      className="shrink-0 text-[11px] tabular-nums text-muted-foreground/70"
      title={`Spent so far on this answer: ${figure} · ${usage.tokens.toLocaleString()} tokens. `
        + 'The final figure is on the reply when it finishes.'}
      aria-label={`Spent so far: ${figure}`}
    >
      {figure} so far
    </span>
  );
}
