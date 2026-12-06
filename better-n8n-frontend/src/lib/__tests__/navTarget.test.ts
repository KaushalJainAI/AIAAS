import { describe, expect, it } from 'vitest';

import { navTarget, primaryNav } from '../navigation';

const item = (label: string) => {
  const found = primaryNav.find((i) => i.label === label);
  if (!found) throw new Error(`no nav entry ${label}`);
  return found;
};

describe('navTarget', () => {
  it('sends a guest Ask to the guest chat, and a signed-in user to the app chat', () => {
    // A guest used to land on /ai-chat, which is protected, and was sent to log in.
    expect(navTarget(item('Ask'), true)).toBe('/chat');
    expect(navTarget(item('Ask'), false)).toBe('/ai-chat');
  });

  it('leaves an entry with no guest path where it is, for everyone', () => {
    expect(navTarget(item('Agents'), true)).toBe('/agents');
    expect(navTarget(item('Agents'), false)).toBe('/agents');
  });
});
