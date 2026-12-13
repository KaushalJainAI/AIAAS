/**
 * The editor for a tool request's arguments, shown before approving it (B3).
 *
 * Shared by the chat approval card and the Inbox, so both edit the same way.
 * Props only: it calls `onApprove` with the edited arguments (or `null` when
 * nothing changed, which approves the call as the assistant wrote it) and
 * never talks to the server. The server re-checks everything: same tool, only
 * arguments it takes, approved once, and the agent's own scopes at dispatch.
 */
import { useState } from 'react';

import {
  changedKeys,
  fromFields,
  setField,
  toFields,
  type ArgumentField,
} from '@/lib/argumentsEdit';
import { cn } from '@/lib/utils';

interface ArgumentsEditorProps {
  args: Record<string, unknown>;
  /** The approve button's words, e.g. "Send email". */
  approveLabel: string;
  busy?: boolean;
  /** A refusal from the server, shown above the buttons. */
  error?: string | null;
  onApprove: (edited: Record<string, unknown> | null) => void;
  onCancel: () => void;
}

const inputClass = cn(
  'w-full rounded-md border border-border bg-background px-2.5 py-2 text-[13px] text-foreground',
  'focus:outline-none focus:ring-2 focus:ring-primary/40',
);

function FieldInput({
  field,
  error,
  onChange,
}: {
  field: ArgumentField;
  error?: string;
  onChange: (value: string | boolean) => void;
}) {
  const id = `arg-${field.key}`;
  if (field.kind === 'boolean') {
    return (
      <label htmlFor={id} className="flex min-h-11 items-center gap-2 text-[13px] md:min-h-8">
        <input
          id={id}
          type="checkbox"
          checked={Boolean(field.value)}
          onChange={(event) => onChange(event.target.checked)}
          className="h-4 w-4"
        />
        <span className="font-medium text-foreground">{field.key}</span>
      </label>
    );
  }
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-[12px] font-medium text-muted-foreground">
        {field.key}
      </label>
      {field.kind === 'text' || field.kind === 'number' ? (
        <input
          id={id}
          type="text"
          inputMode={field.kind === 'number' ? 'decimal' : undefined}
          value={String(field.value)}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={Boolean(error)}
          className={cn(inputClass, 'min-h-11 md:min-h-9')}
        />
      ) : (
        <textarea
          id={id}
          value={String(field.value)}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={Boolean(error)}
          rows={field.kind === 'json' ? 4 : 5}
          className={cn(inputClass, field.kind === 'json' && 'font-mono text-[12px]')}
        />
      )}
      {error && <p className="text-[12px] text-destructive">{error}</p>}
    </div>
  );
}

export default function ArgumentsEditor({
  args,
  approveLabel,
  busy = false,
  error,
  onApprove,
  onCancel,
}: ArgumentsEditorProps) {
  const [fields, setFields] = useState<ArgumentField[]>(() => toFields(args));
  const [errors, setErrors] = useState<Record<string, string>>({});

  const submit = () => {
    const parsed = fromFields(fields);
    if (!parsed.ok) {
      setErrors(parsed.errors);
      return;
    }
    setErrors({});
    onApprove(changedKeys(args, parsed.args).length > 0 ? parsed.args : null);
  };

  return (
    <div className="space-y-3">
      <p className="text-[12px] text-muted-foreground">
        Change what the request will do, then approve it. An edited request is
        approved for this time only, and the agent&apos;s own limits still apply.
      </p>
      <div className="space-y-3">
        {fields.map((field) => (
          <FieldInput
            key={field.key}
            field={field}
            error={errors[field.key]}
            onChange={(value) => setFields((current) => setField(current, field.key, value))}
          />
        ))}
      </div>
      {error && (
        <p role="alert" className="text-[12px] text-destructive">{error}</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={submit}
          disabled={busy}
          className="h-11 rounded-md bg-primary px-3.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50 md:h-9"
        >
          {approveLabel}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={busy}
          className="h-11 rounded-md px-3 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50 md:h-9"
        >
          Cancel edit
        </button>
      </div>
    </div>
  );
}
