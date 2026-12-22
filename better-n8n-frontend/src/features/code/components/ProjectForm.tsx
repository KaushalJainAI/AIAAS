import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';

import workspacesService from '@/api/workspaces';
import type { CodeProjectCreate, CodeProjectList } from '@/api/workspaces';
import { Button } from '@/components/ui/Button';
import { toCreateError } from '../lib/createError';
import { PROJECTS_KEY } from '../lib/queryKeys';
import { isGitHubRepoUrl } from '../lib/repo';

const INPUT =
  'h-10 max-md:h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-sm ' +
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50';

const BAD_URL = 'Enter a GitHub address like https://github.com/owner/repo.';

export default function ProjectForm() {
  const queryClient = useQueryClient();
  const [repoUrl, setRepoUrl] = useState('');
  const [name, setName] = useState('');
  const [urlError, setUrlError] = useState(false);
  // `isPending` only changes on the next render; this stops a second submit before that.
  const sending = useRef(false);

  const create = useMutation({
    mutationFn: (input: CodeProjectCreate) => workspacesService.createProject(input),
    onSuccess: async (project) => {
      // A list fetch still in flight would not have the new project.
      await queryClient.cancelQueries({ queryKey: PROJECTS_KEY });
      queryClient.setQueryData<CodeProjectList>(PROJECTS_KEY, (old) =>
        old && { ...old, results: [project, ...old.results.filter((p) => p.id !== project.id)] });
      void queryClient.invalidateQueries({ queryKey: PROJECTS_KEY });
      setRepoUrl('');
      setName('');
      toast.success(`Added ${project.name}.`);
    },
    onSettled: () => {
      sending.current = false;
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (sending.current) return;
    create.reset();
    const url = repoUrl.trim();
    const valid = isGitHubRepoUrl(url);
    setUrlError(!valid);
    if (!valid) return;
    sending.current = true;
    create.mutate({ repo_url: url, name: name.trim() || undefined });
  };

  const failure = create.isError ? toCreateError(create.error) : null;

  return (
    <form onSubmit={submit} noValidate className="space-y-3 rounded-md border border-border bg-card p-4">
      <h2 className="text-sm font-semibold">Connect a GitHub repo</h2>
      <div>
        <label htmlFor="code-repo-url" className="mb-1 block text-[13px] font-medium">GitHub URL</label>
        <input
          id="code-repo-url"
          type="url"
          value={repoUrl}
          onChange={(e) => { setRepoUrl(e.target.value); setUrlError(false); }}
          placeholder="https://github.com/owner/repo"
          autoComplete="off"
          disabled={create.isPending}
          aria-invalid={urlError}
          aria-describedby={urlError ? 'code-repo-url-error' : undefined}
          className={INPUT}
        />
        {urlError && (
          <p id="code-repo-url-error" role="alert" className="mt-1 text-[12px] text-destructive">{BAD_URL}</p>
        )}
      </div>
      <div>
        <label htmlFor="code-project-name" className="mb-1 block text-[13px] font-medium">
          Project name (optional)
        </label>
        <input
          id="code-project-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={100}
          autoComplete="off"
          disabled={create.isPending}
          className={INPUT}
        />
      </div>
      {failure && (
        <div role="alert" className="break-words rounded-md border border-border bg-destructive-subtle p-3 text-sm text-destructive">
          <p>{failure.message}</p>
          {failure.detail && <p className="mt-1 font-mono text-[12px]">{failure.detail}</p>}
          {failure.needsToken && (
            <Link to="/connections" className="mt-2 inline-block font-semibold underline">
              Open Connections
            </Link>
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={create.isPending}>
          {create.isPending ? 'Cloning' : 'Add project'}
        </Button>
        {create.isPending && (
          <p role="status" className="text-[12px] text-muted-foreground">
            Cloning the repo. This can take a few minutes.
          </p>
        )}
      </div>
    </form>
  );
}
