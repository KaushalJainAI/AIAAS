/**
 * Compact `< 1 / 2 >` switcher for messages that have multiple saved versions.
 *
 * Pure props component so it stays decoupled from `StandaloneChat.tsx`.
 * Uses 44 px minimum touch targets on mobile and clear aria labels.
 */
import { ChevronLeft, ChevronRight } from 'lucide-react';

interface VersionSwitcherProps {
  messageId: number;
  versions: number[];
  disabled?: boolean;
  onSwitch: (targetMessageId: number) => void;
}

export default function VersionSwitcher({
  messageId,
  versions,
  disabled = false,
  onSwitch,
}: VersionSwitcherProps) {
  if (!versions || versions.length < 2) return null;
  const idx = versions.indexOf(messageId);
  if (idx === -1) return null;

  const canPrev = idx > 0 && !disabled;
  const canNext = idx < versions.length - 1 && !disabled;
  const label = `Version ${idx + 1} of ${versions.length}`;

  return (
    <div
      className="inline-flex items-center gap-0.5 rounded-md border border-border bg-muted/40 px-1 text-xs text-muted-foreground"
      role="group"
      aria-label={label}
    >
      <button
        type="button"
        disabled={!canPrev}
        onClick={() => canPrev && onSwitch(versions[idx - 1])}
        aria-label="Previous version"
        className="inline-flex h-11 w-11 md:h-7 md:w-7 items-center justify-center rounded hover:bg-muted hover:text-foreground disabled:opacity-40 disabled:cursor-not-allowed"
      >
        <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      <span className="min-w-[2.5rem] text-center tabular-nums font-medium" aria-live="polite">
        {idx + 1}/{versions.length}
      </span>
      <button
        type="button"
        disabled={!canNext}
        onClick={() => canNext && onSwitch(versions[idx + 1])}
        aria-label="Next version"
        className="inline-flex h-11 w-11 md:h-7 md:w-7 items-center justify-center rounded hover:bg-muted hover:text-foreground disabled:opacity-40 disabled:cursor-not-allowed"
      >
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </div>
  );
}
