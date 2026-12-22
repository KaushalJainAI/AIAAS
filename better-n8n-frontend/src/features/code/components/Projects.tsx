import { useQuery } from '@tanstack/react-query';
import { FolderGit2 } from 'lucide-react';

import workspacesService from '@/api/workspaces';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { Spinner } from '@/components/ui/Loading';
import ProjectForm from './ProjectForm';
import ProjectList from './ProjectList';
import { PROJECTS_KEY } from '../lib/queryKeys';

export default function Projects() {
  const { data, isError, refetch } = useQuery({
    queryKey: PROJECTS_KEY,
    queryFn: () => workspacesService.listProjects(),
  });

  return (
    <div className="mx-auto w-full max-w-3xl space-y-8 px-4 py-6 md:px-6">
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
  );
}
