import { useState, useEffect, useRef } from 'react';
import { apiErrorMessage } from '../lib/apiError';
import { usePersistedState } from '../hooks/usePersistedState';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Settings as SettingsIcon,
  User,
  Bell,
  // Shield,
  // MVP: unused while the Security tab is hidden,
  Palette,
  Code,
  ChevronLeft,
  ChevronRight,
  Moon,
  Sun,
  Monitor,
  BarChart3,
  CreditCard,
  Check,
  LogOut,
  RefreshCw,
  Loader2,
  Bookmark,
  Workflow,
} from 'lucide-react';
import { cn } from '../lib/utils';
import InsightsDashboard from '../components/billing/InsightsDashboard';
import SpendSummary from '../components/billing/SpendSummary';
import UsageTable from '../components/billing/UsageTable';
import ChangeEmail from '../components/settings/ChangeEmail';
import AccountData from '../components/settings/AccountData';
import SignOutEverywhere from '../components/settings/SignOutEverywhere';
import { useTheme } from '../hooks/useTheme';
import { useIsDesktop } from '../hooks/useIsDesktop';
import { useAuth } from '../contexts/authState';
import { authService } from '../api/auth';
import nodeService from '../api/nodeService';
import Select from '../components/ui/Select';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import NotificationsTab from '../components/settings/NotificationsTab';
import MemoryTab from '../components/settings/MemoryTab';
import OrchestratorTab from '../components/settings/OrchestratorTab';
import DecisionModelPicker from '../components/settings/DecisionModelPicker';
import { useAIModels } from '../hooks/useAIModels';
import {
  DEFAULT_EFFORT, EFFORT_LABELS, effortLevelsFor, nearestEffort,
} from '../hooks/useEffortSelection';
import { DEFAULT_PROVIDER, DEFAULT_MODEL } from '../hooks/useChatModelSelection';
import { TTS_MODELS, ttsVoices } from '../lib/tts';
import { allZones, localZone } from '../lib/cron';
import { toast } from 'sonner';

/** Languages the backend accepts (`core/preferences.py::LANGUAGES`), by code.
 *  The page used to store names ("English") while the column defaulted to a
 *  code ("en"), and the model path read neither. */
const LANGUAGE_OPTIONS = [
  { value: 'en', label: 'English' },
  { value: 'es', label: 'Spanish' },
  { value: 'de', label: 'German' },
  { value: 'fr', label: 'French' },
  { value: 'hi', label: 'Hindi' },
  { value: 'pt', label: 'Portuguese' },
  { value: 'it', label: 'Italian' },
  { value: 'ja', label: 'Japanese' },
];

/** A stored value in either spelling, as the code the picker uses. */
function languageCode(stored: string | undefined): string {
  const text = (stored ?? '').trim().toLowerCase();
  const hit = LANGUAGE_OPTIONS.find(
    (o) => o.value === text || o.label.toLowerCase() === text,
  );
  return hit?.value ?? 'en';
}

type SettingsTab = 'general' | 'account' | 'orchestrator' | 'notifications' | 'memory' | 'organization' | 'security' | 'appearance' | 'api' | 'insights' | 'billing';

/** Sections a `?tab=` link may open. `organization` is not in the nav; it redirects to Team. */
const LINKABLE_TABS: readonly string[] = ['general', 'account', 'orchestrator', 'insights', 'billing', 'notifications', 'memory', 'organization', 'appearance', 'api'];


/**
 * The settings form's shape. It was `any`, which meant a typo in a field name
 * — in the initial value, the `user` sync below, or a `name` attribute — was a
 * silent no-op rather than a compile error.
 */
interface SettingsForm {
  instance_name: string;
  timezone: string;
  language: string;
  display_name: string;
  bio: string;
  first_name: string;
  last_name: string;
  email: string;
  llm_provider: string;
  llm_model: string;
  llm_effort: string;
  default_temperature: number;
  tts_model: string;
  tts_voice: string;
  decision_provider: string;
  decision_model: string;
  default_autonomy: string;
}

/**
 * A small picture of one theme, drawn in neutrals so it reads the same in
 * either mode. "System" is the two halves side by side.
 */
function ThemePreview({ mode }: { mode: 'light' | 'dark' | 'system' }) {
  const surface = (dark: boolean) => (
    <span className={`flex flex-1 flex-col gap-1.5 p-2 ${dark ? 'bg-zinc-900' : 'bg-white'}`}>
      <span className={`h-1.5 w-2/3 rounded ${dark ? 'bg-zinc-600' : 'bg-zinc-300'}`} />
      <span className={`h-1.5 w-1/2 rounded ${dark ? 'bg-zinc-700' : 'bg-zinc-200'}`} />
      <span className="mt-auto h-2 w-2 rounded-full bg-primary" />
    </span>
  );
  return (
    <span aria-hidden className="flex h-16 w-full overflow-hidden rounded border border-border">
      {mode === 'system' ? (
        <>
          {surface(false)}
          {surface(true)}
        </>
      ) : (
        surface(mode === 'dark')
      )}
    </span>
  );
}

