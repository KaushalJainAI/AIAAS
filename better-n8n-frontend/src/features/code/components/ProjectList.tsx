import { ExternalLink, Info } from 'lucide-react';
import type { CodeProject } from '@/api/workspaces';

export default function ProjectList({ projects, truncated }: { projects: CodeProject[]; truncated: boolean }) {
  return (
    <>
      <ul className="m-0 list-none divide-y divide-border overflow-hidden rounded-md border border-border p-0">
        {projects.map((p) => (
          <li key={p.id} className="bg-card px-4 py-3">
            <p className="break-words text-[13px] font-semibold">{p.name}</p>
            <a
              href={p.repo_url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-0.5 inline-flex max-w-full items-center gap-1 text-[12px] text-primary hover:underline"
            >
              <span className="min-w-0 break-all">{p.repo_url}</span>
              <ExternalLink className="h-3 w-3 shrink-0" aria-hidden />
            </a>
            <p className="mt-1 break-all font-mono text-[11px] text-muted-foreground">
              Default branch: {p.default_branch}
            </p>
          </li>
        ))}
      </ul>
      {truncated && (
        <p className="mt-3 flex items-center gap-1.5 text-[12px] text-muted-foreground">
          <Info className="h-3.5 w-3.5 shrink-0" aria-hidden />
          Showing the newest {projects.length} projects. There are more that are not listed.
        </p>
      )}
    </>
  );
}
