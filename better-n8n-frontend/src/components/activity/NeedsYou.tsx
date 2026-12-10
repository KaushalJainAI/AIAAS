/**
 * Needs you — the approval inbox above everything else.
 *
 * A run waiting on an approval is the only state that costs time while
 * producing nothing, so it renders first and only when non-empty. Moved as-is
 * from `pages/Runs.tsx` during the Activity split. The nav badge reads the
 * same `useHitlPending` query.
 */
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ChevronLeft, ChevronRight, Clock, Hand, HelpCircle, Pencil, ShieldQuestion, X } from 'lucide-react';
import { toast } from 'sonner';
import { dismissNudges } from '../../lib/nudgeToasts';
import { useHitlPending } from '../../hooks/useHitlPending';
import {
  orchestratorService,
  hitlOption,
  type HITLResponse,
} from '../../api';
import { cn } from '../../lib/utils';
import MarkdownMessage from '@/components/content/MarkdownMessage';
import QuestionCard from '@/components/content/QuestionCard';
import ArgumentsEditor from '@/components/content/ArgumentsEditor';
import { toQuestionSpec } from '../../lib/question';

/* Which option values are a real `HITLResponse.action` rather than free text.
   A button that posts `retry` here must post `retry` everywhere this queue is
   answered, so the set lives next to the queue. */
const ACTIONS = new Set(['approve', 'reject', 'retry', 'skip', 'stop']);

const typeConfig = {
  approval: { icon: ShieldQuestion, label: 'Needs your approval' },
  clarification: { icon: HelpCircle, label: 'Needs an answer' },
  error: { icon: AlertTriangle, label: 'Failed — needs a decision' },
} as const;

function waitedFor(iso: string) {
  const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 60) return `${mins}m`;
  if (mins < 1440) return `${Math.floor(mins / 60)}h`;
  return `${Math.floor(mins / 1440)}d`;
}