export default function Settings() {
  const [persistedTab, setActiveTab] = usePersistedState<SettingsTab>('settings.tab', 'general');
  const [searchParams, setSearchParams] = useSearchParams();
  const isDesktop = useIsDesktop();
  // Phones: the section lives in `?tab=`, so the browser Back button returns to
  // the list and a link opens its section. `null` means the list. Desktop keeps
  // its persisted last tab, as before.
  const urlTab = searchParams.get('tab');
  const phoneTab = urlTab && LINKABLE_TABS.includes(urlTab) ? (urlTab as SettingsTab) : null;
  const activeTab: SettingsTab | null = isDesktop ? persistedTab : phoneTab;
  const onPhoneList = activeTab === null;
  // `?tab=` deep-links a tab (the retired /insights route lands here, and the
  // Cmd+K menu links each section). On desktop it is consumed whenever it
  // appears, not only on mount, so a link followed while already on Settings
  // still switches the tab: an unknown value is ignored, and the param is
  // replaced away so a reload keeps the user's own last tab, not the link's.
  // Phones read it in place (above) and leave it in the URL.
  useEffect(() => {
    if (isDesktop && urlTab && LINKABLE_TABS.includes(urlTab)) {
      setActiveTab(urlTab as SettingsTab);
      setSearchParams({}, { replace: true });
    }
  }, [isDesktop, urlTab, setActiveTab, setSearchParams]);
  const { theme, setTheme, colorTheme, setColorTheme } = useTheme();
  const { user, logout, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [confirmRegenKey, setConfirmRegenKey] = useState(false);
  const [isCopied, setIsCopied] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const { providers: catalogue, meta, refreshCatalog, refresh: refetchCatalogue } = useAIModels();
  const [isRefreshing, setIsRefreshing] = useState(false);
  // Fallback editor state. The editor opens seeded from the server's current
  // pair; saving is staff-only on the backend, and a 403 says so plainly.
  const [fbEditing, setFbEditing] = useState(false);
  const [fbProvider, setFbProvider] = useState('');
  const [fbModel, setFbModel] = useState('');
  const [isSavingFallback, setIsSavingFallback] = useState(false);
  
  // Form State
  const [formData, setFormData] = useState<SettingsForm>({
    instance_name: '',
    timezone: 'UTC',
    language: 'English',
    display_name: '',
    bio: '',
    first_name: '',
    last_name: '',
    email: '',
    llm_provider: DEFAULT_PROVIDER,
    llm_model: DEFAULT_MODEL,
    llm_effort: DEFAULT_EFFORT,
    default_temperature: 0.7,
    tts_model: '',
    tts_voice: '',
    decision_provider: '',
    decision_model: '',
    default_autonomy: 'ask',
  });

  // The model list is read from the catalogue rather than written out here.
  // It used to be eight hardcoded options, and two of them — `gemini-3.6-flash`
  // and `gemini-3.1-pro-preview` — had since been retired in
  // `populate_models.py`, so this page offered models the picker in chat no
  // longer showed and the runtime would refuse. A second copy of a list the
  // server already publishes is a copy that drifts.
  const activeProvider = catalogue.find((p) => p.slug === formData.llm_provider);
  const effortLevels = effortLevelsFor(
    catalogue, formData.llm_provider, formData.llm_model,
  );
  // What the saved level would actually run at on the chosen model, by the same
  // rule the server applies. Shown rather than the raw stored value so the page
  // never displays a rung this model does not serve.
  const effectiveEffort = effortLevels.length
    ? nearestEffort(formData.llm_effort, effortLevels)
    : '';

  // Load the account into the form whenever the account object changes.
  // During render, not in an effect, so the form never paints blank first.
  const [seenUser, setSeenUser] = useState<typeof user | undefined>(undefined);
  const formFromUser = (u: NonNullable<typeof user>): SettingsForm => ({
        instance_name: u.instance_name || 'AIAAS Instance',
        timezone: u.timezone || 'UTC',
        language: languageCode(u.language),
        display_name: u.display_name || '',
        bio: u.bio || '',
        first_name: u.name?.split(' ')[0] || '',
        last_name: u.name?.split(' ').slice(1).join(' ') || '',
        email: u.email || '',
        llm_provider: u.llm_provider || DEFAULT_PROVIDER,
        llm_model: u.llm_model || DEFAULT_MODEL,
        // `??` not `||`: '' is a real choice here — the model's own default —
        // and `||` would silently promote it back to `medium` on every load.
        llm_effort: u.llm_effort ?? DEFAULT_EFFORT,
        // `??` for the same reason: 0 is a real temperature.
        default_temperature: u.default_temperature ?? 0.7,
        // Blank means the platform default voice (Kokoro + af_heart) —
        // `||` is right here because '' and undefined both mean "default".
        tts_model: u.tts_model || '',
        tts_voice: u.tts_voice || '',
        // Blank = the platform default decision model.
        decision_provider: u.decision_provider || '',
        decision_model: u.decision_model || '',
        default_autonomy: u.default_autonomy || 'ask',
  });
  if (user !== seenUser) {
    setSeenUser(user);
    if (user) setFormData(formFromUser(user));
  }
  // Settings still holds the untouched default while the browser knows where
  // the user is. Offered, never applied: the zone moves the chat clock and new
  // schedules, so it changes only when someone chooses it.
  const browserZone = localZone();
  const suggestZone = formData.timezone === 'UTC' && !!browserZone && browserZone !== 'UTC';

  const loadApiKey = async () => {
    try {
      const data = await authService.getApiKey();
      setApiKey(data.key);
    } catch (error) {
      console.error('Failed to load API key:', error);
    }
  };

  useEffect(() => {
    if (activeTab === 'api') {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- a server read; its state lands after the await
      void loadApiKey();
    }
  }, [activeTab]);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSelectChange = (name: string, value: string) => {
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  /** Live catalogue refresh: re-diffs OpenRouter against the held rows. */
  const handleRefreshCatalog = async () => {
    setIsRefreshing(true);
    try {
      const summary = await refreshCatalog();
      const retired = summary.retired.length;
      toast.success(
        `Model catalog refreshed: ${summary.added} new, ${summary.updated} updated, ${retired} retired` +
        (summary.affected_agents.length
          ? ` — ${summary.affected_agents.length} agent(s) moved to the fallback and their owners were notified`
          : ''),
      );
    } catch (error) {
      const status = (error as { response?: { status?: number; data?: { detail?: string } } })?.response?.status;
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(
        status === 403
          ? 'Refreshing the catalog is staff-only'
          : status === 409
            ? 'A refresh is already running — try again in a minute'
            : detail || 'Could not refresh the catalog',
      );
    } finally {
      setIsRefreshing(false);
    }
  };

  /** Save the platform fallback model (staff-only on the backend). */
  const handleSaveFallback = async () => {
    setIsSavingFallback(true);
    try {
      const saved = await nodeService.updateFallback(fbProvider, fbModel);
      setFbEditing(false);
      await refetchCatalogue();
      toast.success(`Fallback model is now ${saved.provider}/${saved.model}`);
      if (saved.warning) toast.error(saved.warning);
    } catch (error) {
      const status = (error as { response?: { status?: number } })?.response?.status;
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(
        status === 403 ? 'Changing the fallback model is staff-only' : detail || 'Could not save the fallback',
      );
    } finally {
      setIsSavingFallback(false);
    }
  };

  const handleSave = async () => {
    setIsSaving(true);
    try {
      // Prepare data for backend
      const patchData = {
        ...formData,
        user: {
          first_name: formData.first_name,
          last_name: formData.last_name,
          email: formData.email,
        },
        theme_preference: theme,
        accent_color: colorTheme,
      };

      await authService.updateProfile(patchData);
      await refreshUser();
      toast.success('Settings saved');
    } catch (error) {
      console.error('Failed to save settings:', error);
      const data = (error as { response?: { data?: Record<string, unknown> } }).response?.data;
      const first = data && Object.entries(data)[0];
      toast.error(first
        ? `${first[0]}: ${String(Array.isArray(first[1]) ? first[1][0] : first[1])}`
        : 'Could not save settings');
    } finally {
      setIsSaving(false);
    }
  };

  const handleRegenerateKey = async () => {
    try {
      const data = await authService.regenerateApiKey();
      setApiKey(data.key);
    } catch (error) {
      console.error('Failed to regenerate API key:', error);
    } finally {
      setConfirmRegenKey(false);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  // Helper to get initials from name
  const getInitials = () => {
    if (user?.name) {
      const parts = user.name.split(' ');
      if (parts.length >= 2) {
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
      }
      return user.name.slice(0, 2).toUpperCase();
    }
    if (user?.email) {
      return user.email.slice(0, 2).toUpperCase();
    }
    return '??';
  };
  
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleAvatarClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    try {
      await authService.uploadAvatar(file);
      await refreshUser();
    } catch (error) {
      console.error('Failed to upload avatar:', error);
      // The server says why: too large, or not a PNG/JPEG/GIF/WebP.
      toast.error(apiErrorMessage(error, 'Could not upload that image'));
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
      navigate('/login');
    } catch (error) {
      console.error('Logout failed:', error);
    }
  };

  // U2: the account is erased server-side; clear this device's sign-in
  // state (tokens, query cache, stored chats) exactly as sign-out does,
  // then land on the sign-in page.
  const handleAccountDeleted = async () => {
    await logout();
    navigate('/login');
  };

  const tabs = [
    { id: 'general' as const, label: 'General', icon: SettingsIcon },
    { id: 'account' as const, label: 'Account', icon: User },
    { id: 'orchestrator' as const, label: 'Orchestrator', icon: Workflow },
    { id: 'insights' as const, label: 'Insights', icon: BarChart3 },
    { id: 'billing' as const, label: 'Billing', icon: CreditCard },
    { id: 'notifications' as const, label: 'Notifications', icon: Bell },
    { id: 'memory' as const, label: 'Memory', icon: Bookmark },
    // MVP: Security is the only tab with no `case` in renderContent(), so it
    // fell through to the "coming soon" default. Hidden rather than built out.
    // The 'security' member stays on SettingsTab and the default branch stays
    // below, so a persisted `settings.tab` of 'security' still lands somewhere
    // instead of crashing.
    // { id: 'security' as const, label: 'Security', icon: Shield },
    { id: 'appearance' as const, label: 'Appearance', icon: Palette },
    { id: 'api' as const, label: 'API', icon: Code },
  ];

  const renderContent = () => {
    switch (activeTab) {
      case 'general':
        return (
          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-medium mb-4">General settings</h3>
              <div className="space-y-4">
                <div className="flex items-center justify-between p-4 bg-muted/50 rounded-md">
                  <div>
                    <p className="font-medium">Instance name</p>
                    <p className="text-sm text-muted-foreground">Personalize your platform title</p>
                  </div>
                  <input 
                    type="text" 
                    name="instance_name"
                    value={formData.instance_name}
                    onChange={handleInputChange}
                    className="px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200"
                  />
                </div>
                
                {/* Provider, model and effort — the same three choices the
                    chat composer and the agent builder offer, driven by the
                    same catalogue so none of them can drift from the others. */}
                <div className="p-4 bg-muted/50 rounded-md border border-primary/10 space-y-4">
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium flex items-center gap-2">
                        Default AI provider
                      </p>
                      <p className="text-sm text-muted-foreground">Who serves your AI features</p>
                    </div>
                    <Select
                      value={formData.llm_provider}
                      onChange={(val) => {
                        // Changing provider invalidates the model, so both move
                        // together. Leaving the old id in place would save a
                        // pair the runtime cannot route.
                        const first = catalogue.find((p) => p.slug === val)?.models?.[0]?.value ?? '';
                        setFormData((prev) => ({ ...prev, llm_provider: val, llm_model: first }));
                      }}
                      options={catalogue.map((p) => ({ value: p.slug, label: p.name }))}
                      placeholder="Choose a provider"
                      className="w-[250px]"
                    />
                  </div>

                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium">Default AI model</p>
                      <p className="text-sm text-muted-foreground">The primary model for AI features</p>
                    </div>
                    <Select
                      value={formData.llm_model}
                      onChange={(val) => handleSelectChange('llm_model', val)}
                      showSearch={(activeProvider?.models?.length ?? 0) > 8}
                      options={(activeProvider?.models ?? []).map((mo) => ({
                        value: mo.value,
                        label: mo.is_free ? `${mo.name} · free` : mo.name,
                        is_free: mo.is_free,
                      }))}
                      placeholder="Choose a model"
                      className="w-[250px]"
                    />
                  </div>

                  {/* Always rendered, including for a model with no effort
                      control — see `EffortPicker` for why. An empty space
                      cannot say "this model does not support it". */}
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium">Reasoning effort</p>
                      <p className="text-sm text-muted-foreground">
                        How hard it thinks before answering
                      </p>
                    </div>
                    {effortLevels.length > 0 ? (
                      <Select
                        value={effectiveEffort}
                        onChange={(val) => handleSelectChange('llm_effort', val)}
                        options={[
                          { value: '', label: EFFORT_LABELS[''] },
                          ...effortLevels.map((level) => ({
                            value: level,
                            label: EFFORT_LABELS[level] ?? level,
                          })),
                        ]}
                        className="w-[250px]"
                      />
                    ) : (
                      <p className="w-[250px] text-sm text-muted-foreground/60 text-right">
                        Not supported by this model
                      </p>
                    )}
                  </div>

                  {/* Catalogue refresh + fallback. The catalogue is global
                      state every picker reads, so the refresh lives next to
                      the pickers it serves rather than on a page of its own.
                      The fallback is what runs execute on when their
                      configured model is retired or unknown. */}
                  <div className="flex items-center justify-between gap-4 pt-3 border-t border-border/50">
                    <div>
                      <p className="font-medium">Model catalogue</p>
                      <p className="text-sm text-muted-foreground">
                        {meta?.last_refresh
                          ? `Last refreshed ${new Date(meta.last_refresh.at).toLocaleString()}`
                          : 'Never refreshed from live'}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRefreshCatalog()}
                      disabled={isRefreshing}
                      className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline disabled:opacity-50"
                    >
                      {isRefreshing
                        ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        : <RefreshCw className="w-3.5 h-3.5" />}
                      {isRefreshing ? 'Refreshing…' : 'Refresh'}
                    </button>
                  </div>

                  {fbEditing ? (
                    <div className="pt-3 border-t border-border/50 space-y-3">
                      <div className="flex items-center justify-between gap-4">
                        <div>
                          <p className="font-medium">Fallback provider</p>
                          <p className="text-sm text-muted-foreground">Who serves the fallback</p>
                        </div>
                        <Select
                          value={fbProvider}
                          onChange={(val) => {
                            const first = catalogue.find((p) => p.slug === val)?.models?.[0]?.value ?? '';
                            setFbProvider(val);
                            setFbModel(first);
                          }}
                          options={catalogue.map((p) => ({ value: p.slug, label: p.name }))}
                          placeholder="Choose a provider"
                          className="w-[250px]"
                        />
                      </div>
                      <div className="flex items-center justify-between gap-4">
                        <div>
                          <p className="font-medium">Fallback model</p>
                          <p className="text-sm text-muted-foreground">Runs on retired models execute here</p>
                        </div>
                        <Select
                          value={fbModel}
                          onChange={setFbModel}
                          showSearch={(catalogue.find((p) => p.slug === fbProvider)?.models?.length ?? 0) > 8}
                          options={(catalogue.find((p) => p.slug === fbProvider)?.models ?? []).map((mo) => ({
                            value: mo.value,
                            label: mo.is_free ? `${mo.name} · free` : mo.name,
                          }))}
                          placeholder="Choose a model"
                          className="w-[250px]"
                        />
                      </div>
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setFbEditing(false)}
                          className="text-sm text-muted-foreground hover:underline"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleSaveFallback()}
                          disabled={!fbModel || isSavingFallback}
                          className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline disabled:opacity-50"
                        >
                          {isSavingFallback ? 'Saving…' : 'Save fallback'}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between gap-4">
                      <div>
                        <p className="font-medium">Fallback model</p>
                        <p className="text-sm text-muted-foreground">
                          Runs on a retired or unknown model execute here instead — the stored
                          configuration is left untouched and the owner is notified
                        </p>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-sm text-muted-foreground">
                          {meta?.fallback ? `${meta.fallback.provider}/${meta.fallback.model}` : '…'}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setFbProvider(meta?.fallback?.provider ?? formData.llm_provider);
                            setFbModel(meta?.fallback?.model ?? formData.llm_model);
                            setFbEditing(true);
                          }}
                          className="text-sm text-primary hover:underline"
                        >
                          Change
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between p-4 bg-muted/50 rounded-md">
                  <div>
                    <p className="font-medium">Timezone</p>
                    <p className="text-sm text-muted-foreground">
                      The assistant's clock, and the default for new schedules
                    </p>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    {/* Every zone the browser knows. It was five, so most of
                        the world could not pick their own. */}
                    <Select
                      value={formData.timezone}
                      onChange={(val) => handleSelectChange('timezone', val)}
                      showSearch
                      options={allZones().map((z) => ({ value: z, label: z }))}
                      className="w-[240px]"
                    />
                    {suggestZone && (
                      <button type="button"
                        onClick={() => handleSelectChange('timezone', browserZone)}
                        className="text-[12px] text-primary hover:underline">
                        Use {browserZone} (this device)
                      </button>
                    )}
                  </div>
                </div>
                <div className="flex items-center justify-between p-4 bg-muted/50 rounded-md">
                  <div>
                    <p className="font-medium">Language</p>
                    <p className="text-sm text-muted-foreground">
                      What the assistant and your agents reply in
                    </p>
                  </div>
                  <Select
                    value={formData.language}
                    onChange={(val) => handleSelectChange('language', val)}
                    options={LANGUAGE_OPTIONS}
                    className="w-[200px]"
                  />
                </div>
                {/* Stored since the profile existed and read by nothing. It is
                    now what a new agent starts at in the builder. */}
                <div className="flex items-center justify-between gap-4 p-4 bg-muted/50 rounded-md">
                  <div>
                    <p className="font-medium">Default temperature for new agents</p>
                    <p className="text-sm text-muted-foreground">
                      Low is exact and repeatable; high is more varied. Each agent can override it.
                    </p>
                  </div>
                  <div className="flex items-center gap-3 w-[200px]">
                    <input type="range" min={0} max={2} step={0.1}
                      value={formData.default_temperature}
                      onChange={(e) => setFormData((prev) => ({
                        ...prev, default_temperature: Number(e.target.value),
                      }))}
                      aria-label="Default temperature for new agents"
                      className="flex-1 accent-primary" />
                    <span className="w-8 text-right text-sm tabular-nums">
                      {formData.default_temperature.toFixed(1)}
                    </span>
                  </div>
                </div>
                {/* New chats start at this mode. `full` is per-chat only and
                    is refused as a default by the backend. */}
                <div className="flex items-center justify-between gap-4 p-4 bg-muted/50 rounded-md">
                  <div>
                    <p className="font-medium">Default mode for new chats</p>
                    <p className="text-sm text-muted-foreground">
                      Plan only reads · Ask before changes asks for side effects · Ask before irreversible lets reversible work through
                    </p>
                  </div>
                  <Select
                    value={formData.default_autonomy}
                    onChange={(val) => handleSelectChange('default_autonomy', val)}
                    options={[
                      { value: 'plan', label: 'Plan only' },
                      { value: 'ask', label: 'Ask before changes' },
                      { value: 'auto', label: 'Ask before irreversible' },
                    ]}
                    className="w-[200px]"
                  />
                </div>
                {/* Which voice speaks: the agent tool, /speak and the speaker
                    button all resolve these same two fields. Blank = platform
                    default (Kokoro + af_heart). */}
                <div className="p-4 bg-muted/50 rounded-md border border-primary/10 space-y-4">
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium">Default voice model</p>
                      <p className="text-sm text-muted-foreground">Who speaks when you press play</p>
                    </div>
                    <Select
                      value={formData.tts_model}
                      onChange={(val) => {
                        // A new model invalidates the voice (ids are
                        // model-specific — Gemini's "Puck" means nothing to
                        // Kokoro), so both move together.
                        setFormData((prev) => ({ ...prev, tts_model: val, tts_voice: '' }));
                      }}
                      options={[
                        { value: '', label: 'Platform default (Kokoro)' },
                        ...TTS_MODELS.map((m) => ({ value: m.id, label: m.name })),
                      ]}
                      className="w-[250px]"
                    />
                  </div>
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium">Default voice</p>
                      <p className="text-sm text-muted-foreground">
                        {formData.tts_model
                          ? (ttsVoices(formData.tts_model).length
                            ? 'A voice for this model'
                            : 'Free-form voice id for this model (blank = model default)')
                          : 'Blank = platform default (af_heart)'}
                      </p>
                    </div>
                    {formData.tts_model && ttsVoices(formData.tts_model).length > 0 ? (
                      <Select
                        value={formData.tts_voice}
                        onChange={(val) => handleSelectChange('tts_voice', val)}
                        options={[
                          { value: '', label: 'Model default' },
                          ...ttsVoices(formData.tts_model).map((v) => ({ value: v, label: v })),
                        ]}
                        className="w-[250px]"
                      />
                    ) : (
                      <input
                        type="text"
                        name="tts_voice"
                        value={formData.tts_voice}
                        onChange={handleInputChange}
                        placeholder={formData.tts_model ? 'Model default' : 'af_heart'}
                        className="w-[250px] px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200"
                      />
                    )}
                  </div>
                </div>
                {/* Which decision model answers the `decide` tool — chat and
                    every agent with the Decisions grant read these two. */}
                <DecisionModelPicker
                  provider={formData.decision_provider}
                  model={formData.decision_model}
                  onChange={({ provider, model }) =>
                    setFormData((prev) => ({ ...prev, decision_provider: provider, decision_model: model }))}
                />
              </div>
            </div>
          </div>
        );

      case 'account':
        return (
          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-medium mb-4">Account settings</h3>
              <div className="flex items-center gap-4 p-4 bg-muted/50 rounded-md mb-4">
                <div 
                  onClick={handleAvatarClick}
                  className="w-16 h-16 bg-primary/10 rounded-full flex items-center justify-center text-xl font-bold text-primary ring-4 ring-primary/5 overflow-hidden cursor-pointer group relative"
                >
                  {user?.avatar ? (
                    <img src={user.avatar} alt="Avatar" className="w-full h-full object-cover" />
                  ) : (
                    getInitials()
                  )}
                  <div className="absolute inset-0 bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                    <User className="w-6 h-6 text-white" />
                  </div>
                </div>
                <div>
                  <p className="font-medium">{user?.name || 'User'}</p>
                  <p className="text-sm text-muted-foreground">{user?.email || ''}</p>
                </div>
                <button 
                  onClick={handleAvatarClick}
                  className="ml-auto px-4 py-2 border border-border/60 rounded-md hover:bg-muted transition-colors"
                >
                  Change Avatar
                </button>
                <input 
                  type="file" 
                  ref={fileInputRef} 
                  className="hidden" 
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  onChange={handleFileChange}
                />
              </div>
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">First name</label>
                    <input 
                      type="text" 
                      name="first_name"
                      value={formData.first_name}
                      onChange={handleInputChange}
                      className="w-full px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">Last name</label>
                    <input 
                      type="text" 
                      name="last_name"
                      value={formData.last_name}
                      onChange={handleInputChange}
                      className="w-full px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200"
                    />
                  </div>
                </div>
                {/* Stored on the profile and never editable. The assistant and
                    agents now address the user by it. */}
                <div>
                  <label className="block text-sm font-medium mb-2">What should the assistant call you?</label>
                  <input
                    type="text"
                    name="display_name"
                    value={formData.display_name}
                    onChange={handleInputChange}
                    maxLength={80}
                    placeholder={formData.first_name || 'Your name'}
                    className="w-full px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200"
                  />
                </div>
                <ChangeEmail current={user?.email ?? ''} onChanged={refreshUser} />
                <div>
                  <label className="block text-sm font-medium mb-2">Bio</label>
                  <textarea 
                    name="bio"
                    value={formData.bio}
                    onChange={handleInputChange}
                    rows={3}
                    className="w-full px-3 py-2 border border-input rounded-md bg-background focus:outline-none focus:ring-2 focus:ring-primary/50 transition-colors duration-200 resize-none"
                    placeholder="e.g. Backend engineer in Bengaluru. I prefer code first, then the explanation."
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    The assistant and your agents read this, so say what helps them help you.
                  </p>
                </div>
              </div>

              <div className="mt-10 pt-6 border-t border-border/60">
                <h4 className="text-sm font-semibold mb-2">Session</h4>
                <p className="text-sm text-muted-foreground mb-4">
                  Log out of your account on this device.
                </p>
                <button 
                  onClick={handleLogout}
                  className="flex items-center gap-2 px-4 py-2 bg-secondary text-secondary-foreground hover:bg-secondary/80 transition-colors duration-200 rounded-md font-medium border border-border/60"
                >
                  <LogOut className="w-4 h-4" />
                  Sign Out
                </button>
                <div className="mt-6">
                  <SignOutEverywhere onSignedOut={handleLogout} />
                </div>
              </div>

              <AccountData onDeleted={handleAccountDeleted} />
            </div>
          </div>
        );

      case 'appearance':
        return (
          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-medium mb-4">Appearance</h3>
              <div className="space-y-4">
                <div>
                  <p className="font-medium mb-3">Theme</p>
                  <div className="grid grid-cols-3 gap-3">
                    {[
                      { id: 'light' as const, label: 'Light', icon: Sun },
                      { id: 'dark' as const, label: 'Dark', icon: Moon },
                      { id: 'system' as const, label: 'System', icon: Monitor },
                    ].map(({ id, label, icon: Icon }) => (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={theme === id}
                        onClick={() => setTheme(id)}
                        className={`flex flex-col gap-2 p-2 rounded-md border text-left transition-colors duration-200 ${
                          theme === id
                            ? 'border-primary bg-primary-subtle'
                            : 'border-border hover:border-primary/50'
                        }`}
                      >
                        <ThemePreview mode={id} />
                        <span className="flex items-center gap-1.5 px-1 pb-1 text-sm font-medium">
                          <Icon className="w-4 h-4" aria-hidden />
                          {label}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <p className="font-medium mb-3 text-foreground/90">Accent colour</p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {/* The swatches preview each palette's --primary; the
                        palette itself is set by ThemeContext, not here. */}
                    {[
                      { id: 'teal' as const, label: 'Teal', hint: 'Default', color: 'bg-[hsl(174_62%_32%)]' },
                      { id: 'ink' as const, label: 'Ink', hint: 'Neutral', color: 'bg-foreground' },
                      { id: 'blue' as const, label: 'Blue', hint: 'Communication', color: 'bg-[hsl(208_85%_40%)]' },
                      { id: 'magenta' as const, label: 'Magenta', hint: 'Alternate', color: 'bg-[hsl(322_68%_42%)]' },
                    ].map(({ id, label, hint, color }) => (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={colorTheme === id}
                        onClick={() => setColorTheme(id)}
                        className={`flex items-center gap-3 p-3 rounded-md border text-left transition-colors duration-200 ${
                          colorTheme === id
                            ? 'border-primary bg-primary-subtle'
                            : 'border-border hover:border-primary/40 hover:bg-muted/30'
                        }`}
                      >
                        <span className={cn('h-5 w-5 shrink-0 rounded-full ring-2 ring-border', color)} aria-hidden />
                        <span className="min-w-0">
                          <span className="block text-sm font-semibold">{label}</span>
                          <span className="block text-[11px] font-mono text-muted-foreground">{hint}</span>
                        </span>
                        {colorTheme === id && (
                          <Check className="ml-auto h-4 w-4 shrink-0 text-primary" aria-hidden />
                        )}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        );

      case 'api':
        return (
          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-medium mb-4">API settings</h3>
              <div className="space-y-4">
                <div className="p-4 bg-muted/50 rounded-md">
                  <div className="flex items-center justify-between mb-2">
                    <p className="font-medium">API key</p>
                    <button 
                      onClick={() => setConfirmRegenKey(true)}
                      className="text-sm text-primary hover:underline"
                    >
                      Regenerate
                    </button>
                  </div>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 p-2 bg-background border border-input rounded-md text-sm font-mono overflow-hidden text-ellipsis">
                      {apiKey || '••••••••••••••••••••••••••••••••'}
                    </code>
                    {/* Only a freshly generated key is whole; a stored one is
                        its masked prefix, which is not worth copying. */}
                    {apiKey && !apiKey.endsWith('…') && (
                      <button
                        onClick={() => copyToClipboard(apiKey)}
                        className="px-3 py-2 border border-border/60 rounded-md hover:bg-muted text-sm whitespace-nowrap transition-colors"
                      >
                        {isCopied ? 'Copied!' : 'Copy'}
                      </button>
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground mt-2">
                    Keep this key secret. It allows full access to your account.
                    The full key is shown only right after you generate it — copy it then.
                  </p>
                </div>
                {/* This showed `/api/webhook/`, a route that does not exist: the
                    account-wide receiver went with the workflow product. Each
                    agent's webhook has its own secret URL, made on Schedules. */}
                <div className="p-4 bg-muted/50 rounded-md">
                  <p className="font-medium mb-1">Webhooks</p>
                  <p className="text-sm text-muted-foreground">
                    Each agent gets its own webhook URL with a secret in it. Create one
                    on the <Link to="/schedules" className="text-primary hover:underline">Schedules</Link> page.
                  </p>
                </div>
              </div>
            </div>
          </div>
        );

      case 'insights':
        return (
          <div className="space-y-6">
            <div className="mb-6">
              <h3 className="text-lg font-medium">Insights</h3>
              <p className="text-sm text-muted-foreground mt-1">Analyze your workflow performance and ROI</p>
            </div>
            <InsightsDashboard />
          </div>
        );

      case 'billing':
        // Early access has no paid plans. This tab used to render three price
        // cards with "Upgrade" buttons wired to nothing and limits written for
        // the retired workflow product; a screen promising a purchase that
        // cannot happen is worse than one saying plainly that there is none.
        return (
          <div className="space-y-8 max-w-3xl">
            <div>
              <h3 className="text-2xl font-bold tracking-tight">Usage</h3>
              <p className="text-muted-foreground mt-1">
                Early access is free. Each account has a credit allowance so one runaway agent cannot spend it all.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="p-6 rounded-md border border-border bg-card">
                <div className="flex items-center gap-4">
                  <div className="p-2.5 bg-success-subtle rounded-md border border-border">
                    <CreditCard className="w-5 h-5 text-success" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Credits remaining</p>
                    <h3 className="text-2xl font-bold">{(user?.credits ?? 0).toLocaleString()}</h3>
                  </div>
                </div>
                <p className="mt-4 text-sm text-muted-foreground">
                  One credit covers roughly 1,000 tokens of model usage on the platform key.
                </p>
              </div>

              <div className="p-6 rounded-md border border-border bg-card">
                <div>
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Plan</p>
                    <h3 className="text-2xl font-bold capitalize">{user?.tier || 'Free'}</h3>
                  </div>
                </div>
                <p className="mt-4 text-sm text-muted-foreground">
                  Free models and calls made with your own provider keys never use credits.
                </p>
              </div>
              <SpendSummary />
              <UsageTable />
            </div>
          </div>
        );

      case 'notifications':
        return <NotificationsTab />;
      case 'orchestrator':
        return <OrchestratorTab />;
      case 'memory':
        return <MemoryTab />;
      // Organisation moved to its own page beside Solutions. A persisted or
      // deep-linked 'organization' tab still lands there rather than on the
      // "coming soon" default.
      case 'organization':
        return <Navigate to="/team?tab=team" replace />;

      default:
        return (
          <div className="flex items-center justify-center h-64 text-muted-foreground">
            <p>Choose a section on the left.</p>
          </div>
        );
    }
  };

  return (
    <div className="h-full flex flex-col md:flex-row">
      {/* On phones this is the full-screen list of sections (onPhoneList); a
          section then replaces it whole, and "‹ Settings" leads back. */}
      <div className={cn(
        'w-full md:w-64 border-b md:border-r md:border-b-0 border-border bg-card p-2 md:p-4 shrink-0 overflow-x-auto scrollbar-none',
        onPhoneList && 'flex-1 min-h-0 overflow-y-auto',
        !isDesktop && !onPhoneList && 'hidden md:block',
      )}>
        <div className={cn('flex items-center gap-1 mb-2 md:mb-4', !onPhoneList && 'hidden md:flex')}>
          <h2 className="text-lg font-semibold px-2">Settings</h2>
        </div>
        <div className="flex flex-col md:flex-row md:items-center gap-1 min-h-10">
          {(isDesktop || onPhoneList) && (
          <nav className="flex flex-col gap-1 md:gap-0 md:space-y-1 min-w-0 flex-1">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => (isDesktop ? setActiveTab(tab.id) : setSearchParams({ tab: tab.id }))}
              className={`flex items-center gap-2 md:gap-3 px-3 py-2 md:py-2.5 min-h-11 md:min-h-0 rounded-md transition-colors duration-200 relative whitespace-nowrap ${
                activeTab === tab.id
                  ? 'bg-primary/10 text-primary font-medium'
                  : 'text-muted-foreground hover:bg-muted hover:text-foreground'
              }`}
            >
              {activeTab === tab.id && (
                <div className="hidden md:block absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 bg-primary rounded-r-full" />
              )}
              {activeTab === tab.id && (
                <div className="md:hidden absolute bottom-0 left-1/2 -translate-x-1/2 h-[3px] w-5 bg-primary rounded-t-full" />
              )}
              <tab.icon className="w-4 h-4 shrink-0" />
              <span className="flex-1 text-left text-sm md:text-base">{tab.label}</span>
              <ChevronRight className={`block w-4 h-4 transition-transform ${
                activeTab === tab.id ? 'md:rotate-90' : ''
              }`} />
            </button>
          ))}
          </nav>
          )}
        </div>
      </div>

      {/* Settings Content: hidden on phones while the list is showing. */}
      <div className={cn('flex-1 overflow-auto p-6', onPhoneList && 'hidden md:block')}>
        {!onPhoneList && (
          // Phones only: "‹ Settings" returns to the list. Replaces the entry, so Back
          // from the list goes to the page before Settings, not to this section.
          <button
            type="button"
            onClick={() => setSearchParams({}, { replace: true })}
            className="-ml-2 mb-2 flex min-h-11 items-center gap-1 rounded-md px-2 text-sm text-muted-foreground hover:text-foreground md:hidden"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
            Settings
          </button>
        )}
        <div className={cn(
          "w-full",
          !['insights', 'billing'].includes(activeTab ?? '') && "max-w-3xl"
        )}>
          {renderContent()}

          {['general', 'account', 'appearance'].includes(activeTab ?? '') && (
            <div className="mt-8 pt-6 border-t border-border flex justify-end gap-2">
              {/* Was a Cancel button with no handler. */}
              <button
                onClick={() => { if (user) setFormData(formFromUser(user)); }}
                className="px-4 py-2 border border-border rounded-md hover:bg-secondary transition-colors">
                Discard changes
              </button>
              <button 
                onClick={handleSave}
                disabled={isSaving}
                className="px-4 py-2 bg-primary text-primary-foreground rounded-md hover:bg-primary/90 transition-colors font-medium disabled:opacity-50"
              >
                {isSaving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          )}
        </div>
      </div>
      {confirmRegenKey && (
        <ConfirmDialog
          title="Regenerate API key?"
          body="This invalidates your old key immediately. Update anywhere it is used."
          confirmLabel="Regenerate"
          onCancel={() => setConfirmRegenKey(false)}
          onConfirm={handleRegenerateKey}
        />
      )}
    </div>
  );
}
