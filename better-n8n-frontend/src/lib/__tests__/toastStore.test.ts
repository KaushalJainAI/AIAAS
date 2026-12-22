import { beforeEach, describe, expect, it, vi } from 'vitest';

const sonner = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  warning: vi.fn(),
  info: vi.fn(),
}));

vi.mock('sonner', () => ({ toast: sonner }));

import { toast } from '../toastStore';

describe('toast helper', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it.each(['success', 'error', 'warning', 'info'] as const)(
    '%s hands the title and description to sonner, where Toaster renders it',
    (kind) => {
      toast[kind]('Saved', 'Your file is up to date');
      expect(sonner[kind]).toHaveBeenCalledWith('Saved', {
        description: 'Your file is up to date',
      });
    },
  );

  it('passes an undefined description when none is given', () => {
    toast.error('Upload failed');
    expect(sonner.error).toHaveBeenCalledWith('Upload failed', {
      description: undefined,
    });
  });
});
