import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { FolderGit2 } from 'lucide-react';

import workspacesService from '@/api/workspaces';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { Spinner } from '@/components/ui/Loading';
import BuildTab from './BuildTab';
import ProjectForm from './ProjectForm';
import ProjectList from './ProjectList';
import { PROJECTS_KEY } from '../lib/queryKeys';

export default function Projects() {
  const [tab, setTab] = useState<'projects' | 'build'>('projects');
  const { data, isError, refetch } = useQuery({
    queryKey: PROJECTS_KEY,
    queryFn: () => workspacesService.listProjects(),
  });

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6 px-4 py-6 md:px-6">
      <div className="flex items-center gap-2 border-b border-border pb-2" role="tablist" aria-label="Coding workspace sections">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'projects'}
          onClick={() => setTab('projects')}
          className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
            tab === 'projects' ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted'
          }`}
        >
          Projects
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'build'}
          onClick={() => setTab('build')}
          className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
            tab === 'build' ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted'
          }`}
        >
          Build
        </button>
      </div>

      {tab === 'build' ? (
        <BuildTab projects={data?.results ?? []} />
      ) : (
        <div className="space-y-8">
          <ProjectForm />
          <section aria-labelledby="code-projects">
            <h2 id="code-projects" className="mb-3 text-sm font-semibold">Your projects</h2>
            {data ? (
              data.results.length === 0 ? (
                <EmptyState icon={FolderGit2} title="No projects yet" body="Add a GitHub repo above." />
              ) : (
                <ProjectList projects={data.results} truncated={data.truncated} />
              )
            ) : isError ? (
              <div role="alert" className="flex flex-wrap items-center gap-3">
                <p className="text-sm text-muted-foreground">Your projects could not be loaded.</p>
                <Button variant="secondary" size="sm" onClick={() => void refetch()}>Retry</Button>
              </div>
            ) : (
              <div className="flex justify-center py-8 text-muted-foreground"><Spinner /></div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
