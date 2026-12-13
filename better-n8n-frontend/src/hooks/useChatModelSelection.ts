/**
 * Which LLM the standalone chat talks to, and the dropdown that changes it.
 *
 * Pulled out of `StandaloneChat` where the load-preferences effect had also
 * acquired an unrelated click-outside listener, so neither could be changed
 * without reasoning about the other. They are separate effects here.
 *
 * The choice is restored unconditionally from localStorage: it is a display
 * preference, not an entitlement. Whether the chosen pair can actually run is
 * the server's question, and it answers it at preflight with a typed error
 * rather than letting the turn start — so gating the *restore* on credentials
 * only ever discarded a valid choice.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { AIProvider } from '../api/nodeService';

const PROVIDER_KEY = 'standalone_chat_llm_provider';
const MODEL_KEY = 'standalone_chat_llm_model';
/** A guest's own pick, kept apart from the signed-in keys above: choosing a
 *  free model as a guest must not change the model a later sign-in starts on. */
const GUEST_MODEL_KEY = 'guest_chat_llm_model';

/**
 * Where a new chat starts, mirroring the `ChatSession` column defaults.
 *
 * Repointed from NVIDIA to OpenRouter's free router on 2026-09-03: every
 * `nvidia/*` row in the catalogue answers 410 upstream, so the previous default
 * named a model that could not answer. The router is the one id that keeps
 * working as individual models are retired, because *which* model serves it is
 * decided upstream per request rather than pinned here.
 *
 * It needs an OpenRouter key — the user's own, or `OPENROUTER_API_KEY` as a
 * platform key. That is a narrower gap than the one it replaces: a missing key
 * is fixable, a dead catalogue is not.
 */
export const DEFAULT_PROVIDER = 'openrouter';
export const DEFAULT_MODEL = 'openrouter/free';

/**
 * What guest mode runs on, mirroring `Backend/chat/guest/runtime.py`: the
 * OpenRouter provider, and `GUEST_MODEL` is the generally-available free
 * router pre-selected until a guest picks another free model or the guest
 * list names a different preferred pick. Unlike the old pin, the guest's
 * choice is real — it is sent on the turn and the backend honours it after
 * checking it is one of the free models.
 */
export const GUEST_PROVIDER = 'openrouter';
export const GUEST_MODEL = 'openrouter/free';

interface Options {
  /** Guests pick only among `guestModels` (free OpenRouter models). */
  isGuest?: boolean;
  /** Provider list from `useAIModels`; used to validate the stored model. */
  providers: AIProvider[];
  /** Platform fallback model value; preferred when the stored id is gone. */
  fallbackModel?: string;
  /** Free models a guest may pick, from `useGuestFreeModels`. */
  guestModels?: { value: string }[];
  /** The generally-available pick («preferred» on the guest list). */
  guestPreferred?: string;
}

