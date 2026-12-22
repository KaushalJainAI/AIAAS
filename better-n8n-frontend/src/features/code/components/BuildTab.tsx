/**
 * Build tab inside `/code`: ask for a feature, review/approve its plan,
 * watch status, and open a pull request.
 */
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ExternalLink, GitPullRequest, Loader2, Play, RotateCcw, X } from 'lucide-react';

import workspacesService, { type CodeFeatureDetail, type CodeProject } from '@/api/workspaces';
import { Button } from '@/components/ui/Button';
import { toast } from '@/lib/toastStore';

interface BuildTabProps {
  projects: CodeProject[];
}

const STATUS_LABEL: Record<string, string> = {
  planning: 'Planning',
  awaiting_approval: 'Needs approval',
  implementing: 'Building',
  pr_open: 'PR open',
  reviewing: 'Reviewing',
  fixing: 'Fixing',
  merged: 'Merged',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

export default function BuildTab({ projects }: BuildTabProps) {
  const queryClient = useQueryClient();
  const [projectId, setProjectId] = useState<number>(() => projects[0]?.id ?? 0);
  const [title, setTitle] = useState('');
  const [intent, setIntent] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [replanNote, setReplanNote] = useState('');

  const activeProjectId = projectId || projects[0]?.id || 0;

  const featuresQuery = useQuery({
    queryKey: ['workspaces', 'features', activeProjectId],
    queryFn: () => workspacesService.listFeatures(activeProjectId || undefined),
    enabled: projects.length > 0,
    refetchInterval: (q) =>
      q.state.data?.results.some((f) => f.status === 'planning' || f.status === 'implementing')
        ? 5000
        : false,
  });

  const detailQuery = useQuery({
    queryKey: ['workspaces', 'feature', selectedId],
    queryFn: () => workspacesService.getFeature(selectedId!),
    enabled: selectedId !== null,
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === 'planning' || st === 'implementing' ? 4000 : false;
    },
  });

  const invalidate = (id?: number) => {
    void queryClient.invalidateQueries({ queryKey: ['workspaces', 'features'] });
    if (id !== undefined) {
      void queryClient.invalidateQueries({ queryKey: ['workspaces', 'feature', id] });
    }
  };

  const errMsg = (err: unknown, fallback: string) =>
    (err as { response?: { data?: { error?: string } } })?.response?.data?.error || fallback;

  const createMutation = useMutation({
    mutationFn: () => workspacesService.createFeature(activeProjectId, intent.trim(), title.trim() || undefined),
    onSuccess: (feature) => {
      setTitle('');
      setIntent('');
      setSelectedId(feature.id);
      invalidate(feature.id);
      toast.success('Planning started');
    },
    onError: (err) => toast.error(errMsg(err, 'Could not start feature')),
  });

  const onActionSuccess = (okMsg: string) => (f: CodeFeatureDetail) => {
    invalidate(f.id);
    toast.success(okMsg);
  };
  const onActionError = (err: unknown) => toast.error(errMsg(err, 'Action failed'));

  const approveMutation = useMutation({
    mutationFn: (id: number) => workspacesService.approvePlan(id),
    onSuccess: onActionSuccess('Plan approved — build started'),
    onError: onActionError,
  });
  const replanMutation = useMutation({
    mutationFn: ({ id, note }: { id: number; note: string }) => workspacesService.replanFeature(id, note),
    onSuccess: onActionSuccess('Replanning started'),
    onError: onActionError,
  });
  const openPrMutation = useMutation({
    mutationFn: (id: number) => workspacesService.openPullRequest(id),
    onSuccess: onActionSuccess('Pull request opened'),
    onError: onActionError,
  });
  const cancelMutation = useMutation({
    mutationFn: (id: number) => workspacesService.cancelFeature(id),
    onSuccess: onActionSuccess('Feature cancelled'),
    onError: onActionError,
  });
  const retryMutation = useMutation({
    mutationFn: (id: number) => workspacesService.retryFeature(id),
    onSuccess: onActionSuccess('Retrying step'),
    onError: onActionError,
  });

  if (projects.length === 0) {
    return (
      <p className="py-8 text-sm text-muted-foreground">
        Connect a GitHub repository first to start building features.
      </p>
    );
  }

  const features = featuresQuery.data?.results ?? [];
  const selected = detailQuery.data;

  return (
    <div className="space-y-6">
      <form
        className="rounded-md border border-border bg-card p-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!intent.trim() || !activeProjectId) return;
          createMutation.mutate();
        }}
      >
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground min-w-[180px]">
            Project
            <select
              className="rounded-md border border-border bg-background px-2.5 py-2 text-sm text-foreground"
              value={activeProjectId}
              onChange={(e) => setProjectId(Number(e.target.value))}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <label className="flex-1 flex flex-col gap-1 text-xs font-medium text-muted-foreground min-w-[200px]">
            Title (optional)
            <input
              type="text"
              className="rounded-md border border-border bg-background px-2.5 py-2 text-sm text-foreground"
              placeholder="Short name for the PR"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
        </div>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
          What should be built?
          <textarea
            rows={3}
            className="rounded-md border border-border bg-background px-2.5 py-2 text-sm text-foreground"
            placeholder="Describe the feature or fix clearly..."
            value={intent}
            onChange={(e) => setIntent(e.target.value)}
            required
          />
        </label>
        <Button type="submit" size="sm" disabled={createMutation.isPending || !intent.trim()}>
          {createMutation.isPending ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Play className="mr-1.5 h-4 w-4" />}
          Plan feature
        </Button>
      </form>

      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <div className="space-y-2">
          {features.length === 0 ? (
            <p className="text-sm text-muted-foreground">No features yet for this project.</p>
          ) : (
            features.map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setSelectedId(f.id)}
                className={`w-full rounded-md border p-3 text-left transition-colors ${
                  selectedId === f.id ? 'border-primary bg-primary/5' : 'border-border hover:bg-muted/40'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-medium">{f.title}</span>
                  <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-[11px] font-medium">
                    {STATUS_LABEL[f.status] ?? f.status}
                  </span>
                </div>
                {f.pr_url && (
                  <span className="mt-1 inline-flex items-center gap-1 text-xs text-primary">
                    <GitPullRequest className="h-3 w-3" /> PR #{f.pr_number}
                  </span>
                )}
              </button>
            ))
          )}
        </div>

        <div className="rounded-md border border-border bg-card p-4 min-h-[200px]">
          {!selected ? (
            <p className="text-sm text-muted-foreground">Select a feature to inspect its plan and actions.</p>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold">{selected.title}</h3>
                  <p className="text-xs text-muted-foreground">
                    {selected.base_branch} ← {selected.branch || 'pending branch'} · {STATUS_LABEL[selected.status] ?? selected.status}
                  </p>
                </div>
                {selected.pr_url && (
                  <a
                    href={selected.pr_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
                  >
                    Open PR #{selected.pr_number} <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              {selected.error && (
                <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/10 p-2.5 text-xs text-destructive">
                  {selected.error}
                </p>
              )}

              {selected.plan && (
                <div className="space-y-2 rounded-md border border-border bg-muted/30 p-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Plan</p>
                  <p className="text-sm">{selected.plan.goal}</p>
                  {selected.plan.tasks.length > 0 && (
                    <ul className="list-disc pl-5 text-sm space-y-1">
                      {selected.plan.tasks.map((t) => (
                        <li key={t.id}>
                          <span className="font-medium">{t.title}</span>
                          {t.acceptance && <span className="text-muted-foreground"> — {t.acceptance}</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {selected.build_result?.summary && (
                <div className="rounded-md border border-border bg-muted/30 p-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">Build summary</p>
                  <p className="whitespace-pre-wrap text-sm">{selected.build_result.summary}</p>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                {selected.can.approve_plan && (
                  <Button
                    size="sm"
                    disabled={approveMutation.isPending}
                    onClick={() => approveMutation.mutate(selected.id)}
                  >
                    <Check className="mr-1.5 h-4 w-4" /> Approve & build
                  </Button>
                )}
                {selected.can.open_pr && (
                  <Button
                    size="sm"
                    disabled={openPrMutation.isPending}
                    onClick={() => openPrMutation.mutate(selected.id)}
                  >
                    <GitPullRequest className="mr-1.5 h-4 w-4" /> Open pull request
                  </Button>
                )}
                {selected.can.retry && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={retryMutation.isPending}
                    onClick={() => retryMutation.mutate(selected.id)}
                  >
                    <RotateCcw className="mr-1.5 h-4 w-4" /> Retry
                  </Button>
                )}
                {selected.can.cancel && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={cancelMutation.isPending}
                    onClick={() => cancelMutation.mutate(selected.id)}
                  >
                    <X className="mr-1.5 h-4 w-4" /> Cancel
                  </Button>
                )}
              </div>

              {selected.can.replan && (
                <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
                  <input
                    type="text"
                    className="flex-1 min-w-[200px] rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
                    placeholder="Feedback for a revised plan..."
                    value={replanNote}
                    onChange={(e) => setReplanNote(e.target.value)}
                  />
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!replanNote.trim() || replanMutation.isPending}
                    onClick={() => {
                      replanMutation.mutate({ id: selected.id, note: replanNote.trim() });
                      setReplanNote('');
                    }}
                  >
                    Replan
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
