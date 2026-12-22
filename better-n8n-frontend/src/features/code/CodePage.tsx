/**
 * `/code` — connect a GitHub repo and see your projects.
 *
 * The `/code` slash command lands here. With no workspace engine there is
 * nowhere to clone to, so the page says so and links back to chat. The engine
 * flag only says one is configured, not that it works; a broken one shows up
 * as an error when a repo is added.
 */
import { useQuery } from '@tanstack/react-query';
import { Code2 } from 'lucide-react';

import workspacesService from '@/api/workspaces';
import PageHeader from '@/components/layout/PageHeader';
import { Button } from '@/components/ui/Button';
import { Spinner } from '@/components/ui/Loading';
import NoEngine from './components/NoEngine';
import Projects from './components/Projects';

export default function CodePage() {
  const capabilities = useQuery({
    queryKey: ['workspaces', 'capabilities'],
    queryFn: () => workspacesService.capabilities(),
  });

  return (
    <div className="h-full overflow-y-auto bg-background text-foreground">
      <PageHeader title="Code" subtitle="Coding workspace" icon={Code2} />
      {capabilities.data ? (
        capabilities.data.available ? <Projects /> : <NoEngine />
      ) : capabilities.isError ? (
        <div role="alert" className="flex flex-col items-center gap-3 px-4 py-16 text-center">
          <p className="text-sm text-muted-foreground">The coding workspace could not be checked.</p>
          <Button variant="secondary" size="sm" onClick={() => void capabilities.refetch()}>
            Retry
          </Button>
        </div>
      ) : (
        <div className="flex justify-center py-16 text-muted-foreground">
          <Spinner size="lg" />
        </div>
      )}
    </div>
  );
}
