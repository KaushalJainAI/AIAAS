// @vitest-environment jsdom
/**
 * U5 banner: shown only while the profile says the address is unproven, Resend
 * asks the server for a fresh link, and Dismiss hides it for the session.
 */
import { describe, expect, it, vi, afterEach, beforeEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

const resendVerification = vi.fn();
vi.mock('../../../api/auth', () => ({
  authService: { resendVerification: (...a: unknown[]) => resendVerification(...a) },
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

let mockUser: { email: string; email_verified?: boolean } | null = null;
const refreshUser = vi.fn();
vi.mock('../../../contexts/authState', () => ({
  useAuth: () => ({ user: mockUser, refreshUser }),
}));

import VerifyEmailBanner from '../VerifyEmailBanner';

beforeEach(() => {
  sessionStorage.clear();
  resendVerification.mockReset();
  refreshUser.mockReset();
});
afterEach(cleanup);

describe('VerifyEmailBanner', () => {
  it('shows nothing for a verified account or when the field is unknown', () => {
    mockUser = { email: 'a@example.com', email_verified: true };
    const { container, rerender } = render(<VerifyEmailBanner />);
    expect(container.textContent).toBe('');
    mockUser = { email: 'a@example.com' };
    rerender(<VerifyEmailBanner />);
    expect(container.textContent).toBe('');
  });

  it('tells an unverified account what is held back, and Resend sends a link', async () => {
    mockUser = { email: 'new@example.com', email_verified: false };
    resendVerification.mockResolvedValue({ verified: false, sent: true });
    render(<VerifyEmailBanner />);
    expect(screen.getByText('Verify your email')).toBeTruthy();
    expect(screen.getByText(/send messages, share pages outside the platform/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Resend' }));
    await waitFor(() => expect(resendVerification).toHaveBeenCalledTimes(1));
  });

  it('Dismiss hides it for this session', () => {
    mockUser = { email: 'new@example.com', email_verified: false };
    const { container } = render(<VerifyEmailBanner />);
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(container.textContent).toBe('');
    expect(sessionStorage.getItem('aiaas.verifyEmailBanner.dismissed')).toBe('1');
  });
});
