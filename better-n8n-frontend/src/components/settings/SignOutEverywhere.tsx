/**
 * Sign out everywhere (U3): end every session of this account, this device
 * included. The server bumps the revocation cutoff and blacklists every
 * outstanding refresh token (`POST /api/auth/logout-all/`), so a copy of the
 * account open on a lost phone stops working on its next request.
 *
 * API keys are not part of this: they survive sign-out by owner decision
 * (2026-12-12) and are revoked one by one on the API Keys screen.
 *
 * A failure is shown and the sessions are left as they were, because a
 * sign-out that did not happen must not look like one that did. On success
 * the caller runs the ordinary sign-out cleanup and lands on sign-in.
 */
import { useState } from 'react';
import { toast } from 'sonner';
import { authService } from '../../api/auth';

function detail(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: { detail?: string } } }).response?.data;
  return data?.detail ?? fallback;
}

export default function SignOutEverywhere({ onSignedOut }: {
  /** This device's sessions are over too: clear local state and leave. */
  onSignedOut: () => Promise<void> | void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await authService.signOutEverywhere();
      toast.success('Signed out on every device');
      await onSignedOut();
    } catch (err) {
      setError(detail(err, 'Could not sign out everywhere. Your other sessions are unchanged; try again.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <h4 className="text-sm font-semibold mb-2">Sign out everywhere</h4>
      <p className="text-sm text-muted-foreground mb-4">
        End every session of this account, on every phone and browser, this one included.
        Your API keys are not affected.
      </p>
      {!confirming ? (
        <button
          type="button"
          onClick={() => setConfirming(true)}
          className="flex items-center gap-2 px-4 py-2 bg-secondary text-secondary-foreground hover:bg-secondary/80 transition-colors duration-200 rounded-md font-medium border border-border/60"
        >
          Sign out everywhere
        </button>
      ) : (
        <div className="space-y-3">
          <p className="text-sm">Sign out of every session now?</p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={run}
              disabled={busy}
              className="px-4 py-2 bg-destructive text-destructive-foreground rounded-md hover:bg-destructive/90 transition-colors disabled:opacity-50"
            >
              {busy ? 'Signing out…' : 'Yes, sign out everywhere'}
            </button>
            <button
              type="button"
              onClick={() => setConfirming(false)}
              disabled={busy}
              className="px-4 py-2 border border-border/60 rounded-md hover:bg-muted transition-colors"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-destructive mt-3">{error}</p>}
    </div>
  );
}
