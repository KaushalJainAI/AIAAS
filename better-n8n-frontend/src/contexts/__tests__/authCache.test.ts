import { describe, expect, it, vi } from 'vitest';

import { clearAccountQueries } from '../../lib/accountData';

// W1: the previous account's cached queries must not survive a sign-in
// (or a 401) into the next account's session.
describe('clearAccountQueries (W1)', () => {
  it('removes every query except authProfile and nulls the profile', () => {
    const removed: Array<(q: { queryKey: readonly unknown[] }) => boolean> = [];
    const client = {
      removeQueries: vi.fn((filters: { predicate: (q: { queryKey: readonly unknown[] }) => boolean }) => {
        removed.push(filters.predicate);
      }),
      setQueryData: vi.fn(),
    };

    clearAccountQueries(client);

    expect(client.removeQueries).toHaveBeenCalledOnce();
    const predicate = removed[0];
    expect(predicate({ queryKey: ['authProfile'] })).toBe(false);
    expect(predicate({ queryKey: ['chatSession', 'abc'] })).toBe(true);
    expect(predicate({ queryKey: ['hitl'] })).toBe(true);
    expect(client.setQueryData).toHaveBeenCalledWith(['authProfile'], null);
  });
});
