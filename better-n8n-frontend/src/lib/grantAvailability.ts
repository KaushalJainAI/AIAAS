import type { GrantCapability } from '../api/agents';

/**
 * The grants whose engine is switched off on this server, each with the
 * reason to show beside it. A grant missing from the map is available here.
 *
 * A grant the server could not run is never presented as working: the builder
 * greys its switch and says why, whatever the agent was saved with.
 */
export function grantsOffHere(
  grants: readonly GrantCapability[],
): Partial<Record<string, string>> {
  const off: Partial<Record<string, string>> = {};
  for (const grant of grants) {
    if (!grant.engine_live) {
      off[grant.key] = grant.engine_reason || 'It is not set up on this server.';
    }
  }
  return off;
}
