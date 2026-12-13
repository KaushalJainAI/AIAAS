// @vitest-environment jsdom
/**
 * U2 Settings UI: export your data (a JSON download) and delete your
 * account (password where the account has one, typed DELETE always).
 * The bodies are the backend's exact contract (`core/account_views.py`):
 * `{"password": …}` for password accounts, `{"confirm": "DELETE"}` for
 * social-only ones — both keys may travel together.
 */
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

const exportAccount = vi.fn();
const deleteAccount = vi.fn();
vi.mock('../../../api/auth', () => ({
  authService: {
    exportAccount: (...a: unknown[]) => exportAccount(...a),
    deleteAccount: (...a: unknown[]) => deleteAccount(...a),
  },
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import AccountData from '../AccountData';

afterEach(cleanup);

let anchorClick: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  exportAccount.mockReset().mockResolvedValue(new Blob(['{"ok":true}'], { type: 'application/json' }));
  deleteAccount.mockReset().mockResolvedValue(undefined);
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: vi.fn(() => 'blob:account-export'),
    revokeObjectURL: vi.fn(),
  });
  anchorClick = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => {
  anchorClick.mockRestore();
  vi.unstubAllGlobals();
});

describe('AccountData (U2)', () => {
  it('downloads the export as account-export.json', async () => {
    render(<AccountData onDeleted={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: /download my data/i }));
    await waitFor(() => expect(exportAccount).toHaveBeenCalledTimes(1));
    expect(URL.createObjectURL).toHaveBeenCalled();
    expect(anchorClick).toHaveBeenCalled();
  });

  it('keeps delete disabled until DELETE is typed exactly', () => {
    render(<AccountData onDeleted={vi.fn()} />);
    const button = screen.getByRole('button', { name: /delete my account/i }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/type DELETE/i), { target: { value: 'delete' } });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/type DELETE/i), { target: { value: 'DELETE' } });
    expect(button.disabled).toBe(false);
  });

  it('sends password + confirm for a password account, then reports deletion', async () => {
    const onDeleted = vi.fn();
    render(<AccountData onDeleted={onDeleted} />);
    fireEvent.change(screen.getByLabelText(/current password/i), { target: { value: 'pw-1' } });
    fireEvent.change(screen.getByLabelText(/type DELETE/i), { target: { value: 'DELETE' } });
    fireEvent.click(screen.getByRole('button', { name: /delete my account/i }));
    await waitFor(() => expect(deleteAccount).toHaveBeenCalledTimes(1));
    expect(deleteAccount).toHaveBeenCalledWith({ password: 'pw-1', confirm: 'DELETE' });
    await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1));
  });

  it('sends only confirm for a social-only account (no password)', async () => {
    const onDeleted = vi.fn();
    render(<AccountData onDeleted={onDeleted} />);
    fireEvent.change(screen.getByLabelText(/type DELETE/i), { target: { value: 'DELETE' } });
    fireEvent.click(screen.getByRole('button', { name: /delete my account/i }));
    await waitFor(() => expect(deleteAccount).toHaveBeenCalledWith({ confirm: 'DELETE' }));
    await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1));
  });

  it('shows the server refusal and does not report deletion', async () => {
    deleteAccount.mockRejectedValue({
      response: { data: { detail: 'Enter your current password to delete your account.' } },
    });
    const onDeleted = vi.fn();
    render(<AccountData onDeleted={onDeleted} />);
    fireEvent.change(screen.getByLabelText(/type DELETE/i), { target: { value: 'DELETE' } });
    fireEvent.click(screen.getByRole('button', { name: /delete my account/i }));
    expect((await screen.findByRole('alert')).textContent).toContain(
      'Enter your current password to delete your account.');
    expect(onDeleted).not.toHaveBeenCalled();
  });
});