export function useChatModelSelection({ isGuest = false, providers, fallbackModel, guestModels, guestPreferred }: Options) {
  /**
   * Restore the user's last chosen model.
   *
   * This used to be gated on the account having at least one valid credential,
   * which meant the common case — a user on the server-side NVIDIA key — had
   * their choice silently discarded on every reload. The stored pair is now
   * always restored; an id the provider no longer offers is caught by the
   * validation effect below, which is the check that actually matters.
   *
   * Read in a lazy initialiser rather than an effect. `localStorage` is
   * synchronous, so there was never anything to wait for — but the effect made
   * it *look* asynchronous, which is why `isChecking` existed and why
   * `StandaloneChat` rendered a full-screen spinner for exactly one frame on
   * every mount. Reading it during the first render removes the flash, the
   * extra render pass, and the state that coordinated them.
   * (`react-hooks/set-state-in-effect` is what flagged it.)
   */
  const stored = (key: string, fallback: string) => {
    try {
      return localStorage.getItem(key) || fallback;
    } catch {
      // Private mode and "block site data" both throw on access.
      return fallback;
    }
  };

  const [provider, setProvider] = useState(
    () => (isGuest ? GUEST_PROVIDER : stored(PROVIDER_KEY, DEFAULT_PROVIDER)),
  );
  const [model, setModel] = useState(
    () => (isGuest ? stored(GUEST_MODEL_KEY, GUEST_MODEL) : stored(MODEL_KEY, DEFAULT_MODEL)),
  );
  const [isDropdownOpen, setDropdownOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const dropdownRef = useRef<HTMLDivElement>(null);

  // A lazy initialiser runs once, so the guest flag flipping after mount — the
  // moment auth resolves — still has to be handled. Adjusting during render is
  // React's documented answer for "reset state when a prop changes"; the
  // discarded render is never committed.
  const [wasGuest, setWasGuest] = useState(isGuest);
  if (wasGuest !== isGuest) {
    setWasGuest(isGuest);
    setProvider(isGuest ? GUEST_PROVIDER : stored(PROVIDER_KEY, DEFAULT_PROVIDER));
    setModel(isGuest ? stored(GUEST_MODEL_KEY, GUEST_MODEL) : stored(MODEL_KEY, DEFAULT_MODEL));
  }

  // Close the dropdown on any click outside it.
  useEffect(() => {
    if (!isDropdownOpen) return;
    const onMouseDown = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', onMouseDown);
    return () => document.removeEventListener('mousedown', onMouseDown);
  }, [isDropdownOpen]);

  // A stored model may no longer be offered by its provider; fall back to the
  // provider's first model rather than sending an id the backend will reject.
  //
  // This one stays an effect, and the rule is suppressed rather than satisfied.
  // `react-hooks/set-state-in-effect` is aimed at effects that compute state
  // already derivable during render; this is the other kind — it reconciles
  // stored state against a catalogue that arrives from the server *after*
  // mount, and it writes `localStorage`. Both halves are synchronisation with
  // an external system, which is what an effect is for. Deriving it during
  // render is not available either: `model` is user-editable through `select`
  // and `adopt`, so a derived value would overwrite the choice it is meant to
  // validate.
  useEffect(() => {
    if (isGuest || !providers.length) return;
    const current = providers.find((p) => p.slug === provider);
    if (!current || !current.models.length) return;
    if (current.models.some((m) => m.value === model)) return;

    // Prefer the platform fallback when this provider serves it — it is the
    // id the backend substitutes at preflight anyway, so the picker and the
    // turn agree. Otherwise the provider's first model, as before.
    const fallback = fallbackModel && current.models.some((m) => m.value === fallbackModel)
      ? fallbackModel
      : current.models[0].value;
    // See the note above: this is reconciliation with the server's catalogue,
    // not state that could have been derived during render.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setModel(fallback);
    localStorage.setItem(MODEL_KEY, fallback);
  }, [isGuest, providers, provider, model, fallbackModel]);

  // The guest counterpart of the reconciliation above: once the free list
  // arrives, a stored pick it no longer offers (retired upstream, or a
  // pre-free-model session naming the old NVIDIA pin) is replaced with the
  // preferred generally-available model, and persisted as the guest pick.
  useEffect(() => {
    if (!isGuest || !guestModels?.length) return;
    if (guestModels.some((m) => m.value === model)) return;
    const next = guestPreferred && guestModels.some((m) => m.value === guestPreferred)
      ? guestPreferred
      : guestModels[0].value;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setModel(next);
    localStorage.setItem(GUEST_MODEL_KEY, next);
  }, [isGuest, guestModels, guestPreferred, model]);

  /** Persists the choice locally; the caller syncs it to the session. */
  const select = useCallback((nextProvider: string, nextModel: string) => {
    if (isGuest) {
      // Only a listed free model may be picked; the provider is always
      // OpenRouter for guests, whatever the caller passed.
      if (guestModels?.length && !guestModels.some((m) => m.value === nextModel)) return;
      localStorage.setItem(GUEST_MODEL_KEY, nextModel);
      setProvider(GUEST_PROVIDER);
      setModel(nextModel);
      setDropdownOpen(false);
      return;
    }
    localStorage.setItem(PROVIDER_KEY, nextProvider);
    localStorage.setItem(MODEL_KEY, nextModel);
    setProvider(nextProvider);
    setModel(nextModel);
    setDropdownOpen(false);
  }, [isGuest, guestModels]);

  /**
   * Adopts the pair stored on a loaded session. Deliberately does not write
   * localStorage: opening an old chat should not change the user's default.
   * For a guest session the provider is always OpenRouter and a model that
   * is not (or no longer) guest-free is ignored — the validation effect
   * above lands the picker on the preferred free model instead.
   */
  const adopt = useCallback((nextProvider: string, nextModel: string) => {
    if (isGuest) {
      if (guestModels?.length && !guestModels.some((m) => m.value === nextModel)) return;
      setProvider(GUEST_PROVIDER);
      setModel(nextModel);
      return;
    }
    setProvider(nextProvider);
    setModel(nextModel);
  }, [isGuest, guestModels]);

  return {
    provider,
    model,
    setProvider,
    isDropdownOpen,
    setDropdownOpen,
    searchQuery,
    setSearchQuery,
    dropdownRef,
    select,
    adopt,
  };
}
