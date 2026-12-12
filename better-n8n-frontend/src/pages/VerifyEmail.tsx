/**
 * `/verify-email?token=…` — the page the verification email opens (U5).
 *
 * It POSTs the token once to `/api/auth/email/verify/`. The server's GET is not
 * used here: a mail scanner that prefetches links must not verify anyone. The
 * token is the credential, so the page works signed in or out; when someone is
 * signed in, their profile is refetched so the banner goes away at once.
 */
import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';
import { authService } from '../api/auth';

type Phase = 'working' | 'done' | 'failed';

function detail(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: { detail?: string } } }).response?.data;
  return data?.detail ?? fallback;
}

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const queryClient = useQueryClient();
  const [phase, setPhase] = useState<Phase>(token ? 'working' : 'failed');
  const [message, setMessage] = useState(
    token ? '' : 'This link is incomplete. Open the link from your email again.',
  );
  // StrictMode runs effects twice in development; one POST is enough.
  const started = useRef(false);

  useEffect(() => {
    if (started.current || !token) return;
    started.current = true;
    authService
      .verifyEmail(token)
      .then(() => {
        setPhase('done');
        setMessage('Your email address is verified. You can now send messages, share pages outside the platform, share knowledge with an organisation and invite people.');
        void queryClient.invalidateQueries({ queryKey: ['authProfile'] });
      })
      .catch((err: unknown) => {
        setPhase('failed');
        setMessage(detail(err, 'This link could not be used. Ask for a new one from the banner at the top of the app.'));
      });
  }, [token, queryClient]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background text-foreground p-6">
      <div className="w-full max-w-md rounded-md border border-border/60 bg-card p-6 space-y-4">
        <h1 className="text-lg font-semibold">Verify your email</h1>
        {phase === 'working' && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="w-4 h-4 animate-spin" /> Checking your link…
          </p>
        )}
        {phase === 'done' && (
          <p role="status" className="flex items-start gap-2 text-sm">
            <CheckCircle2 className="w-4 h-4 mt-0.5 text-primary shrink-0" /> {message}
          </p>
        )}
        {phase === 'failed' && (
          <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" /> {message}
          </p>
        )}
        <Link to="/ai-chat" className="text-sm underline underline-offset-4">Go to the app</Link>
      </div>
    </div>
  );
}
