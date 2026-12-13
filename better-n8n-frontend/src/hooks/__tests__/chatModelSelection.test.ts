// @vitest-environment jsdom
import { describe as group, expect, it, beforeEach } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { useChatModelSelection } from '../useChatModelSelection';
import type { AIProvider } from '../../api/nodeService';

const PROVIDER_KEY = 'standalone_chat_llm_provider';
const MODEL_KEY = 'standalone_chat_llm_model';

function provider(slug: string, values: string[]): AIProvider {
  return {
    name: slug,
    slug,
    description: '',
    icon: '',
    has_credentials: true,
    models: values.map((value) => ({
      name: value,
      value,
      is_free: false,
      description: '',
      effort_levels: [],
      default_effort: '',
      supports_effort: false,
    })),
  };
}

const PROVIDERS = [provider('openrouter', ['openrouter/free', 'openrouter/auto'])];
const GUEST_MODELS = [
  { value: 'openrouter/free' },
  { value: 'nvidia/nemotron-3.5-lightning:free' },
];
const GUEST_MODEL_KEY = 'guest_chat_llm_model';

group('useChatModelSelection stale-id reconciliation', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('keeps a stored model the catalogue still lists', () => {
    localStorage.setItem(PROVIDER_KEY, 'openrouter');
    localStorage.setItem(MODEL_KEY, 'openrouter/auto');
    const { result } = renderHook(() =>
      useChatModelSelection({ providers: PROVIDERS, fallbackModel: 'openrouter/free' }),
    );
    expect(result.current.model).toBe('openrouter/auto');
  });

  it('prefers the platform fallback when the stored id is gone', () => {
    localStorage.setItem(PROVIDER_KEY, 'openrouter');
    localStorage.setItem(MODEL_KEY, 'gone/model');
    const { result } = renderHook(() =>
      useChatModelSelection({ providers: PROVIDERS, fallbackModel: 'openrouter/free' }),
    );
    // The backend substitutes this same id at preflight, so the picker and
    // the turn agree instead of the picker showing one model and the turn
    // running another.
    expect(result.current.model).toBe('openrouter/free');
    expect(localStorage.getItem(MODEL_KEY)).toBe('openrouter/free');
  });

  it('takes the first model when the provider does not serve the fallback', () => {
    localStorage.setItem(PROVIDER_KEY, 'openrouter');
    localStorage.setItem(MODEL_KEY, 'gone/model');
    const { result } = renderHook(() =>
      useChatModelSelection({ providers: PROVIDERS, fallbackModel: 'other/model' }),
    );
    expect(result.current.model).toBe('openrouter/free');
  });

  it('pre-selects the generally-available free model for a guest who has not picked', () => {
    const { result } = renderHook(() =>
      useChatModelSelection({ isGuest: true, providers: PROVIDERS, guestModels: GUEST_MODELS, guestPreferred: 'openrouter/free' }),
    );
    expect(result.current.provider).toBe('openrouter');
    expect(result.current.model).toBe('openrouter/free');
  });

  it('lets a guest pick a free model and remembers it under the guest key only', () => {
    const { result } = renderHook(() =>
      useChatModelSelection({ isGuest: true, providers: PROVIDERS, guestModels: GUEST_MODELS, guestPreferred: 'openrouter/free' }),
    );
    act(() => result.current.select('openrouter', 'nvidia/nemotron-3.5-lightning:free'));
    expect(result.current.model).toBe('nvidia/nemotron-3.5-lightning:free');
    expect(localStorage.getItem(GUEST_MODEL_KEY)).toBe('nvidia/nemotron-3.5-lightning:free');
    // The signed-in default is untouched by a guest's choice.
    expect(localStorage.getItem(MODEL_KEY)).toBeNull();
    expect(localStorage.getItem(PROVIDER_KEY)).toBeNull();
  });

  it('refuses a guest pick that is not a listed free model', () => {
    const { result } = renderHook(() =>
      useChatModelSelection({ isGuest: true, providers: PROVIDERS, guestModels: GUEST_MODELS, guestPreferred: 'openrouter/free' }),
    );
    act(() => result.current.select('openrouter', 'openai/gpt-4o'));
    expect(result.current.model).toBe('openrouter/free');
  });

  it('reconciles a guest pick the free list no longer offers to the preferred model', () => {
    localStorage.setItem(GUEST_MODEL_KEY, 'nvidia/nemotron-3.5-lightning-30b-a3b');
    const { result } = renderHook(() =>
      useChatModelSelection({ isGuest: true, providers: PROVIDERS, guestModels: GUEST_MODELS, guestPreferred: 'openrouter/free' }),
    );
    expect(result.current.model).toBe('openrouter/free');
    expect(localStorage.getItem(GUEST_MODEL_KEY)).toBe('openrouter/free');
  });
});
