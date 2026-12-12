/**
 * The schedules list says when the server cut it short. The server answers a
 * capped list with `{results, truncated, limit}` and a complete one with a bare
 * array; the API layer must keep that difference, or the page cannot say that
 * some schedules are missing.
 */
import { describe, expect, it, vi, afterEach } from 'vitest';
import apiClient from '../client';
import triggersService from '../triggers';

describe('triggersService.listPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('reports truncation and the limit when the server caps the list', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: { results: [{ id: 1 }], truncated: true, limit: 200 },
    });

    const page = await triggersService.listPage();

    expect(page.triggers).toEqual([{ id: 1 }]);
    expect(page.truncated).toBe(true);
    expect(page.limit).toBe(200);
  });

  it('reports a complete bare-array list as not truncated', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: [{ id: 1 }, { id: 2 }] });

    const page = await triggersService.listPage();

    expect(page.triggers).toHaveLength(2);
    expect(page.truncated).toBe(false);
    expect(page.limit).toBeNull();
  });

  it('keeps list() returning the bare array for existing callers', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: { results: [{ id: 3 }], truncated: true, limit: 200 },
    });

    await expect(triggersService.list()).resolves.toEqual([{ id: 3 }]);
  });
});
