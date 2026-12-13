/**
 * "Verify your email" banner (U5). Shown across the signed-in shell while the
 * account's address is unproven (`user.email_verified === false`). Signing in
 * and chat keep working; the banner says what is held back until the link is
 * opened: sending messages, publishing a page or dashboard outside the
 * platform, sharing a knowledge base with an organisation and inviting people.
 *
 * Resend asks the server for a fresh link (throttled to 5 an hour). Dismiss
 * hides it for this browser session only, so it comes back on the next visit.
 * Until the profile says otherwise, a missing `email_verified` shows nothing.
 */
import { useState } from 'react';
import { toast } from 'sonner';
import { authService } from '../../api/auth';
import { useAuth } from '../../contexts/authState';

const DISMISS_KEY = 'aiaas.verifyEmailBanner.dismissed';

function detail(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: { detail?: string } } }).response?.data;
  return data?.detail ?? fallback;
}

export default function VerifyEmailBanner() {
  const { user, refreshUser } = useAuth();
  const [dismissed, setDismissed] = useState(() => sessionStorage.getItem(DISMISS_KEY) === '1');
  const [sending, setSending] = useState(false);

  if (!user || user.email_verified !== false || dismissed) return null;

  const resend = async () => {
    setSending(true);
    try {
      const result = await authService.resendVerification();
      if (result.verified) {
        await refreshUser();
        return;
      }
      toast.success(`We sent a link to ${user.email}. It works for 48 hours.`);
    } catch (err) {
      toast.error(detail(err, 'The link could not be sent. Try again in a few minutes.'));
    } finally {
      setSending(false);
    }
  };

  const dismiss = () => {
    sessionStorage.setItem(DISMISS_KEY, '1');
    setDismissed(true);
  };

  return (
    <div
      role="status"
      className="flex flex-wrap items-center gap-3 border-b border-border/60 bg-muted/60 px-4 py-2 text-sm"
    >
      <p className="flex-1 min-w-0">
        <span className="font-medium">Verify your email</span>
        <span className="text-muted-foreground">
          {' '}— open the link we sent to {user.email} to send messages, share pages outside the platform,
          share knowledge with an organisation or invite people.
        </span>
      </p>
      <button
        type="button"
        onClick={resend}
        disabled={sending}
        className="px-3 py-1 rounded-md border border-border/60 hover:bg-background transition-colors disabled:opacity-50"
      >
        {sending ? 'Sending…' : 'Resend'}
      </button>
      <button
        type="button"
        onClick={dismiss}
        aria-label="Dismiss"
        className="px-2 py-1 text-muted-foreground hover:text-foreground"
      >
        Dismiss
      </button>
    </div>
  );
}
