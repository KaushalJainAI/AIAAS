// @vitest-environment jsdom
/**
 * U3 Settings UI: "Sign out everywhere" asks once, calls the server's
 * `logout-all` door through `authService`, runs the sign-out cleanup on
 * success, and on failure says so and leaves the sessions alone.
 */
import { describe, expect, it, vi, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

const signOutEverywhere = vi.fn();
vi.mock('../../../api/auth', () => ({
  authService: { signOutEverywhere: (...a: unknown[]) => signOutEverywhere(...a) },
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import SignOutEverywhere from '../SignOutEverywhere';

afterEach(() => {
  cleanup();
  signOutEverywhere.mockReset();
});

describe('SignOutEverywhere', () => {
  it('asks before signing out, and Cancel changes nothing', () => {
    render(<SignOutEverywhere onSignedOut={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign out everywhere' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(signOutEverywhere).not.toHaveBeenCalled();
  });

  it('calls the server once and runs the local sign-out cleanup', async () => {
    signOutEverywhere.mockResolvedValue(undefined);
    const onSignedOut = vi.fn();
    render(<SignOutEverywhere onSignedOut={onSignedOut} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign out everywhere' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, sign out everywhere' }));
    await waitFor(() => expect(onSignedOut).toHaveBeenCalledTimes(1));
    expect(signOutEverywhere).toHaveBeenCalledTimes(1);
  });

  it('shows the failure and does not sign this device out', async () => {
    signOutEverywhere.mockRejectedValue({ response: { data: { detail: 'Server is busy.' } } });
    const onSignedOut = vi.fn();
    render(<SignOutEverywhere onSignedOut={onSignedOut} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign out everywhere' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, sign out everywhere' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Server is busy.');
    expect(onSignedOut).not.toHaveBeenCalled();
  });
});
