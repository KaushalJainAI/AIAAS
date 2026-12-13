/**
 * Your data: take it with you, or erase it (U2).
 *
 * The backend door is `core/account_views.py`: `GET /api/auth/account/
 * export/` answers the whole account as one JSON download (credential
 * secrets never included) and `DELETE /api/auth/account/` erases it —
 * `{"password": …}` where the account has a password, `{"confirm":
 * "DELETE"}` where it signed in only through a social provider. Both
 * keys may travel together, so this form always sends the typed
 * confirmation and sends the password only when one was entered.
 *
 * Deletion is irreversible, so the button stays disabled until the
 * person types DELETE exactly; there is no typed-confirmation pattern
 * elsewhere in the app to reuse (`ConfirmDialog` asks once, with no
 * typing), and one plain confirm was not friction enough for erasing
 * an account. On success the caller clears local sign-in state and
 * lands on the sign-in page — the server has already blacklisted the
 * refresh tokens.
 */
import { useState } from 'react';
import { toast } from 'sonner';
import { authService } from '../../api/auth';

function detail(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: { detail?: string } } }).response?.data;
  return data?.detail ?? fallback;
}

export default function AccountData({ onDeleted }: {
  /** The account is gone server-side: clear local state and leave. */
  onDeleted: () => Promise<void> | void;
}) {
  const [password, setPassword] = useState('');
  const [typed, setTyped] = useState('');
  const [exporting, setExporting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const input = 'w-full px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50';

  const downloadExport = async () => {
    setExporting(true); setError(null);
    try {
      const blob = await authService.exportAccount();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'account-export.json';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast.success('Your data was downloaded');
    } catch (err) {
      setError(detail(err, 'Could not download your data.'));
    } finally {
      setExporting(false);
    }
  };

  const deleteAccount = async () => {
    setDeleting(true); setError(null);
    try {
      await authService.deleteAccount({
        confirm: 'DELETE',
        ...(password ? { password } : {}),
      });
      await onDeleted();
    } catch (err) {
      setError(detail(err, 'Could not delete your account.'));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <div className="mt-10 pt-6 border-t border-border/60">
        <h4 className="text-sm font-semibold mb-2">Your data</h4>
        <p className="text-sm text-muted-foreground mb-4">
          Download everything on this account — profile, chats, agents, files
          and generations — as one JSON file. Credential secrets are never
          included.
        </p>
        <button
          type="button"
          onClick={() => void downloadExport()}
          disabled={exporting}
          className="px-4 py-2 border border-border/60 rounded-md hover:bg-muted text-sm font-medium transition-colors disabled:opacity-50"
        >
          {exporting ? 'Preparing…' : 'Download my data'}
        </button>
      </div>

      <div className="mt-10 pt-6 border-t border-border/60">
        <h4 className="text-sm font-semibold mb-2 text-destructive">Delete account</h4>
        <p className="text-sm text-muted-foreground mb-4">
          This permanently erases your account and everything it owns — chats,
          agents, files and generations. It cannot be undone. Download your
          data first if you want a copy.
        </p>
        <div className="space-y-3 max-w-md">
          <label className="block text-sm font-medium">
            Current password{' '}
            <span className="text-muted-foreground font-normal">
              (leave blank if you sign in with Google)
            </span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`${input} mt-2`}
              autoComplete="current-password"
            />
          </label>
          <label className="block text-sm font-medium">
            Type DELETE to confirm
            <input
              type="text"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              className={`${input} mt-2`}
              autoComplete="off"
            />
          </label>
          <button
            type="button"
            onClick={() => void deleteAccount()}
            disabled={typed !== 'DELETE' || deleting}
            className="px-4 py-2 bg-destructive text-destructive-foreground hover:bg-destructive/90 rounded-md text-sm font-medium transition-colors disabled:opacity-50"
          >
            {deleting ? 'Deleting…' : 'Delete my account'}
          </button>
        </div>
      </div>

      {error && <p role="alert" className="mt-4 text-sm text-destructive">{error}</p>}
    </>
  );
}
