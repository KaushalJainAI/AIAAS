/**
 * Model usage over the last 30 days: one table by model, one by day.
 *
 * `GET /api/logs/usage/` counts every call the account made: chat answers,
 * agent model calls, and generated media (images, videos, audio). Money comes
 * back as strings and is shown as rupees and dollars. A row whose cost is not
 * fully billed says so in its tooltip, and failed attempts sit in their own
 * columns, because a failed call still cost what it cost.
 */
import { useQuery } from '@tanstack/react-query';
import { BarChart3 } from 'lucide-react';
import { logsService, type UsageFigures } from '../../api';

const DAYS = 30;

const SOURCE_NOTE: Record<string, string> = {
  billed: 'Billed by the provider.',
  estimated: 'Estimated from list prices; the provider did not report every charge.',
  unpriced: 'Part of this has no price on record, so the total is a floor.',
};

function rupees(value: string | undefined): string {
  const n = Number(value ?? 0);
  return `₹${n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function dollars(value: string | undefined): string {
  const n = Number(value ?? 0);
  return `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
}

function count(n: number): string {
  return n.toLocaleString('en-IN');
}

function Cost({ row }: { row: UsageFigures }) {
  return (
    <span title={SOURCE_NOTE[row.cost_source] ?? undefined} className="tabular-nums">
      {rupees(row.cost_inr)}
      <span className="text-muted-foreground"> · {dollars(row.cost_usd)}</span>
    </span>
  );
}

function FailedCell({ row }: { row: UsageFigures }) {
  if (!row.failed_attempts) return <span className="text-muted-foreground">—</span>;
  return (
    <span className="tabular-nums" title="Calls that did not produce their output. Their cost is included in the cost column.">
      {count(row.failed_attempts)}
      <span className="text-muted-foreground"> · {rupees(row.failed_cost_inr)}</span>
    </span>
  );
}

export default function UsageTable() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['usage', DAYS],
    queryFn: () => logsService.getUsage(DAYS),
    staleTime: 60 * 1000,
  });

  if (isLoading) {
    return <div className="p-6 rounded-lg border border-border bg-card text-sm text-muted-foreground">Loading usage…</div>;
  }
  if (isError || !data) {
    return <div className="p-6 rounded-lg border border-border bg-card text-sm text-muted-foreground">Usage could not be loaded.</div>;
  }

  const t = data.totals;
  const empty = t.calls === 0 && t.images + t.videos + t.audio === 0;

  return (
    <div className="p-6 rounded-lg border border-border bg-card space-y-5">
      <div className="flex items-center gap-4">
        <div className="p-2.5 bg-secondary rounded-lg border border-border">
          <BarChart3 className="w-5 h-5 text-muted-foreground" />
        </div>
        <div>
          <p className="text-sm font-medium text-muted-foreground">Usage, last {DAYS} days</p>
          <h3 className="text-xl font-bold tabular-nums">
            {rupees(t.cost_inr)} <span className="text-sm font-normal text-muted-foreground">· {dollars(t.cost_usd)}</span>
          </h3>
        </div>
      </div>

      {empty ? (
        <p className="text-sm text-muted-foreground">Nothing has been used in this period.</p>
      ) : (
        <>
          <section aria-label="Usage by model" className="overflow-x-auto">
            <h4 className="text-sm font-semibold mb-2">By model</h4>
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th className="py-1.5 pr-3 font-medium">Model</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Calls</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Tokens in / out</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Images</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Videos</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Audio</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Cost</th>
                  <th className="py-1.5 font-medium text-right">Failed</th>
                </tr>
              </thead>
              <tbody>
                {data.by_model.map((row) => (
                  <tr key={row.model} className="border-t border-border">
                    <td className="py-1.5 pr-3 font-mono text-xs break-all">{row.model === 'unknown' ? 'Unknown model' : row.model}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.calls)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.input_tokens)} / {count(row.output_tokens)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.images)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.videos)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.audio)}</td>
                    <td className="py-1.5 pr-3 text-right"><Cost row={row} /></td>
                    <td className="py-1.5 text-right"><FailedCell row={row} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data.by_model_truncated && (
              <p className="mt-2 text-xs text-muted-foreground">Showing the costliest models only.</p>
            )}
          </section>

          <section aria-label="Usage by day" className="overflow-x-auto">
            <h4 className="text-sm font-semibold mb-2">By day</h4>
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th className="py-1.5 pr-3 font-medium">Day</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Calls</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Tokens in / out</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Images · Videos · Audio</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Cost</th>
                  <th className="py-1.5 font-medium text-right">Failed</th>
                </tr>
              </thead>
              <tbody>
                {data.by_day.map((row) => (
                  <tr key={row.date} className="border-t border-border">
                    <td className="py-1.5 pr-3 tabular-nums">{row.date}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.calls)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.input_tokens)} / {count(row.output_tokens)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{count(row.images)} · {count(row.videos)} · {count(row.audio)}</td>
                    <td className="py-1.5 pr-3 text-right"><Cost row={row} /></td>
                    <td className="py-1.5 text-right"><FailedCell row={row} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <p className="text-xs text-muted-foreground">
            Rupees are converted from dollars at the current rate. Media charges are rounded up per call.
          </p>
        </>
      )}
    </div>
  );
}
