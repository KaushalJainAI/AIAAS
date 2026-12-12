/**
 * A grant whose engine is off on the server must not be presented as working in
 * the builder. The server's own reason goes with it.
 */
import { describe, expect, it } from 'vitest';
import type { GrantCapability } from '../../api/agents';
import { grantsOffHere } from '../grantAvailability';

function grant(key: string, engine_live: boolean, engine_reason?: string): GrantCapability {
  return {
    key,
    tools: [],
    scope: null,
    engine_live,
    ...(engine_reason ? { engine_reason } : {}),
    risk: '',
    served: true,
  };
}

describe('grantsOffHere', () => {
  it('lists the grants whose engine is off, with the reason the server gave', () => {
    const off = grantsOffHere([
      grant('webSearch', true),
      grant('browser', false, 'No browser is configured on this platform (BROWSER_ENGINE=none).'),
      grant('shell', false, 'No workspace engine is configured (WORKSPACE_ENGINE=none).'),
    ]);

    expect(off).toEqual({
      browser: 'No browser is configured on this platform (BROWSER_ENGINE=none).',
      shell: 'No workspace engine is configured (WORKSPACE_ENGINE=none).',
    });
    expect(off.webSearch).toBeUndefined();
  });

  it('gives a reason even when the server sent none', () => {
    expect(grantsOffHere([grant('esign', false)])).toEqual({
      esign: 'It is not set up on this server.',
    });
  });

  it('is empty when every engine is live', () => {
    expect(grantsOffHere([grant('browser', true)])).toEqual({});
  });
});