function timeAgo(iso: string) {
  const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function timeLeft(req: { created_at: string; timeout_seconds: number | null }) {
  if (!req.timeout_seconds) return null;
  const deadline = new Date(req.created_at).getTime() + req.timeout_seconds * 1000;
  const mins = Math.floor((deadline - Date.now()) / 60000);
  if (mins <= 0) return 'expired';
  if (mins < 60) return `${mins}m left`;
  return `${Math.floor(mins / 60)}h left`;
}

export default function NeedsYou() {
  const queryClient = useQueryClient();
  const { data: pending = [] } = useHitlPending();
  // The selected approval lives in the URL (`?request=<id>`): a
  // notification's "Open" selects the request it is about instead of dropping
  // the user on the queue top. Read from `useSearchParams` directly rather
  // than mirrored into state — the two sync effects that kept a copy chased
  // each other. Adopted and published with `replace` so following a link never
  // spams history.
  const [params, setParams] = useSearchParams();
  const selectedId = params.get('request');
  const setSelectedId = (id: string | null) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (id) next.set('request', id);
      else next.delete('request');
      return next;
    }, { replace: true });
  };
  // Which approval is open in the editor (B3). One at a time, by id, so moving
  // to another request closes it.
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const respond = useMutation({
    mutationFn: ({ id, action, response, edited }: {
      id: string;
      action: HITLResponse['action'];
      response?: HITLResponse['response'];
      edited?: Record<string, unknown>;
    }) =>
      orchestratorService.respondToHITL(id, {
        action,
        response,
        ...(edited ? { edited_arguments: edited } : {}),
      }),
    onSuccess: (outcome) => {
      dismissNudges();
      // R9: the server says whether the run actually resumed. An answer
      // that landed without resuming (stale checkpoint, resume refused)
      // must not read as "Response sent" while the run stays parked.
      if (outcome?.resumed) {
        toast.success('Response sent — the run has resumed');
      } else if (outcome?.resume_error) {
        toast.warning(`Answer recorded, but the run did not resume: ${outcome.resume_error}`);
      } else {
        toast.warning('Answer recorded, but nothing resumed — that request may already have been answered elsewhere.');
      }
      setSelectedId(null);
      setEditingId(null);
      setEditError(null);
      queryClient.invalidateQueries({ queryKey: ['hitl'] });
      queryClient.invalidateQueries({ queryKey: ['nav'] });
      queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
    onError: (error, variables) => {
      // A refused edit says why (400 with `error`); keep the editor open on it.
      const reason = (error as { response?: { data?: { error?: string } } })?.response?.data?.error;
      if (variables.edited && reason) {
        setEditError(reason);
        return;
      }
      toast.error('Could not send that response');
    },
  });
  const oldestWait = pending.length
    ? pending.reduce((a, b) => (a.created_at < b.created_at ? a : b))
    : null;
  const selected = pending.find((r) => r.request_id === selectedId) ?? pending[0] ?? null;
  // An `ask_user` question gets the same card as in chat: options, a number
  // box or a text box, instead of a row of approve/reject buttons.
  const selectedQuestion = selected ? toQuestionSpec(selected.question) : null;
  const editableArgs = selected?.request_type === 'approval' && selected.args
    && Object.keys(selected.args).length > 0 ? selected.args : null;
  const editing = Boolean(selected && editableArgs && editingId === selected.request_id);
  const editor = selected && editableArgs && editing ? (
    <ArgumentsEditor
      key={selected.request_id}
      args={editableArgs}
      approveLabel="Approve"
      busy={respond.isPending}
      error={editError}
      onApprove={(edited) => respond.mutate({
        id: selected.request_id, action: 'approve', edited: edited ?? undefined,
      })}
      onCancel={() => { setEditingId(null); setEditError(null); }}
    />
  ) : null;
  const editButton = (compact: boolean) => (selected && editableArgs ? (
    <button
      disabled={respond.isPending}
      onClick={() => { setEditingId(selected.request_id); setEditError(null); }}
      className={cn(
        'text-sm rounded-md border border-border text-muted-foreground flex items-center gap-1.5 disabled:opacity-50',
        compact ? 'px-3 py-1.5' : 'px-4 py-2 hover:bg-secondary',
      )}
    >
      <Pencil className={compact ? 'w-3 h-3' : 'w-4 h-4'} />
      Edit
    </button>
  ) : null);

  // Rendered only when something is actually waiting — the nav badge carries
  // the count the rest of the time.
  if (pending.length === 0) return null;

  return (
    <section className="mb-4 border border-warning bg-card rounded-md overflow-hidden">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-border bg-warning-subtle">
        <Hand className="w-4 h-4 text-warning" />
        <h2 className="text-[13px] font-semibold text-warning">
          {pending.length} {pending.length === 1 ? 'request needs' : 'requests need'} your attention
        </h2>
        {oldestWait && (
          <span className="text-[12px] text-warning">· longest {waitedFor(oldestWait.created_at)}</span>
        )}
      </div>
      <div className={cn(
        'flex lg:min-h-[280px] lg:max-h-[420px]',
        // On mobile the two panes stack, so the row must not reserve
        // 280px of nothing once the queue inside it is hidden.
        selected ? 'min-h-0' : 'min-h-[280px] max-h-[420px]',
      )}>
        {/* Queue. Hidden on mobile once something is selected: the
            detail renders *below* this 420px scroller, so tapping a
            row scrolled the answer off-screen and read as the tap
            doing nothing. Phones swap panes; they do not stack them. */}
        <div className={cn(
          'w-full lg:w-[380px] border-r border-border overflow-y-auto shrink-0',
          selected && 'hidden lg:block',
        )}>
          {pending.map((req) => {
            const cfg = typeConfig[req.request_type as keyof typeof typeConfig] ?? typeConfig.approval;
            const Icon = cfg.icon;
            const isError = req.request_type === 'error';
            const active = selected?.request_id === req.request_id;
            return (
              <button
                key={req.request_id}
                onClick={() => setSelectedId(req.request_id)}
                className={cn(
                  'w-full text-left px-4 py-3 border-b border-border transition-colors relative',
                  active ? 'bg-warning-subtle' : 'hover:bg-secondary'
                )}
              >
                <span className={cn('absolute left-0 top-0 bottom-0 w-[3px]', isError ? 'bg-destructive' : 'bg-warning')} />
                <div className="flex items-center gap-2 mb-1">
                  <Icon className={cn('w-4 h-4', isError ? 'text-destructive' : 'text-warning')} />
                  <span className={cn('text-[13px] font-semibold', isError ? 'text-destructive' : 'text-warning')}>
                    {cfg.label}
                  </span>
                  <span className="ml-auto text-[11px] text-muted-foreground">{timeAgo(req.created_at)}</span>
                </div>
                <p className="text-sm font-medium text-foreground mb-1 line-clamp-1">{req.title}</p>
                <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                  {req.workflow_name && <span className="truncate">{req.workflow_name}</span>}
                  {timeLeft(req) && (
                    <span className="flex items-center gap-1 shrink-0">
                      <Clock className="w-3 h-3" />
                      {timeLeft(req)}
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
        {/* Detail */}
        <div className="hidden lg:flex flex-1 flex-col overflow-y-auto">
          {!selected ? (
            <div className="flex-1 flex items-center justify-center text-sm text-muted-foreground">
              Pick a request to see what the agent wants to do
            </div>
          ) : (
            <div className="p-5 max-w-2xl">
              <h2 className="text-lg font-semibold mb-1">{selected.title}</h2>
              {selected.workflow_name && (
                <p className="text-sm text-muted-foreground mb-3 flex items-center gap-1">
                  {selected.workflow_name}
                  <ChevronRight className="w-3 h-3" />
                  step {selected.node_id}
                </p>
              )}
              <div className="bg-card border border-border rounded-md p-4 mb-4">
                <div className="text-[14px] leading-relaxed text-foreground">
                  <MarkdownMessage content={selected.message} variant="compact" />
                </div>
              </div>
              {/* The backend supplies both the wording of each
                  choice and the action it posts — reading the action
                  off the button's position was a guess that held only
                  for the two-button case. */}
              {selectedQuestion ? (
                <QuestionCard
                  key={selected.request_id}
                  bare
                  spec={selectedQuestion}
                  busy={respond.isPending}
                  onSubmit={(answer) => respond.mutate({ id: selected.request_id, action: 'respond', response: answer })}
                  onSkip={() => respond.mutate({ id: selected.request_id, action: 'skip' })}
                />
              ) : editor ?? (
              <div className="flex flex-wrap gap-2">
                {(selected.options?.length
                  ? selected.options.map(hitlOption)
                  : [{ label: 'Approve', value: 'approve' },
                     { label: 'Reject', value: 'reject' }]
                ).map(({ label, value }, i) => (
                  <button
                    key={`${value}-${label}`}
                    disabled={respond.isPending}
                    onClick={() =>
                      respond.mutate({
                        id: selected.request_id,
                        action: ACTIONS.has(value)
                          ? (value as HITLResponse['action'])
                          : 'respond',
                        response: label,
                      })
                    }
                    className={cn(
                      'px-4 py-2 text-sm rounded-md border transition-colors disabled:opacity-50',
                      i === 0
                        ? 'bg-primary text-primary-foreground border-primary hover:bg-primary/90 font-semibold'
                        : 'bg-card border-border hover:bg-secondary'
                    )}
                  >
                    {label}
                  </button>
                ))}
                <button
                  disabled={respond.isPending}
                  onClick={() => respond.mutate({ id: selected.request_id, action: 'reject' })}
                  className="px-4 py-2 text-sm rounded-md border border-border hover:bg-secondary text-muted-foreground flex items-center gap-1.5 disabled:opacity-50"
                >
                  <X className="w-4 h-4" />
                  Stop this run
                </button>
                {editButton(false)}
              </div>
              )}
              <p className="text-[11px] text-muted-foreground mt-3">Nothing has left your account. This step runs only after you answer.</p>
            </div>
          )}
        </div>
      </div>
      {/* Mobile pane: replaces the queue rather than sitting under it. */}
      {selected && (
        <div className="lg:hidden p-4">
          <button
            onClick={() => setSelectedId(null)}
            className="mb-3 inline-flex items-center gap-1 text-[12px] font-medium text-primary hover:underline"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Back to queue
          </button>
          <h3 className="text-sm font-semibold mb-1">{selected.title}</h3>
          {selected.workflow_name && (
            <p className="text-[12px] text-muted-foreground mb-2 flex items-center gap-1">
              <span className="truncate">{selected.workflow_name}</span>
              <ChevronRight className="w-3 h-3 shrink-0" />
              <span className="shrink-0">step {selected.node_id}</span>
            </p>
          )}
          <div className="text-[14px] leading-relaxed bg-card border border-border rounded-md p-3 mb-3">
            <MarkdownMessage content={selected.message} variant="compact" />
          </div>
          {selectedQuestion ? (
            <QuestionCard
              key={selected.request_id}
              bare
              spec={selectedQuestion}
              busy={respond.isPending}
              onSubmit={(answer) => respond.mutate({ id: selected.request_id, action: 'respond', response: answer })}
              onSkip={() => respond.mutate({ id: selected.request_id, action: 'skip' })}
            />
          ) : editor ?? (
          <div className="flex flex-wrap gap-2">
            {(selected.options?.length
              ? selected.options.map(hitlOption)
              : [{ label: 'Approve', value: 'approve' },
                 { label: 'Reject', value: 'reject' }]
            ).map(({ label, value }, i) => (
              <button
                key={`${value}-${label}`}
                disabled={respond.isPending}
                onClick={() =>
                  respond.mutate({
                    id: selected.request_id,
                    action: ACTIONS.has(value)
                      ? (value as HITLResponse['action'])
                      : 'respond',
                    response: label,
                  })
                }
                className={cn(
                  'px-3 py-1.5 text-sm rounded-md border disabled:opacity-50',
                  i === 0 ? 'bg-primary text-primary-foreground border-primary font-semibold' : 'bg-card border-border'
                )}
              >
                {label}
              </button>
            ))}
            <button
              disabled={respond.isPending}
              onClick={() => respond.mutate({ id: selected.request_id, action: 'reject' })}
              className="px-3 py-1.5 text-sm rounded-md border border-border text-muted-foreground flex items-center gap-1.5"
            >
              <X className="w-3 h-3" /> Stop
            </button>
            {editButton(true)}
          </div>
          )}
          <p className="text-[11px] text-muted-foreground mt-3">
            Nothing has left your account. This step runs only after you answer.
          </p>
        </div>
      )}
    </section>
  );
}
