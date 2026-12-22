import { useState, useRef, useEffect, useLayoutEffect, useCallback, useDeferredValue, useMemo } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  RUN_STATUS_EVENT,
  abortChatRun,
  getChatRun,
  startChatRun,
  subscribeChatRun,
  useRunningChatKeys,
  type RunFrame,
  type RunMeta,
} from '@/lib/chatRuns';
import { usePersistedState } from '@/hooks/usePersistedState';
import { clearChatDraft, useChatDraft } from '@/hooks/useChatDraft';
import ThinkingTimer from './ThinkingTimer';
import LiveTurnCost from './LiveTurnCost';
import { useChatVersions } from '../hooks/useChatVersions';
import {
  Loader2,
  X,
  Plus,
  Search,
  Image as ImageIcon,
  Video,
  File as FileIcon,
  Shield,
  ShieldCheck,
  ChevronDown,
  Settings2,
  Globe2,
  Code,
  Slash,
  Cpu,
  Info,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { chatService, type StandaloneChatMessage as ChatMessage, type ChatSession } from '@/api';
import { cn } from '@/lib/utils';
import { toast } from 'sonner';
import { copyText } from '@/lib/clipboard';
import { dismissNudges } from '@/lib/nudgeToasts';
import { TextSelectionMenu } from './TextSelectionMenu';
import { MediaPreview } from '@/components/content/MediaPreview';
import HtmlArtifact from './HtmlArtifact';
import AutoOpenFiles from './AutoOpenFiles';
import ChartArtifact from '@/components/content/ChartArtifact';
import PendingSends from '@/components/content/PendingSends';
import { HELD_SEND_TOOLS, usePendingSends } from '@/hooks/usePendingSends';
import PlanDock from '@/components/plan/PlanDock';
import { actionsFrom, historyFrom, settleHistory } from '@/lib/planView';
import { CHAT_SESSION_UPDATED_EVENT } from '@/lib/chatEvents';
import { isRecord, keepRecords } from '../lib/records';
import PlanPanel, { PLAN_RAIL_WIDTH } from '@/components/orchestration/PlanPanel';
import { MIN_PAGE_WIDTH } from '@/components/pane/SidePane';
import FileCards from '@/components/files/FileCards';
import solutionsService from '@/api/solutions';
import type { DraftAction, DraftResolved } from '@/components/solutions/SolutionDraftCard';
import TeamSolutionsChip, { type SolutionVerdict } from './TeamSolutionsChip';
import FilePreviewProvider from '@/components/files/FilePreviewProvider';
import MarkdownMessage from '@/components/content/MarkdownMessage';
import TranscriptSkeleton from './TranscriptSkeleton';
import ChatWelcome from './ChatWelcome';
import { useHitlPending } from '@/hooks/useHitlPending';
import { forgetTranscript, readTranscript, writeTranscript } from '@/lib/transcriptCache';
import type { ChatSessionSummary } from '@/api/chat';
import orgsService from '@/api/orgs';

import { useAIModels, useGuestFreeModels } from '@/hooks/useAIModels';
import { GUEST_RATE_LIMIT_MESSAGE, isGuestRateLimitError } from '@/lib/streamErrors';
import { pendingFromMetadata, useChatStream, type StreamEvent } from '../hooks/useChatStream';
import { usePlanStream } from '@/hooks/usePlanStream';
import { planProgress } from '@/lib/planStream';
import { useMessagePanels } from '../hooks/useMessagePanels';
import { useMessageSelection } from '../hooks/useMessageSelection';
import { useChatModelSelection } from '@/hooks/useChatModelSelection';
import { useEffortSelection, EFFORT_LABELS } from '@/hooks/useEffortSelection';
import { ChatGPTPlanPanel } from './ChatGPTPlanPanel';
import { EffortPicker } from './EffortPicker';
import { prettyModel } from '@/lib/modelNames';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/contexts/authState';
import GuestBanner from './GuestBanner';
import ChatHistorySidebar from './ChatHistorySidebar';
import ChatHeader from './ChatHeader';
import ComposerMoreSheet from './ComposerMoreSheet';
import { approvalBorderClass, approvalSelectClass } from '../lib/approvalTone';
import { AUTONOMY_COPY } from '@/types/agentConfig';
import ChatMessageItem, { AssistantHeader, TurnOrPlain } from './ChatMessageItem';
import { formatSteps } from './format';
import { useSpeech } from '@/hooks/useSpeech';
import ChatSettingsDialog, { type SettingsTab } from './ChatSettingsDialog';
import { ChangesSheetContainer } from '@/components/changes';
import ChatContextView from './ChatContextView';
import ToolApprovalCard from './ToolApprovalCard';
import QuestionCard from '@/components/content/QuestionCard';
import type { QuestionAnswer } from '@/lib/question';
import { SendButton } from '@/components/ui/SendButton';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { apiErrorMessage } from '@/lib/apiError';
import { isNoCredentialError } from '@/lib/noCredential';
import { appendTranscript } from '@/lib/voice';
import { useVoiceInput, voiceInputSupported } from '@/hooks/useVoiceInput';
import { VoiceInputButton } from './VoiceInputButton';
import { isChatMode, nextChatMode, toChatMode, type ChatMode } from '../lib/chatMode';
import { clearOnAccepted } from '../lib/cardAnswer';
import CommandPalette from './CommandPalette';
import CommandCard from './CommandCard';
import { useCommands } from '../hooks/useCommands';
import { useTitleProgress } from '../hooks/useTitleProgress';
import commandsService from '@/api/commands';
import {
  buildCommandPayload,
  findCommand,
  prefillCommandInput,
  splitCommandLine,
  type CommandChip as CommandChipData,
  type CommandDef,
} from '@/lib/commands';

/**
 * What the composer is set to do with the next message. Named because it is the
 * state's type, a cast target, and a parameter — three places that were
 * previously three different spellings, two of them `any`.
 */
export type ChatIntent = 'normal' | 'search' | 'image' | 'video' | 'research';

/**
 * A tool-argument field as text. `StreamActivity.args` is `Record<string,
 * unknown>` because the wire carries no schema for it, so anything rendered
 * out of it has to be narrowed rather than trusted.
 */
const argText = (value: unknown): string => (typeof value === 'string' ? value : '');

export default function StandaloneChat() {
  const { isAuthenticated, user: authUser } = useAuth();
  const isGuest = !isAuthenticated;
  const location = useLocation();
  const navigate = useNavigate();
  /** The sidebar "New chat" CTA lands here with this flag, from any page
      including this one — an explicit fresh start, not a restore. */
  const newChatRequested =
    (location.state as { newChat?: boolean } | null)?.newChat === true;
  
  // Helper to strip XML/HTML tags from tool call argument values
  const stripXmlTags = (val: unknown): string => {
    if (typeof val !== 'string') return String(val ?? '');
    return val.replace(/<\/?[a-zA-Z_][a-zA-Z0-9_:.-]*[^>]*>/g, '').trim();
  };
  
  const [params, setParams] = useSearchParams();

  // --- Chat State ---
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  // `isLoading` means *the agent is working on a turn*, and nothing else. It
  // drives the live block, so fetching a transcript must never set it — doing
  // that is what made arriving on the page claim the model was thinking.
  const [isLoading, setIsLoading] = useState(false);
  //: Steers waiting for the running turn to reach its next tool boundary, and
  //: any the mailbox had to drop. Both are reported by the steer endpoint.
  const [queuedSteers, setQueuedSteers] = useState(0);
  const [droppedSteers, setDroppedSteers] = useState(0);
  // Fetching an existing transcript. Distinct from `isLoading` above.
  const [isRestoring, setIsRestoring] = useState(false);
  /** Counts sends, so a transcript fetch can tell one happened under it. */
  const sendSeqRef = useRef(0);
  /** The same count as state: `AutoOpenFiles` resets its per-turn flags when it changes. */
  const [turnSeq, setTurnSeq] = useState(0);
  // Side pane: whether it is showing, and the chat page's width. The plan rail
  // collapses to its pill when the pane leaves the chat less than MIN_PAGE_WIDTH.
  const [paneOpen, setPaneOpen] = useState(false);
  const transcriptRowRef = useRef<HTMLDivElement>(null);
  const [transcriptRowWidth, setTranscriptRowWidth] = useState(0);
  useEffect(() => {
    const row = transcriptRowRef.current;
    if (!row || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setTranscriptRowWidth(entry.contentRect.width));
    observer.observe(row);
    return () => observer.disconnect();
  }, []);
  const planCollapsed =
    paneOpen && transcriptRowWidth > 0 && transcriptRowWidth - PLAN_RAIL_WIDTH < MIN_PAGE_WIDTH;
  // "Open new files beside the chat". Stored in this browser only.
  const [autoOpenPane, setAutoOpenPane] = usePersistedState<boolean>('chat.autoOpenPane', true);
  // The answer that just finished streaming. It is already on screen, so it
  // mounts without the entrance animation every other message gets.
  const [settledId, setSettledId] = useState<number | string | null>(null);
  // The messages a conversation opened with: shown at once, never animated in.
  const [restoredIds, setRestoredIds] = useState<ReadonlySet<unknown>>(() => new Set());
  // How the next `messages` change should move the view, if at all.
  const scrollRequestRef = useRef<ScrollBehavior | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const speech = useSpeech();
  // Hands-free mode: a browser-only preference (localStorage), not server
  // state — same rule as every other per-viewer convenience in this app.
  const [readAloud, setReadAloud] = usePersistedState<boolean>('chat.readAloud', false);
  // The last reply hands-free mode already spoke, so re-renders and refetches
  // never re-fire it. Keyed by message id, which is stable once saved.
  const lastAutoSpokenRef = useRef<number | string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  // Auth and guest conversations are independent: a guest reusing an auth
  // session id (or vice versa) hits a 404 because the lookup is user-scoped,
  // and a DB wipe leaves any persisted id stale. Two keys keep the namespaces
  // separate so a stale or cross-owner id is never sent to the wrong endpoint.
  const [authConversationId, setAuthConversationId] = usePersistedState<string | undefined>(
    'chat.lastSessionId',
    undefined,
  );
  const [guestConversationId, setGuestConversationId] = usePersistedState<string | undefined>(
    'chat.lastGuestSessionId',
    undefined,
  );
  const conversationId = isGuest ? guestConversationId : authConversationId;
  const setConversationId = isGuest ? setGuestConversationId : setAuthConversationId;
  // The composer's unsent text, kept per conversation: typing half a message,
  // switching threads and coming back restores each box where it was left.
  const [input, setInput] = useChatDraft(conversationId, isGuest);
  const [currentSession, setCurrentSession] = useState<ChatSession | null>(null);
  // The org the next new conversation starts in, as the person picked it in
  // the header. `undefined` = not picked, so the server's default (the active
  // org) applies and `org` is left off the create request.
  const [newChatOrg, setNewChatOrg] = useState<number | null | undefined>(undefined);
  const { data: orgData } = useQuery({
    queryKey: ['orgs'],
    queryFn: orgsService.list,
    enabled: isAuthenticated,
  });
  const orgCreateFields = newChatOrg !== undefined ? { org: newChatOrg } : {};
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  // Dictation lands in the composer, not in a turn: the person reads what was
  // heard before it is sent. Guests have no mic — the endpoint needs an account.
  const onVoiceText = useCallback((text: string) => {
    setInput(prev => appendTranscript(prev, text));
    textareaRef.current?.focus();
  }, [setInput]);
  const onVoiceError = useCallback((message: string) => toast.error(message), []);
  const voice = useVoiceInput({ onText: onVoiceText, onError: onVoiceError });
  const showMic = !isGuest && voiceInputSupported();
  /** Session ids whose turn is still streaming, including backgrounded ones. */
  const runningKeys = useRunningChatKeys();

  // Hands-free: when a turn settles and the toggle is on, read the newest
  // saved assistant reply once. Guarded by id so it never re-fires on
  // unrelated re-renders, and skipped while the user is already listening
  // to something else. Numeric ids only — optimistic rows have no audio yet.
  useEffect(() => {
    if (!readAloud || isLoading) return;
    if (speech.speakingId !== null || speech.loadingId !== null) return;
    const latest = [...messages].reverse().find(
      (m) => m.role === 'assistant' && typeof m.id === 'number' && m.content?.trim(),
    );
    if (!latest || latest.id === lastAutoSpokenRef.current) return;
    lastAutoSpokenRef.current = latest.id;
    speech.toggle(latest.id as number, latest.content);
  }, [readAloud, isLoading, messages, speech]);

  // --- Slash commands (P10, §18) ---
  // The palette opens on a leading `/`; chips carry resolved ids so the
  // request never re-resolves a name already chosen. Client-kind commands
  // run in the browser, action-kind through `/commands/run/`, turn-kind as
  // a normal streamed turn with `command` attached.
  const { commands, refetch: refetchCommands } = useCommands({ enabled: !isGuest });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [pickedCommand, setPickedCommand] = useState<CommandDef | null>(null);
  const [commandChips, setCommandChips] = useState<CommandChipData[]>([]);
  const [commandArgText, setCommandArgText] = useState('');
  const [commandError, setCommandError] = useState<string | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  void refetchCommands;

  const queryClient = useQueryClient();
  // What is waiting on this person, for the empty screen. Shared query, so
  // it costs nothing beyond what the sidebar badge already fetches.
  const { data: pendingHitl = [] } = useHitlPending(!isGuest);
  // Sends the agent is holding in this chat (the send window). The live turn
  // bumps `sendNudge` when a send tool is called, so the bar re-reads at once.
  // Guests have no account, so the list is not asked for.
  const [sendNudge, setSendNudge] = useState(0);
  const pendingSends = usePendingSends({
    sessionId: !isGuest && conversationId ? conversationId : undefined,
    nudge: sendNudge,
  });
  const { data: conversations = [], refetch: loadHistory } = useQuery({
    queryKey: ['chatSessions'],
    queryFn: async () => {
      try {
        const res = await chatService.getSessions();
        return res || [];
      } catch (e) {
        console.error("Failed to load history", e);
        return [];
      }
    },
    staleTime: 5 * 60 * 1000,
    enabled: !isGuest,
  });

  // --- Model Selection State ---
  // Signed-in default is OpenRouter's free router on the platform key;
  // guests get their own free-model list below (see useGuestFreeModels).
  const { providers: dynamicProviders, meta: catalogueMeta, refresh: refreshModels } = useAIModels();
  // The models a guest may pick (free OpenRouter rows); empty while signed in.
  const { guestModels, guestPreferred } = useGuestFreeModels(isGuest);

  const {
    provider: llmProvider,
    model: llmModel,
    setProvider: setLlmProvider,
    isDropdownOpen: showModelDropdown,
    setDropdownOpen: setShowModelDropdown,
    searchQuery: modelSearchQuery,
    setSearchQuery: setModelSearchQuery,
    dropdownRef,
    select: selectModel,
    adopt: adoptSessionModel,
  } = useChatModelSelection({
    isGuest, providers: dynamicProviders, fallbackModel: catalogueMeta?.fallback?.model,
    guestModels, guestPreferred,
  });

  // Which rungs are on offer depends on the model chosen just above, so this
  // reads that selection rather than owning it. See `useEffortSelection` for
  // why a stale level is dropped rather than sent.
  const {
    effective: llmEffort,
    effortToSend,
    available: effortLevels,
    supported: effortSupported,
    choose: chooseEffort,
    adopt: adoptSessionEffort,
  } = useEffortSelection({
    providers: dynamicProviders, provider: llmProvider, model: llmModel, isGuest,
  });

  // --- Agentic Features State ---
  const [activeIntent, setActiveIntent] = useState<ChatIntent>('normal');
  const [deletingMsgId, setDeletingMsgId] = useState<number | null>(null);
  const { toggle: togglePanel, isOpen: isPanelOpen } = useMessagePanels();
  
  // Text Selection State
  const {
    anchor: selectionPos,
    reference: activeReference,
    syncFromDocument: syncSelection,
    dismiss: dismissSelection,
    copySelection,
    referenceSelection,
    clearReference,
  } = useMessageSelection();



  // --- File Upload State ---
  const [isUploading, setIsUploading] = useState(false);
  // The `+` button's native picker. Uncontrolled and hidden: the button
  // clicks it, the change handler uploads, and the value is cleared so the
  // same file can be picked twice in a row.
  const fileInputRef = useRef<HTMLInputElement>(null);
  // Files attached to this conversation: the working set the agent sees.
  // Derived from the transcript's upload markers (`metadata.attachment_id`),
  // so it survives reloads — it is the same reference the backend's
  // `recent_attachments` reads when it builds the next turn.
  const attachedFiles = useMemo(() => {
    const seen = new Map<string, { name: string; fileType?: string; vfsPath?: string }>();
    for (const m of messages) {
      const meta = (m.metadata ?? {}) as {
        attachment_id?: string; filename?: string; file_type?: string; vfs_path?: string;
      };
      if (m.role === 'system' && meta.attachment_id && !seen.has(meta.attachment_id)) {
        const nameFromContent = m.content.match(/\*\*([^*]+)\*\*/)?.[1];
        seen.set(meta.attachment_id, {
          name: meta.filename || nameFromContent || 'Attached file',
          fileType: meta.file_type,
          vfsPath: meta.vfs_path,
        });
      }
    }
    return [...seen.entries()].map(([id, f]) => ({ id, ...f }));
  }, [messages]);

  // --- Live Streaming State (Perplexity-like) ---
  const {
    live,
    applyEvent: applyStreamEvent,
    reset: resetStream,
    clearStatus: clearStreamStatus,
    clearPendingToolCall,
    clearPendingQuestion,
    restorePending,
    dismissBlockedAttachments,
  } = useChatStream();

  // The coding team's lanes, locks and changes — beside the turn's own
  // state, not inside it, so worker heartbeats never re-render the
  // transcript. Fed from the same frames (`task_update` / `lease_update` /
  // `code_change`), which the lead's workers publish to the lead's sink.
  const {
    plan,
    applyPlanEvent,
    resetPlan,
  } = usePlanStream();

  // The tab title shows the turn: a dot while it runs, the plan count when there
  // is one, and a tick if it ended while the tab was hidden (11d). Writes the
  // title directly, so progress never re-renders the transcript.
  useTitleProgress({
    running: isLoading,
    done: live.todos.filter((t) => t.status === 'done').length,
    total: live.todos.length,
  });

  // What the plan dock shows: the running turn's plan while there is one,
  // otherwise the most recent reply's — so the current plan has one place.
  // Saved replies no longer draw their own plan; this is the only copy.
  const dockPlan = useMemo(() => {
    if (isLoading && live.todoHistory.length > 0) {
      return { history: live.todoHistory, actions: actionsFrom(live.activity), live: true, messageId: undefined };
    }
    const last = [...messages].reverse().find(
      m => m.role === 'assistant' && Array.isArray(m.metadata?.todos) && m.metadata.todos.length > 0);
    return {
      // Settled: the turn is over, so no step can still be in progress.
      history: last ? settleHistory(historyFrom(last.metadata?.todo_history, last.metadata?.todos)) : [],
      actions: last ? actionsFrom(last.metadata?.tool_trace) : [],
      live: false,
      messageId: typeof last?.id === 'number' ? last.id : undefined,
    };
  }, [isLoading, live.todoHistory, live.activity, messages]);

  // The agents' plans beside it: live while the turn runs, then the latest
  // reply's, read from what that reply saved.
  const dockWorkerPlans = useMemo(() => {
    if (isLoading) {
      return live.workerPlans.map(wp => ({ id: wp.execution_id, label: wp.agent_name, todos: wp.todos }));
    }
    const last = [...messages].reverse().find(m => m.role === 'assistant');
    return Object.entries(last?.metadata?.worker_plans ?? {}).flatMap(([id, wp]) => (
      Array.isArray(wp?.todos) && wp.todos.length > 0
        ? [{ id, label: wp.agent_name || 'Agent', todos: settleHistory([wp.todos])[0] }]
        : []
    ));
  }, [isLoading, live.workerPlans, messages]);

  // The person ticks a step of a finished reply's plan, or reopens it. The
  // server keeps it as a plan revision by the user (`set_plan_step`).
  const togglePlanStep = useCallback(async (text: string, done: boolean) => {
    const messageId = dockPlan.messageId;
    if (!conversationId || messageId === undefined || isGuest) return;
    try {
      const { todos, todo_history } = await chatService.setPlanStep(conversationId, messageId, text, done);
      setMessages(prev => prev.map(m => (m.id === messageId
        ? { ...m, metadata: { ...m.metadata, todos, todo_history } } as ChatMessage
        : m)));
    } catch (err: unknown) {
      toast.error(apiErrorMessage(err, 'Could not update that step'));
    }
  }, [conversationId, dockPlan.messageId, isGuest]);

  // A worker's result posted after its turn ended (`post_run_result`) comes
  // with a notification naming this chat: show it without a reload.
  const loadConversationRef = useRef<(id: string) => void>(() => {});
  useEffect(() => {
    const onUpdated = (e: Event) => {
      const id = (e as CustomEvent<{ sessionId?: string }>).detail?.sessionId;
      if (id && id === conversationId && !isLoading) loadConversationRef.current(id);
    };
    window.addEventListener(CHAT_SESSION_UPDATED_EVENT, onUpdated);
    return () => window.removeEventListener(CHAT_SESSION_UPDATED_EVENT, onUpdated);
  }, [conversationId, isLoading]);

  // Bound as consts so a `&&` guard narrows them inside event handlers too,
  // which a `live.x` property read does not.
  const { pendingToolCall, pendingQuestion, blockedAttachments } = live;
  // The answer being streamed re-parses its whole markdown on every update.
  // Deferred, so that work yields to typing in the composer rather than
  // making the box lag behind the keys while an answer is arriving.
  const streamedContent = useDeferredValue(live.content);

  const [showSessionSettings, setShowSessionSettings] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>('settings');
  const [systemPromptDraft, setSystemPromptDraft] = useState('');
  // Last no-credential failure, kept on screen (not just a toast) so the fix
  // — add a key in Credentials, then Verify it — stays visible while acted on.
  const [credentialError, setCredentialError] = useState<string | null>(null);
  // A guest hit the free endpoint's rate limit. Kept on screen like the
  // credential banner: the fix is to log in / upgrade, and a toast alone
  // vanishes before anyone reaches it.
  const [guestRateLimited, setGuestRateLimited] = useState(false);
  const [isSavingSettings, setIsSavingSettings] = useState(false);
  const [isReasoningExpanded, setIsReasoningExpanded] = useState(false);
  // Closed until asked for: the answer is what a turn is for, and its
  // sources, media and code are one click away under it.
  const [isLiveCodeExpanded, setIsLiveCodeExpanded] = useState(false);
  const [isLiveSourcesExpanded, setIsLiveSourcesExpanded] = useState(false);
  const [isLiveMediaExpanded, setIsLiveMediaExpanded] = useState(false);

  // --- Effects ---
  // Only two things move the view. Opening a conversation lands at its end
  // with no motion, and sending a message brings it into view. A finished
  // answer, an edit or a delete moves nothing: scrolling the page out from
  // under someone reading the reply is the worst moment to do it. Layout
  // effect, so an opened chat is painted already at the end, not at the top.
  useLayoutEffect(() => {
    const behavior = scrollRequestRef.current;
    if (!behavior) return;
    scrollRequestRef.current = null;
    messagesEndRef.current?.scrollIntoView({ behavior, block: 'end' });
  }, [messages]);

  // Handle auto-expanding textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [input]);

  // The thinking clock lives in <ThinkingTimer/>, which owns its own interval.
  // Ticking it here re-rendered the whole transcript ten times a second.






  /** Paints a fetched or cached session. The two must land identically. */
  const applySession = (session: ChatSession) => {
    scrollRequestRef.current = 'instant';
    // Messages already in the conversation are there, not arriving: they do
    // not play the entrance animation, which on open read as the page moving.
    setRestoredIds(new Set(session.messages.map(m => m.id)));
    setMessages(session.messages as unknown as ChatMessage[]);
    // C3: a reload used to drop the approval/question card, leaving only
    // "Waiting for your answer." Rebuild it from the paused message.
    {
      const paused = [...session.messages].reverse().find(
        (m) => m.role === 'assistant' && (m.metadata as Record<string, unknown> | undefined)?.awaiting_approval);
      restorePending(pendingFromMetadata(
        paused?.metadata as Record<string, unknown> | undefined));
    }
    setConversationId(session.id);
    setCurrentSession(session);
    adoptSessionModel(session.llm_provider, session.llm_model);
    adoptSessionEffort(session.llm_effort ?? '');
  };

  const pendingEditBranchRef = useRef<{ message_id: number; kind: 'edit'; path_version: number } | null>(null);

  const { switching: versionSwitching, switchVersion } = useChatVersions({
    sessionId: conversationId ?? undefined,
    pathVersion: currentSession?.path_version ?? 0,
    onPathUpdated: (pv, nextMessages) => {
      setRestoredIds(new Set(nextMessages.map(m => m.id)));
      setMessages(nextMessages as unknown as ChatMessage[]);
      setCurrentSession(prev => (prev ? { ...prev, path_version: pv, messages: nextMessages } : prev));
    },
    onReloadSession: async () => {
      if (conversationId) await loadConversation(conversationId);
    },
  });

  /**
   * Opens a conversation, cache first.
   *
   * The transcript is fetched imperatively rather than through react-query, so
   * a cache hit has to be read by hand: in-memory for a return trip within the
   * session, localStorage for a reload. Either way the conversation is on
   * screen before the request goes out, and the response reconciles behind it.
   * A miss falls through to the skeleton, never to the thinking indicator —
   * this is a GET, and saying otherwise reports work nobody is doing.
   */
  const loadConversation = async (id: string) => {
    const cached =
      queryClient.getQueryData<ChatSession>(['chatSession', id]) ?? readTranscript(id);
    if (cached?.messages) applySession(cached);

    setIsRestoring(true);
    const sendsBefore = sendSeqRef.current;
    try {
      const session = await chatService.getSession(id);
      if (session && session.messages) {
        // A message sent while this was in flight is already on screen and
        // its turn is streaming. Painting the fetched transcript over it made
        // the message vanish, so keep what is shown and adopt only the
        // session's own details.
        if (sendSeqRef.current === sendsBefore) {
          applySession(session);
        } else {
          setCurrentSession(session);
        }
        queryClient.setQueryData(['chatSession', id], session);
      }
    } catch (e) {
      console.error("Failed to load conversation", e);
      // A 404 means "not this account's, or gone". Whatever the cache painted
      // a moment ago must not stay on screen: it may be another person's.
      if ((e as { response?: { status?: number } })?.response?.status === 404) {
        forgetTranscript(id);
        queryClient.removeQueries({ queryKey: ['chatSession', id] });
        if (sendSeqRef.current === sendsBefore) startNewConversation();
      }
    } finally {
      setIsRestoring(false);
      // A turn still running for this conversation owns the loading state:
      // the transcript arriving does not mean the answer is in. Clearing it
      // unconditionally here would drop the pending state of a turn adopted
      // moments earlier, whichever of the two happened to settle last.
      setIsLoading(getChatRun(id)?.status === 'running');
    }
  };

  // Read by the late-result listener above, which is set up before this exists.
  useEffect(() => { loadConversationRef.current = loadConversation; });

  /**
   * A notification's "Open" lands here as `?session=<id>` (the chat approval
   * writer links the waiting thread). Adopt it instead of the persisted one,
   * and publish the open thread back into the URL so any conversation is
   * linkable. Guests keep their fresh session: ids are user-scoped, so a
   * linked auth id adopted into guest state would 404.
   */
  useEffect(() => {
    if (isGuest || newChatRequested) return;
    const s = params.get('session');
    if (s && s !== conversationId) loadConversation(s);
    // Runs on param change only; `loadConversation` paints through `applySession`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);
  useEffect(() => {
    if (isGuest) return;
    const s = params.get('session');
    if (conversationId ? s === conversationId : !s) return;
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (conversationId) next.set('session', conversationId);
        else next.delete('session');
        return next;
      },
      { replace: true },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  /**
   * Re-attach to turns the server is still running.
   *
   * A turn now outlives the request that started it, so a reload mid-answer
   * leaves work in flight that this page knows nothing about. Adopting every
   * active run replays the partial answer into the open conversation and
   * lights up the "still working" marker for the others.
   */
  useEffect(() => {
    if (isGuest) return;
    let cancelled = false;

    (async () => {
      try {
        const active = await chatService.getActiveRuns();
        if (cancelled) return;
        for (const id of active) {
          if (getChatRun(id)?.status === 'running') continue; // already ours
          startChatRun(
            id,
            (onEvent, signal) => chatService.attachStream(id, onEvent, signal),
          );
        }
      } catch {
        // Re-attaching is recovery, not a precondition for chatting.
      }
    })();

    return () => { cancelled = true; };
  }, [isGuest]);

  useEffect(() => {
    if (showHistory) loadHistory();
  }, [showHistory, loadHistory]);

  // Reopen where the user left off, and only there. A first login (or any
  // arrival with no persisted session) stays on a fresh Ask hero with the
  // composer front and centre — auto-opening the newest thread made a new
  // user land mid-way through an old conversation instead of a new chat.
  // The transcript is refetched, so a turn that finished in the background
  // is present on arrival.
  useEffect(() => {
    // An explicit "New chat" starts empty: restoring would repaint the
    // previous transcript underneath it. The effect by
    // `startNewConversation` below clears the ids; this just skips the fetch.
    if (newChatRequested) return;
    if (isGuest) return; // Guests start with a fresh session each visit
    // A linked `?session=` is adopted by the effect above — restoring the
    // persisted thread here as well would repaint over it, last-write-wins.
    if (params.get('session')) return;
    if (conversationId) {
      loadConversation(conversationId);
    }
    // Mount only, deliberately. This restores the session the user left open;
    // re-running it when `conversationId` changes would re-load the transcript
    // every time they switch conversations, fighting the explicit
    // `loadConversation` calls that do the switching.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /**
   * Keeps the reload cache current.
   *
   * Writing it only on load would cache the transcript as it was on arrival and
   * leave every answer since out of it — the reload after a long conversation,
   * which is exactly when the head start is worth most, would paint the
   * staleest possible version. Guests are skipped: their thread does not
   * outlive the tab, so there is nothing to restore it into.
   */
  useEffect(() => {
    if (isGuest || !conversationId || !currentSession || messages.length === 0) return;
    writeTranscript({
      ...currentSession,
      id: conversationId,
      // Same widening the read side does: `StandaloneChatMessage` carries the
      // metadata this page renders, `ChatSession.messages` is the narrower API
      // shape, and the cache round-trips whichever it was handed.
      messages: messages as unknown as ChatSession['messages'],
    });
  }, [isGuest, conversationId, currentSession, messages]);

  const saveLLMSettings = async (provider: string, model: string) => {
    selectModel(provider, model);

    if (conversationId) {
      try {
        await chatService.updateSession(conversationId, { llm_provider: provider, llm_model: model });
      } catch (err) {
         console.error('Failed to update session settings', err);
      }
    }
    
    toast.success(`Chat engine switched to ${model}`);
  };

  /**
   * Persist an effort choice the same way a model choice is persisted.
   *
   * Separate from `saveLLMSettings` rather than folded into it because the two
   * are chosen independently: switching model must not silently reset the
   * effort, and changing effort must not re-announce the model with a toast.
   */
  const saveEffort = async (next: string) => {
    chooseEffort(next);

    if (conversationId) {
      try {
        await chatService.updateSession(conversationId, { llm_effort: next });
      } catch (err) {
        console.error('Failed to update reasoning effort', err);
      }
    }
  };

  const uploadFileToSession = async (sessionId: string, file: File) => {
    setIsUploading(true);
    try {
      const response = await chatService.uploadFile(sessionId, file);
      const where = typeof response.vfs_path === 'string' && response.vfs_path
        ? ` — working file ${response.vfs_path}`
        : '';
      toast.success(`${response.message || response.status || 'File uploaded successfully'}${where}`);
      // Refresh messages to show the system message about the upload. The
      // marker carries `metadata.attachment_id`, which is what the next turn
      // reads (`recent_attachments`) — the upload *is* the reference the
      // agent works with, not a separate step after it.
      const sessionDetails = await chatService.getSession(sessionId);
      if (sessionDetails?.messages) {
        setMessages(sessionDetails.messages as unknown as ChatMessage[]);
        setCurrentSession(prev => (prev ? { ...prev, ...sessionDetails } : sessionDetails));
      }
      textareaRef.current?.focus();
    } catch (err: unknown) {
      toast.error(apiErrorMessage(err, 'Failed to upload file'));
    } finally {
      setIsUploading(false);
    }
  };

  const processFile = async (file: File) => {
    if (isGuest) {
      toast.error('Log in to attach files to a chat.');
      return;
    }
    if (!conversationId) {
      // Need a session first
      try {
        const newSession = await chatService.createSession({
          title: `File Upload: ${file.name}`,
          llm_provider: llmProvider,
          llm_model: llmModel,
          system_prompt: "",
          ...orgCreateFields,
        });
        setConversationId(newSession.id);
        setCurrentSession(newSession);
        uploadFileToSession(newSession.id, file);
      } catch (err) {
        console.error('Failed to create session for upload', err);
        toast.error("Failed to create session for upload");
      }
    } else {
      uploadFileToSession(conversationId, file);
    }
  };

  /**
   * The `+` button in the composer. One picker, many files: each is uploaded
   * to this chat in turn, and each upload writes a system marker whose
   * `attachment_id` the next turn picks up — so "attached" and "the agent
   * knows we are working with that" are the same action, not two.
   */
  const handlePickFiles = () => {
    if (isGuest) {
      toast.error('Log in to attach files to a chat.');
      return;
    }
    fileInputRef.current?.click();
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    // Sequential: each refresh replaces the transcript, so parallel uploads
    // would race and drop each other's markers from the view.
    void (async () => {
      for (const file of Array.from(files)) {
        await processFile(file);
      }
    })();
    // Cleared so picking the same file twice still fires `onChange`.
    e.target.value = '';
  };

  const handleDeleteMessage = async (msgId: number) => {
    if (!conversationId) return;
    if (isRecord(messages.find(m => m.id === msgId))) {
      // The server refuses too (409); the menu does not offer it.
      toast.info('This is a record of what happened, so it is kept.');
      return;
    }
    
    // Safety: If it's a timestamp ID (> 10^12), it hasn't been synced yet
    // but in most cases our new SSE sync will handle this.
    // If it's STILL optimistic, we just remove it locally.
    if (msgId > 1000000000000) {
      setMessages(prev => prev.filter(m => m.id !== msgId));
      return;
    }

    setDeletingMsgId(msgId);
    try {
      await chatService.deleteMessage(conversationId, msgId);
      setMessages(prev => prev.filter(m => m.id !== msgId));
      toast.success("Message deleted");
    } catch (err) {
      console.error('Failed to delete message', err);
      toast.error("Failed to delete message");
    } finally {
      setDeletingMsgId(null);
    }
  };

  /**
   * Clears the view back to an empty conversation.
   *
   * The live stream state has to go with it. A run belongs to a conversation,
   * not to this component, so a turn still streaming in the old thread keeps
   * pushing frames after the switch — without this reset its status line
   * ("Reasoning (step 4)...") and partial answer stay painted over the new,
   * empty chat. The subscription effect cannot do it: with no conversation
   * open there is nothing for it to attach to and it returns early.
   */
  const startNewConversation = useCallback(() => {
    setMessages([]);
    setConversationId(undefined);
    setCurrentSession(null);
    setActiveIntent('normal');
    setIsLoading(false);
    setIsRestoring(false);
    setSettledId(null);
    // Each new conversation starts in the default org again, not in the one
    // picked for the last one.
    setNewChatOrg(undefined);
    resetStream();
    resetPlan();
    // `setConversationId` comes from `usePersistedState`, which returns a plain
    // `useState` setter — stable, but the linter cannot see that through the
    // custom hook's tuple, so it is listed rather than suppressed.
  }, [resetStream, resetPlan, setConversationId]);

  /**
   * Consumes the sidebar "New chat" flag. Works both when arriving from
   * another page (mounts fresh, and the restore effect above already stood
   * down) and when already here (same path, new location state). The flag
   * is replaced away so a reload does not wipe the chat the user then starts.
   */
  useEffect(() => {
    if (!newChatRequested) return;
    startNewConversation();
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null });
  }, [newChatRequested, startNewConversation, navigate, location.pathname, location.search]);

  /** The conversation the person is being asked to delete, or null. */
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  /** How many tasks are running in it: deleting the chat stops them (C10). */
  const [pendingDeleteLive, setPendingDeleteLive] = useState(0);

  const handleDeleteConversation = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    setPendingDeleteId(id);
    setPendingDeleteLive(0);
    chatService.liveRuns(id)
      .then(setPendingDeleteLive)
      .catch(() => setPendingDeleteLive(0));
  };

  const deleteConversation = async (id: string) => {
    try {
      await chatService.deleteSession(id);
      queryClient.setQueryData<ChatSessionSummary[]>(['chatSessions'], (old = []) => old.filter(c => c.id !== id));
      // Both caches too, or the deleted thread paints again on the next reload.
      queryClient.removeQueries({ queryKey: ['chatSession', id] });
      forgetTranscript(id);
      // Its unsent draft goes with it, or the text haunts the next thread.
      clearChatDraft(id, isGuest);
      if (conversationId === id) {
        startNewConversation();
      }
      toast.success("Conversation deleted");
    } catch (err) {
      console.error("Failed to delete conversation", err);
      toast.error("Failed to delete conversation");
    }
  };

  const renameConversation = async (id: string, title: string) => {
    try {
      await chatService.updateSession(id, { title });
      queryClient.setQueryData<ChatSession>(['chatSession', id], old => (old ? { ...old, title } : old));
      await queryClient.invalidateQueries({ queryKey: ['chatSessions'] });
      // The header reads the open conversation from state, not from the list.
      setCurrentSession(prev => (prev && prev.id === id ? { ...prev, title } : prev));
    } catch (err) {
      console.error("Failed to rename conversation", err);
      toast.error("Could not rename the conversation");
    }
  };

  const handleRewriteMessage = async (messageId: number) => {
    if (!conversationId) return;
    try {
      setDeletingMsgId(messageId);
      
      const targetIndex = messages.findIndex(m => m.id === messageId);
      if (targetIndex === -1) return;

      let precedingUserMsgIndex = targetIndex - 1;
      while (precedingUserMsgIndex >= 0 && messages[precedingUserMsgIndex].role !== 'user') {
        precedingUserMsgIndex--;
      }

      if (precedingUserMsgIndex === -1 || !messages[precedingUserMsgIndex].id) {
        toast.error('Could not find the original prompt to rewrite');
        return;
      }

      const userMsg = messages[precedingUserMsgIndex];
      const pv = currentSession?.path_version ?? 0;
      setMessages(keepRecords(messages, precedingUserMsgIndex));
      await handleSend(userMsg.content, {
        message_id: userMsg.id as number,
        kind: 'retry',
        path_version: pv,
      });
      toast.success('Regenerating response...');
    } catch (err) {
      console.error('Failed to rewrite message', err);
      toast.error('Failed to rewrite message');
    } finally {
      setDeletingMsgId(null);
    }
  };

  /**
   * Take a message back: it and everything after it leave the conversation,
   * and its text goes back in the box. It used to keep the message and delete
   * only the answers after it (`rewind_after`), while still copying the text
   * into the box — so sending it put the same message in the history twice.
   */
  const handleRewindAfterMessage = async (messageId: number) => {
    if (!conversationId) return;
    const targetIndex = messages.findIndex(m => m.id === messageId);
    if (targetIndex === -1) return;
    const targetMessage = messages[targetIndex];

    // A timestamp id was never saved, so there is nothing on the server.
    if (messageId <= 1000000000000) {
      try {
        setDeletingMsgId(messageId);
        await chatService.deleteMessage(conversationId, messageId, true);
      } catch (err) {
        console.error('Failed to take the message back', err);
        toast.error('Could not take the message back');
        return;
      } finally {
        setDeletingMsgId(null);
      }
    }
    setMessages(keepRecords(messages, targetIndex));
    setInput(targetMessage.content);
    setTimeout(() => textareaRef.current?.focus(), 50);
  };

  const handleEditMessage = async (messageId: number, content: string) => {
    if (!conversationId) return;
    // Plan Phase 3/P5: nothing changes on the server until the user hits Send.
    pendingEditBranchRef.current = {
      message_id: messageId,
      kind: 'edit',
      path_version: currentSession?.path_version ?? 0,
    };
    setInput(content);
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 50);
    toast.info('Edit your message and send to create a new version.');
  };

  // Determine if this session has a default intent (but don't lock it)
  const lockedIntent = currentSession?.intent;
  const isLocked = false; // "no lock thing" - removing lock functionality as requested

  useEffect(() => {
    if (lockedIntent && !['chat', 'search', 'normal'].includes(lockedIntent) && !conversationId) {
       setActiveIntent(lockedIntent as ChatIntent);
    }
  }, [lockedIntent, conversationId]);

  const toggleIntent = (intent: ChatIntent) => {
    setActiveIntent(prev => {
      const next = prev === intent ? 'normal' : intent;
      
      // Recommendation for media generation
      if (['image', 'video', 'audio'].includes(next)) {
        toast.info("Recommended to use a new thread for media generation to avoid context pollution.", {
          duration: 5000
        });
      }
      
      return next;
    });
    textareaRef.current?.focus();
  };

  /**
   * How much this conversation asks before acting: Ask (approve side
   * effects) · Auto (the reviewer may allow clear matches) · Plan (look,
   * don't touch). Stored on the session, so it survives reloads; switching
   * mid-turn rides the steer mailbox and stands for the rest of the run.
   * Auto looks visibly different so nobody is in it without knowing.
   */
  const [autonomy, setAutonomy] = useState<ChatMode>('ask');

  useEffect(() => {
    setAutonomy(toChatMode(currentSession?.autonomy));
  }, [currentSession?.autonomy, conversationId]);

  const setMode = async (next: ChatMode) => {
    setAutonomy(next);
    if (conversationId) {
      try {
        const updated = await chatService.updateSession(conversationId, { autonomy: next });
        setCurrentSession(prev => (prev ? { ...prev, ...updated } : updated));
      } catch (err) {
        console.error('Failed to update chat mode', err);
      }
      if (isLoading) {
        // A turn is going: the session value applies next turn, so also
        // switch this one mid-run. Plan cannot switch mid-run (the toolbox
        // is already built) — the session value still applies next turn.
        try {
          if (next !== 'plan') await chatService.setAutonomy(conversationId, next);
        } catch (err) {
          console.error('Failed to switch mode mid-run', err);
        }
      }
    }
    textareaRef.current?.focus();
  };

  const cycleMode = () => {
    void setMode(nextChatMode(autonomy));
  };

  /**
   * `scope` says how long the allowance lasts, and the middle rung is the
   * point of having three. An approval a user clicks through without reading
   * launders consent rather than granting it, so the way to keep the remaining
   * prompts meaningful is to stop re-asking the ones already answered — but
   * someone who only wants to stop being asked for the rest of *this*
   * conversation should not have to grant a standing allowance over their own
   * mailbox to get there. The backend has taken `once | session | always`
   * since approvals were reworked; this screen was still sending a boolean.
   */
  const handleApproveTool = async (
    callId: string,
    scope: 'once' | 'session' | 'always' = 'once',
    /**
     * For a `session` approval: the arguments it is narrowed to, e.g.
     * `{ to: 'a@b.c' }` ("for this recipient only"). Sent as `match`; the server
     * refuses anything that is not a subset of the paused call's arguments.
     */
    match?: Record<string, unknown>,
    /** The person's edit of the request (B3); approved once. */
    edited?: Record<string, unknown>,
  ) => {
    if (!conversationId || !pendingToolCall) return;

    dismissNudges();
    setIsLoading(true);

    // Same background-run treatment as a normal send: approving a tool starts
    // another streamed turn, and it must survive leaving the page too. The card
    // stays up until the server has taken the approval, so a failed send keeps it.
    startChatRun(
      conversationId,
      clearOnAccepted(
      (onEvent, signal) =>
        chatService.sendMessageStream(
          conversationId,
          "Approve",
          activeIntent,
          onEvent,
          undefined,
          signal,
          llmProvider,
          llmModel,
          callId,
          scope === 'always',
          effortToSend,
          {
            approvalScope: scope,
            approvalMatch: scope === 'session' ? match : undefined,
            editedArguments: edited,
          },
        ),
        clearPendingToolCall,
      ),
      { intent: activeIntent },
    );
  };

  /**
   * Declining has to reach the server, which it did not.
   *
   * The button called `clearPendingToolCall()` and stopped: the card went
   * away, the graph stayed parked on its `interrupt()`, and the model was
   * never told it had been refused. `reject_tool_call` has existed since agent
   * runs got the same asymmetry fixed — chat simply never called it.
   *
   * It resumes the turn like an approval does, because that is what a refusal
   * is for: the model is told what it may not do and carries on with what it
   * can. So it goes through `startChatRun` too, or a denial on a tab that gets
   * closed leaves the turn dangling.
   */
  const handleDenyTool = async (callId: string) => {
    dismissNudges();
    if (!conversationId || !pendingToolCall) return;

    setIsLoading(true);

    startChatRun(
      conversationId,
      clearOnAccepted(
      (onEvent, signal) =>
        chatService.sendMessageStream(
          conversationId,
          "Deny",
          activeIntent,
          onEvent,
          undefined,
          signal,
          llmProvider,
          llmModel,
          undefined,
          undefined,
          effortToSend,
          { rejectToolCall: callId },
        ),
        clearPendingToolCall,
      ),
      { intent: activeIntent },
    );
  };

  /**
   * Answer the question the run paused on. The answer resumes the same turn —
   * like an approval, it carries no new message — and comes back to the model
   * as the result of its `ask_user` call. The server checks it against the
   * question actually asked, so a stale card fails as an error, not a turn.
   */
  const handleAnswerQuestion = (answer: QuestionAnswer) => {
    dismissNudges();
    const callId = pendingQuestion?.call_id;
    if (!conversationId || !callId) return;
    setIsLoading(true);
    startChatRun(
      conversationId,
      clearOnAccepted(
        (onEvent, signal) =>
          chatService.sendMessageStream(
            conversationId, 'Answer', activeIntent, onEvent, undefined, signal,
            llmProvider, llmModel, undefined, undefined, effortToSend,
            { answerToolCall: callId, answer },
          ),
        clearPendingQuestion,
      ),
      { intent: activeIntent },
    );
  };

  /** Skipping is a refusal of the question: the run proceeds on its assumption. */
  const handleSkipQuestion = () => {
    dismissNudges();
    const callId = pendingQuestion?.call_id;
    if (!conversationId || !callId) return;
    setIsLoading(true);
    startChatRun(
      conversationId,
      clearOnAccepted(
        (onEvent, signal) =>
          chatService.sendMessageStream(
            conversationId, 'Skip', activeIntent, onEvent, undefined, signal,
            llmProvider, llmModel, undefined, undefined, effortToSend,
            { rejectToolCall: callId, rejectReason: 'skipped' },
          ),
        clearPendingQuestion,
      ),
      { intent: activeIntent },
    );
  };

  const handleSaveSessionSettings = async (patch: Partial<ChatSession>) => {
    if (!conversationId || !currentSession) return;
    if (isGuest && 'memory_enabled' in patch) {
      toast.error('Log in to use conversation memory.');
      return;
    }
    setIsSavingSettings(true);
    try {
      const updated = await chatService.updateSession(conversationId, patch);
      // Merge rather than replace: the PATCH response does not carry `messages`,
      // and swapping the whole object in would blank the transcript.
      setCurrentSession(prev => (prev ? { ...prev, ...updated } : updated));
      if ('memory_enabled' in patch) {
        toast.success(patch.memory_enabled ? 'Memory on' : 'Memory off for this chat');
      } else if ('share_solutions' in patch) {
        toast.success(patch.share_solutions
          ? 'Solutions from this chat will be shared with your organisation'
          : 'Solutions from this chat stay private');
      } else {
        toast.success('Settings saved');
        setShowSessionSettings(false);
      }
    } catch (err: unknown) {
      console.error('Failed to save chat settings', err);
      toast.error(apiErrorMessage(err, 'Could not save chat settings'));
    } finally {
      setIsSavingSettings(false);
    }
  };

  /**
   * A guest hit the free endpoint's rate limit: say log in / upgrade — with
   * a button to do it — instead of showing the throttle sentence. Also pins
   * the banner above the composer, where the fix stays clickable after the
   * toast goes.
   */
  const notifyGuestRateLimit = useCallback(() => {
    setGuestRateLimited(true);
    toast.error(GUEST_RATE_LIMIT_MESSAGE, {
      duration: 12000,
      action: { label: 'Log in', onClick: () => navigate('/login') },
    });
  }, [navigate]);

  /**
   * Applies one SSE frame. Live turn state is folded by `useChatStream`; only
   * the effects that reach outside the turn are handled here.
   */
  const handleStreamEvent = (event: StreamEvent, meta: RunMeta = {}, replayed = false) => {
    const { optimisticId, intentToSend } = { optimisticId: meta.optimisticId, intentToSend: meta.intent };
    applyStreamEvent(event);
    applyPlanEvent(event);

    switch (event.type) {
      case 'status': {
        // The optimistic user message gets its real database id here.
        const realId = typeof event.user_message_id === 'number'
          ? event.user_message_id
          : null;
        if (optimisticId && realId !== null) {
          setMessages(prev => prev.map(m => (
            m.id === optimisticId ? { ...m, id: realId } : m
          )));
        }
        break;
      }

      case 'agent_trace': {
        // A send tool was called. Its hold row is written a moment after this
        // frame, so the bar re-reads (usePendingSends follows up once more).
        if (event.sub_type === 'tool' && typeof event.tool === 'string'
          && HELD_SEND_TOOLS.has(event.tool)) {
          setSendNudge(n => n + 1);
        }
        break;
      }

      case 'ask_permission':
      case 'ask_question':
        setIsLoading(false);
        break;

      case 'steers_returned': {
        // Messages sent while the agent was writing its final answer: the run
        // ended before it reached a point where it reads them. They go back in
        // the box — the same place a too-late steer already lands — so nothing
        // the user typed is lost and nothing is sent without them seeing it.
        // Not on replay: a re-attached stream would put the text back again.
        const returned = Array.isArray(event.messages)
          ? event.messages.filter((m): m is string => typeof m === 'string' && m.trim() !== '')
          : [];
        if (replayed || returned.length === 0) break;
        const text = returned.join('\n');
        setInput(prev => (prev.trim() ? `${text}\n${prev}` : text));
        setQueuedSteers(0);
        toast.info(
          returned.length === 1
            ? 'The agent finished before reading your message. It is back in the box.'
            : `The agent finished before reading ${returned.length} messages. They are back in the box.`,
        );
        break;
      }

      case 'done': {
        // A successful turn clears a previous credential banner.
        setCredentialError(null);
        // The `done` frame carries whole persisted messages. `StreamEvent`
        // fields are `unknown` by design, so the assertion happens once, here,
        // rather than at each of the six reads below.
        const aiResponse = event.ai_response as ChatMessage | undefined;
        const userMessage = event.user_message as ChatMessage | undefined;

        // Batched with the append below, so the settled answer mounts already
        // exempt from the entrance animation — the text has been on screen for
        // the length of the stream and must not fade in over itself.
        setSettledId(aiResponse?.id ?? null);
        setMessages(prev => {
          // A stop before any text was streamed closes the turn with no
          // answer to show; the question stands on its own.
          if (!aiResponse) return prev;
          // A replayed frame may be re-applied after the transcript was
          // reloaded from the server, which already contains this answer.
          if (aiResponse.id && prev.some(m => m.id === aiResponse.id)) {
            return prev;
          }
          const reconciled = optimisticId && userMessage
            ? prev.map(m => (
                m.id === optimisticId || m.id === userMessage.id
                  ? { ...m, id: userMessage.id }
                  : m
              ))
            : prev;
          return [...reconciled, aiResponse];
        });
        setIsLoading(false);
        clearReference();

        // Sync path_version from the server after every completed turn (plan D9).
        if (typeof event.path_version === 'number') {
          const pv = event.path_version as number;
          setCurrentSession(prev => (prev ? { ...prev, path_version: pv } : prev));
          if (conversationId && pv > 0 && !replayed) {
            void loadConversation(conversationId);
          }
        }

        // Sync intent to session state if it was locked this turn
        if (intentToSend && currentSession && !['chat', 'search', 'normal'].includes(intentToSend) && currentSession.intent !== intentToSend) {
          setCurrentSession({ ...currentSession, intent: intentToSend });
        }
        break;
      }

      case 'error':
        // Only the live delivery should raise a toast; replaying the frame
        // when the user comes back would re-announce an old failure.
        //
        // Held longer than a default toast because these are the failures that
        // tell the user what to change — no credential, no credit, a model the
        // provider retired — and each is a sentence or two, not a word.
        if (!replayed && typeof event.message === 'string') {
          if (isGuest && isGuestRateLimitError(event.message)) {
            // The free endpoint's upstream 429 arrives as an in-stream error
            // frame, not a transport failure: same log-in/upgrade prompt as
            // the throttle 429, never the raw rate-limit sentence.
            notifyGuestRateLimit();
          } else {
            toast.error(event.message, { duration: 12000 });
          }
          // No-credential also pins a banner with the fix, since a toast alone
          // vanishes before anyone reaches Credentials + Verify.
          setCredentialError(isNoCredentialError(event.message) ? event.message : null);
        }
        // A turn that failed after saving the question is kept in the
        // transcript as a record (what streamed, the plan, the error), so it
        // is there after a reload too, not only in a toast (H-187).
        {
          const failed = event.ai_response as ChatMessage | null | undefined;
          if (failed && typeof failed === 'object' && failed.id) {
            setMessages(prev => (prev.some(m => m.id === failed.id) ? prev : [...prev, failed]));
          }
        }
        setIsLoading(false);
        break;
    }
  };

  /**
   * The server refused the message before the turn began (the input
   * sanitizer). Nothing was saved, so it comes out of the transcript here too:
   * the next message is answered as if this one had never been sent, and the
   * user can keep chatting. A conversation created only to hold it is deleted
   * rather than left in the list, empty and titled after the refused text.
   */
  const dropRefusedMessage = (
    sessionId: string,
    meta: RunMeta,
    notice: string | undefined,
    replayed: boolean,
  ) => {
    if (meta.optimisticId) {
      setMessages(prev => prev.filter(m => m.id !== meta.optimisticId));
    }
    if (replayed) return;
    toast.warning(
      notice || "We didn't process this message due to security concerns. It was not saved.",
      { duration: 12000 },
    );
    if (meta.createdSession && !isGuest) {
      chatService.deleteSession(sessionId).catch(err => {
        console.error('Failed to remove the empty conversation', err);
      });
      queryClient.setQueryData<ChatSessionSummary[]>(
        ['chatSessions'], (old = []) => old.filter(c => c.id !== sessionId));
      queryClient.removeQueries({ queryKey: ['chatSession', sessionId] });
      forgetTranscript(sessionId);
      clearChatDraft(sessionId, isGuest);
      startNewConversation();
    }
  };

  // The subscription effect below must not re-subscribe on every render, so it
  // reads the handlers through refs that always hold the latest closure.
  const handleStreamEventRef = useRef(handleStreamEvent);
  handleStreamEventRef.current = handleStreamEvent;
  const dropRefusedMessageRef = useRef(dropRefusedMessage);
  dropRefusedMessageRef.current = dropRefusedMessage;

  /**
   * Binds the view to the run for whichever conversation is open.
   *
   * Every buffered frame is replayed first, so a turn that streamed while the
   * user was elsewhere paints in full on return; `resetStream` before the
   * replay keeps the fold from being applied twice.
   */
  useEffect(() => {
    if (!conversationId) return;
    // No run: nothing to attach to. `isLoading` is left alone — a send that
    // is still creating its session has already set it, and clearing it here
    // would flicker the composer back to idle for a tick.
    const run = getChatRun(conversationId);
    if (!run) return;

    resetStream();
    resetPlan();
    setIsLoading(run.status === 'running');

    return subscribeChatRun(conversationId, (frame: RunFrame, replayed) => {
      if (frame.type === RUN_STATUS_EVENT) {
        setIsLoading(false);
        clearStreamStatus();
        // Both refusals happen before the server saves anything, so both take
        // the message back out: the injection filter and the content policy.
        if (frame.status === 'error'
            && (frame.code === 'SECURITY_VIOLATION' || frame.code === 'CONTENT_POLICY')) {
          dropRefusedMessageRef.current(
            conversationId,
            run.meta,
            typeof frame.error === 'string' ? frame.error : undefined,
            replayed,
          );
          return;
        }
        // `RunFrame` is a union with `SseEvent`, whose fields are `unknown`,
        // so the status frame's own `error?: string` has to be re-narrowed
        // here rather than assumed.
        if (!replayed && frame.status === 'error' && typeof frame.error === 'string') {
          if (isGuest && frame.error === GUEST_RATE_LIMIT_MESSAGE) {
            notifyGuestRateLimit();
          } else {
            toast.error(frame.error);
          }
          if (isNoCredentialError(frame.error)) setCredentialError(frame.error);
        }
        return;
      }
      handleStreamEventRef.current(frame, run.meta, replayed);
    });
    // `runningKeys` is the signal that a run was created for this conversation
    // after the effect first ran (a brand-new session starts its run one tick
    // after `conversationId` is set).
  }, [conversationId, runningKeys, resetStream, resetPlan, clearStreamStatus, isGuest, notifyGuestRateLimit]);

  /**
   * Send a message to a turn that is already running, instead of dropping it.
   *
   * Sending while busy used to be a no-op — `handleSend` returned early and the
   * text sat in the box doing nothing. The backend has had a steer mailbox for
   * a while, and it is a queue, so several follow-ups sent while the agent
   * works all arrive in order at its next tool boundary. This is the only path
   * that reaches it.
   */
  useEffect(() => {
    // The counters describe one run's mailbox, so they go when the run does.
    if (!isLoading) {
      setQueuedSteers(0);
      setDroppedSteers(0);
    }
  }, [isLoading]);

  const steerRunningTurn = async (text: string) => {
    if (!conversationId) return;
    setInput('');
    try {
      const result = await chatService.steer(conversationId, text);
      setQueuedSteers(result.queued);
      // Only ever non-zero when the mailbox overflowed. Surfaced because an
      // instruction the user believes was accepted and that vanished is
      // exactly what the queue exists to prevent.
      if (result.dropped) setDroppedSteers(result.dropped);
    } catch {
      // The turn finished between the keypress and the request — put the text
      // back so it can be sent as an ordinary message rather than lost.
      setInput(text);
      setQueuedSteers(0);
    }
  };

  /**
   * Client-kind commands run in the browser: settings, panels, navigation.
   * No model call. Each is one branch here rather than a second registry,
   * because the behaviour is UI affordances the server cannot perform — and
   * the *listing* still comes from the server, so `/help` stays complete.
   */
  const runClientCommand = async (command: CommandDef, rest: string) => {
    const arg = rest.trim();
    switch (command.name) {
      case 'new':
      case 'clear':
        startNewConversation();
        setInput('');
        break;
      case 'mode': {
        const level = arg.toLowerCase();
        if (isChatMode(level)) {
          await setMode(level);
        } else {
          // Bare `/mode`: cycle like Shift+Tab rather than refusing.
          cycleMode();
        }
        setInput('');
        break;
      }
      case 'model':
        setShowModelDropdown(true);
        textareaRef.current?.focus();
        break;
      case 'effort':
        setShowModelDropdown(true);
        textareaRef.current?.focus();
        break;
      case 'file':
        // `/file <path>` attaches by path: the chip, not an upload.
        if (arg) {
          toast.info(`Attaching ${arg} — send a message to use it.`);
        }
        setInput('');
        break;
      case 'code': {
        const label = commandChips[0]?.label ?? arg;
        window.location.href = label ? `/code?project=${encodeURIComponent(label)}` : '/code';
        break;
      }
      case 'approvals':
        window.location.href = '/runs';
        break;
      case 'connect': {
        const label = commandChips[0]?.label ?? arg;
        window.location.href = label ? `/connections?open=${encodeURIComponent(label)}` : '/connections';
        break;
      }
      case 'help':
        toast.info('Every command is listed in the panel below.', { duration: 4000 });
        setInput('/help ');
        break;
      default:
        // Unknown client command: the server listing is the authority, so a
        // branch missing here is a client behind the server — fall through to
        // a normal send rather than dropping the text.
        await handleSend(arg ? `/${command.name} ${arg}` : `/${command.name}`);
        return;
    }
    setPickedCommand(null);
    setCommandChips([]);
    setCommandArgText('');
    setPaletteOpen(false);
  };

  /**
   * Confirm-sheet decisions: mission start, schedule arm, memory forget,
   * publish. Pressing the primary button is the approval — the typed command
   * covered nothing after the sheet.
   */
  /**
   * A person's verdict on a team solution the answer read. The org is the
   * chat's own, so the review lands on the same library the answer searched.
   * The chip disables its buttons after one click; the server also keeps one
   * confirmation or failure per person per solution.
   */
  const handleReviewSolution = async (solutionId: number, kind: SolutionVerdict) => {
    try {
      await solutionsService.review(currentSession?.org ?? null, solutionId, kind, '');
      toast.success('Thanks — recorded');
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Could not record that'));
      // Rethrown so the chip can unlock the row it showed as answered.
      throw err;
    }
  };

  /**
   * The draft card's three choices (K2.7). The draft was captured in this
   * chat's org, so that is the org the choice is sent for. On success the
   * outcome is written onto the message, so the card shows it without a
   * reload; the server has written the same `resolved` onto the chat row.
   */
  const [draftBusyId, setDraftBusyId] = useState<number | null>(null);
  const handleDraftAction = async (solutionId: number, action: DraftAction) => {
    const org = currentSession?.org ?? null;
    setDraftBusyId(solutionId);
    try {
      let outcome: DraftResolved;
      if (action === 'discard') {
        await solutionsService.discard(org, solutionId);
        outcome = 'discarded';
      } else {
        const saved = await solutionsService.publish(org, solutionId, action === 'share');
        if (action === 'private') outcome = 'kept_private';
        else if (saved.status === 'pending_review') outcome = 'waiting_review';
        else outcome = saved.shared_with_org ? 'shared' : 'kept_private';
      }
      setMessages(prev => prev.map(m => {
        const meta = (m.metadata ?? {}) as { solution_draft?: { id?: number } & Record<string, unknown> };
        const card = meta.solution_draft;
        if (!card || card.id !== solutionId) return m;
        return { ...m, metadata: { ...meta, solution_draft: { ...card, resolved: outcome } } };
      }));
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Could not save that choice'));
    } finally {
      setDraftBusyId(null);
    }
  };

  const runCommandConfirm = async (
    name: string,
    baseArgs: Record<string, unknown>,
    confirm: Record<string, unknown>,
  ) => {
    setConfirmBusy(true);
    try {
      if (confirm.__forget) {
        await commandsService.confirm('memory_forget', {}, { memory_id: confirm.memory_id });
        toast.success('Forgotten.');
        return;
      }
      if (confirm.__preview) {
        const preview = await commandsService.run(
          'schedule',
          { ...baseArgs, cron: confirm.cron },
          {},
          {},
        );
        const card = (preview.card ?? {}) as { preview?: { description?: string; error?: string } };
        toast.info(card.preview?.description ?? card.preview?.error ?? 'Schedule previewed.');
        return;
      }
      const result = await commandsService.confirm(name, baseArgs, confirm);
      if (name === 'goal' && result.mission_id) {
        toast.success(`Mission #${String(result.mission_id)} started.`);
      } else if (name === 'schedule') {
        toast.success('Schedule armed.');
      } else {
        toast.success('Done.');
      }
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Could not confirm.'));
    } finally {
      setConfirmBusy(false);
    }
  };

  /**
   * "I'm done" on a browser hand-off. `handleSend` clears the composer for any
   * send, so the draft the person was typing is put back after it.
   */
  const sendHandOff = (text: string) => {
    const draft = input;
    void handleSend(text).then(() => setInput(draft));
  };

  const handleSend = async (
    overrideInput?: string,
    branch?: { message_id: number; kind: 'edit' | 'retry'; path_version: number },
  ) => {
    const textToSend = overrideInput ?? input;
    if (!textToSend.trim()) return;
    if (isLoading) {
      await steerRunningTurn(textToSend.trim());
      return;
    }

    const intentToSend = activeIntent;

    // A command typed out in full and sent without the palette is parsed by
    // the backend. Client-kind commands never reach the turn: they run here.
    const parsed = !isGuest ? splitCommandLine(textToSend) : null;
    const typedCommand = parsed ? findCommand(parsed.name, commands) : null;
    if (parsed && !typedCommand) {
      // Unknown `/word`: a 400-quality message under the input, text left in
      // place — never sent to the model as plain text.
      setCommandError(`No command called '/${parsed.name}'. Try /help.`);
      return;
    }
    if (typedCommand && typedCommand.kind === 'client') {
      setCommandError(null);
      await runClientCommand(typedCommand, parsed!.rest);
      return;
    }

    const userMessage: ChatMessage = {
      id: Date.now(),
      role: 'user',
      content: textToSend,
      metadata: { intent: intentToSend },
      created_at: new Date().toISOString(),
      // A user message costs nothing, which `ChatMessage` spells as zeroes and
      // a blank `cost_source` — the cost strip renders nothing at all for it.
      // Written out rather than left off: the optimistic row is the same type
      // the server's row is, and a partial one would only differ until reload.
      model_id: '',
      input_tokens: 0,
      output_tokens: 0,
      cached_read_tokens: 0,
      cached_write_tokens: 0,
      cost_usd: '0',
      cost_source: '',
    };

    sendSeqRef.current += 1;
    setTurnSeq((n) => n + 1);
    scrollRequestRef.current = 'smooth';
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);
    setCredentialError(null);
    setGuestRateLimited(false);

    resetStream();
    resetPlan();
    setIsReasoningExpanded(false);
    setIsLiveCodeExpanded(false);
    setIsLiveSourcesExpanded(false);
    setIsLiveMediaExpanded(false);

    const meta: RunMeta = { optimisticId: userMessage.id as number, intent: intentToSend, guest: isGuest };

    try {
      let currentSessionId = conversationId;

      if (isGuest) {
        if (currentSessionId) {
          try {
            const existing = await chatService.guest.getSession(currentSessionId);
            setCurrentSession(existing);
          } catch (err: unknown) {
            const status = (err as { response?: { status?: number } })?.response?.status;
            const msg = err instanceof Error ? err.message : String(err);
            if (status === 404 || msg.includes('404') || msg.toLowerCase().includes('not found')) {
              currentSessionId = undefined;
              setConversationId(undefined);
              setCurrentSession(null);
            } else {
              throw err;
            }
          }
        }
        if (!currentSessionId) {
          const newSession = await chatService.guest.createSession(textToSend.slice(0, 30) + '...', llmModel);
          meta.createdSession = true;
          currentSessionId = newSession.id;
          setConversationId(newSession.id);
          setCurrentSession(newSession);
        }
        const sessionId = currentSessionId;
        startChatRun(
          sessionId,
          (onEvent, signal) =>
            chatService.guest.sendMessageStream(sessionId, textToSend, llmModel, onEvent, signal),
          meta,
        );
      } else {
        if (currentSessionId) {
          try {
            const existing = await chatService.getSession(currentSessionId);
            setCurrentSession(existing);
          } catch (err: unknown) {
            const status = (err as { response?: { status?: number } })?.response?.status;
            const msg = err instanceof Error ? err.message : String(err);
            if (status === 404 || msg.includes('404') || msg.toLowerCase().includes('not found')) {
              currentSessionId = undefined;
              setConversationId(undefined);
              setCurrentSession(null);
            } else {
              throw err;
            }
          }
        }
        if (!currentSessionId) {
          const newSession = await chatService.createSession({
            title: textToSend.slice(0, 30) + '...',
            llm_provider: llmProvider,
            llm_model: llmModel,
            system_prompt: "",
            ...orgCreateFields,
          });
          meta.createdSession = true;
          currentSessionId = newSession.id;
          setConversationId(newSession.id);
          setCurrentSession(newSession);
          queryClient.setQueryData<ChatSessionSummary[]>(['chatSessions'], (old = []) => [newSession, ...old]);
          if (showHistory) loadHistory();
        }

        const reference = activeReference ? { message_id: activeReference.messageId, snippet: activeReference.textSnippet } : undefined;
        const sessionId = currentSessionId;

        // A picked or typed turn/action command rides as structured input —
        // the backend resolves it (chips carry ids, so a chosen name is never
        // re-parsed). Client commands were handled above and never reach here.
        const commandPayload = pickedCommand
          ? buildCommandPayload(pickedCommand, commandChips, commandArgText || textToSend)
          : typedCommand
            ? { name: typedCommand.name, args: {}, text: parsed!.rest }
            : undefined;

        // Started, not awaited: the run owns the stream from here. Frames reach
        // this component through the subscription effect, which is also what
        // re-attaches after a page switch.
        const effectiveBranch = branch ?? pendingEditBranchRef.current ?? undefined;
        pendingEditBranchRef.current = null;
        startChatRun(
          sessionId,
          (onEvent, signal) =>
            chatService.sendMessageStream(
              sessionId,
              textToSend,
              intentToSend,
              onEvent,
              reference,
              signal,
              llmProvider,
              llmModel,
              undefined,
              undefined,
              effortToSend,
              (commandPayload || effectiveBranch)
                ? {
                    ...(commandPayload ? { command: commandPayload } : {}),
                    ...(effectiveBranch ? { branch: effectiveBranch } : {}),
                  }
                : undefined
            ),
          meta,
        );
        // A sent command is consumed: the transcript chip comes from the
        // server's `metadata.command`, not from composer state.
        setPickedCommand(null);
        setCommandChips([]);
        setCommandArgText('');
        setPaletteOpen(false);
        setCommandError(null);
      }
    } catch (err) {
      // Only session creation can throw here; stream failures surface as a
      // run status frame instead. A guest session create is itself under the
      // guest throttles, so its 429 gets the log-in/upgrade prompt rather
      // than an "Error: Request was throttled…" bubble in the transcript.
      const status = (err as { response?: { status?: number } })?.response?.status;
      const message = err instanceof Error ? err.message : String(err);
      if (isGuest && (status === 429 || isGuestRateLimitError(message) || /throttled/i.test(message))) {
        setIsLoading(false);
        clearStreamStatus();
        notifyGuestRateLimit();
        return;
      }
      setIsLoading(false);
      clearStreamStatus();
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `Error: ${err instanceof Error ? err.message : 'Failed to start this chat'}`,
        created_at: new Date().toISOString(),
        metadata: {}
      } as ChatMessage]);
    }
  };

  /**
   * Stops the turn. The server owns the work now, so this has to ask it to
   * cancel — closing the stream locally would leave the agent running. The
   * closing `done` frame carries whatever was written, saved as a partial
   * answer, so the stream ends itself and the transcript keeps the text.
   */
  // After a steer the box empties, so the send button turns into Stop at once
  // while the steer waits for the next tool boundary — which on a slow model
  // is 30-60 s away. A second click "to make sure" then cancelled the run and
  // bounced the steer back (production, 2026-09-28). With a steer queued,
  // Stop asks for a second press.
  const stopArmedAt = useRef(0);
  const stopGeneration = async () => {
    if (!conversationId) return;
    if (queuedSteers > 0 && Date.now() - stopArmedAt.current > 4000) {
      stopArmedAt.current = Date.now();
      toast.info('Your message is queued and will be read at the next step. Press Stop again to stop the run instead.');
      return;
    }
    stopArmedAt.current = 0;
    setIsLoading(false);
    clearStreamStatus();
    try {
      await chatService.stopStream(conversationId);
      toast.info('Generation stopped');
    } catch (err) {
      // Nothing running server-side (or it is unreachable) — drop the local
      // reader so the UI does not sit on a stream that will never finish.
      abortChatRun(conversationId);
      console.error('Failed to stop generation', err);
    }
  };

  // The empty-state hero, and only the hero. It used to be "no messages yet",
  // which was also true while a transcript was being fetched and while the
  // first answer was streaming, so the hero rendered underneath both.
  const isInitialState = messages.length === 0 && !isLoading && !isRestoring;
  // One suggested next question, shown as ghost text in the empty composer.
  // Tab (or tapping the Tab chip on a phone) writes it into the box; it is
  // never sent on its own. Only the first of the model's follow-ups is used.
  const composerSuggestion: string | null = (() => {
    if (isInitialState || isLoading || input || pickedCommand || paletteOpen) return null;
    const lastAssistant = [...messages].reverse().find(m => m.role === 'assistant');
    const first = lastAssistant?.metadata?.follow_ups?.[0];
    return typeof first === 'string' && first.trim() ? first.trim() : null;
  })();
  const acceptSuggestion = () => {
    if (!composerSuggestion) return;
    setInput(composerSuggestion);
    textareaRef.current?.focus();
  };
  // Cold cache: nothing to paint but the request is out. With a cache hit the
  // transcript is already up and this never renders.
  // A turn already running is better news than a placeholder, so it wins.
  const showSkeleton = isRestoring && messages.length === 0 && !isLoading;

  // Note: the previous "Access Restricted / Configure Credentials" gate was
  // removed — the server-wide NVIDIA env key now backs the chat for any user
  // who hasn't set up a per-user credential.

  // Fresh chat puts the caret in the composer on devices with a fine pointer.
  // On a phone that would pop the keyboard over the hero, so it stays put.
  useEffect(() => {
    if (!isInitialState) return;
    if (typeof window !== 'undefined' && window.matchMedia('(hover: none)').matches) return;
    textareaRef.current?.focus();
  }, [isInitialState]);

  // Agents this turn has started, counted once each: the team's workers and
  // the lead's own delegated runs. Shown as "N workers" while the turn runs.
  const workerCount = Math.max(plan.tasks.length, live.workerPlans.length);

  // Phone composer: the "+" sheet that holds the tools the row hides below sm.
  const [composerSheetOpen, setComposerSheetOpen] = useState(false);

  // The "Undo what this run changed" sheet: the change set open, if any.
  const [openChangeSetId, setOpenChangeSetId] = useState<number | null>(null);

  // Run settings: the model and effort the next turn uses. Lives in the
  // header now, so the composer is only the message box and its send controls.
  const runSettings = (
    <div className="flex items-center gap-1.5 min-w-0 shrink-0">
                      {/* Model selector. Guests pick among the free OpenRouter
                          models the backend lists (`guestModels`) — every one
                          is free, and the backend refuses any other id on the
                          platform key. One provider, so no provider grid: just
                          the list, with the generally-available router marked. */}
                      {isGuest ? (
                        <div className="relative min-w-0" ref={dropdownRef}>
                          <button
                            onClick={() => setShowModelDropdown(!showModelDropdown)}
                            className={cn(
                              "flex items-center gap-1.5 sm:gap-2 h-11 md:h-8 px-2.5 sm:px-3 rounded-full md:rounded-md transition-colors text-xs font-medium border min-w-0 max-w-[40vw] sm:max-w-none",
                              showModelDropdown
                                ? "bg-primary/10 border-primary/30 text-primary"
                                : "border-transparent text-muted-foreground/50 hover:text-muted-foreground hover:bg-muted/40"
                            )}
                            title="Free OpenRouter models — log in to choose any model"
                          >
                            <Cpu size={14} className="shrink-0" />
                            <span className="inline max-w-[22vw] sm:max-w-[140px] truncate">
                              {guestModels.find(m => m.value === llmModel)?.name || prettyModel(llmModel)}
                            </span>
                            <ChevronDown className={cn("w-3 h-3 transition-transform duration-200", showModelDropdown && "rotate-180")} />
                          </button>

                          {showModelDropdown && (
                            <>
                              <div className="fixed inset-0 z-[9998]" onClick={() => setShowModelDropdown(false)} />
                              <div className="absolute top-[calc(100%+8px)] right-0 w-[300px] max-w-[calc(100vw-2rem)] bg-card border border-border rounded-md shadow-lg z-[9999] backdrop-blur-2xl overflow-hidden animate-in slide-in-from-bottom-3 fade-in duration-200">
                                <div className="p-3 border-b border-border/30">
                                  <div className="relative">
                                    <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3 h-3 text-muted-foreground/30" />
                                    <input
                                      id="guest-model-search-input"
                                      name="guest-model-search"
                                      type="text"
                                      placeholder="Search free models..."
                                      value={modelSearchQuery}
                                      onChange={(e) => setModelSearchQuery(e.target.value)}
                                      className="w-full bg-muted/30 border border-border/20 pl-7 pr-3 py-1.5 rounded-md text-[11px] focus:ring-1 focus:ring-primary/30 outline-none placeholder:text-muted-foreground/30"
                                      onClick={(e) => e.stopPropagation()}
                                    />
                                  </div>
                                </div>
                                <div className="max-h-[220px] overflow-y-auto px-2 py-2 space-y-0.5 scrollbar-thin scrollbar-thumb-border">
                                  {guestModels
                                    .filter(m => {
                                      const q = modelSearchQuery.toLowerCase().trim();
                                      if (!q) return true;
                                      return m.name.toLowerCase().includes(q) || m.value.toLowerCase().includes(q);
                                    })
                                    .map(m => (
                                      <button
                                        key={m.value}
                                        onClick={() => selectModel('openrouter', m.value)}
                                        className={cn(
                                          "w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-left transition-colors text-[12px]",
                                          llmModel === m.value
                                            ? "bg-primary text-primary-foreground shadow-md shadow-primary/20 font-bold"
                                            : "hover:bg-muted/50 text-foreground/70 font-medium"
                                        )}
                                      >
                                        <span className="flex-1 min-w-0 truncate">{m.name}</span>
                                        {m.value === guestPreferred && (
                                          <span className={cn(
                                            "text-[7px] font-semibold px-1.5 py-0.5 rounded shrink-0",
                                            llmModel === m.value
                                              ? "bg-primary-foreground/20 text-primary-foreground"
                                              : "bg-success-subtle text-emerald-500 border border-border"
                                          )}>Generally available</span>
                                        )}
                                      </button>
                                    ))}
                                  {guestModels.length === 0 && (
                                    <div className="py-6 text-center text-[10px] text-muted-foreground/40 font-medium italic">
                                      Free models are loading…
                                    </div>
                                  )}
                                </div>
                                <div className="px-3 py-2 border-t border-border/30 text-[10px] text-muted-foreground/60">
                                  Free models only as a guest.{' '}
                                  <Link to="/login" className="font-semibold text-primary hover:underline">Log in</Link>{' '}
                                  to choose any model.
                                </div>
                              </div>
                            </>
                          )}
                        </div>
                      ) : (
                      <div className="relative min-w-0" ref={dropdownRef}>
                        <button
                          onClick={() => setShowModelDropdown(!showModelDropdown)}
                          className={cn(
                            "flex items-center gap-1.5 sm:gap-2 h-11 md:h-8 px-2.5 sm:px-3 rounded-full md:rounded-md transition-colors text-xs font-medium border min-w-0 max-w-[40vw] sm:max-w-none",
                            showModelDropdown
                              ? "bg-primary/10 border-primary/30 text-primary"
                              : "border-transparent text-muted-foreground/50 hover:text-muted-foreground hover:bg-muted/40"
                          )}
                        >
                          <span className="text-sm leading-none flex items-center">
                            {dynamicProviders.find(p => p.slug === llmProvider)?.icon ? (
                              <span>{dynamicProviders.find(p => p.slug === llmProvider)?.icon}</span>
                            ) : (
                              <Cpu size={14} className="shrink-0" />
                            )}
                          </span>
                          <span className="inline max-w-[22vw] sm:max-w-[120px] truncate">
                            {dynamicProviders.find(p => p.slug === llmProvider)?.models.find(m => m.value === llmModel)?.name || 'Select model'}
                          </span>
                          {/* Only when it is doing something. A badge reading
                              "Default" on every model would be noise, and one
                              shown for a model with no effort control would be
                              a claim about a setting that is not applied. */}
                          {/* Whose usage this turn spends has to be visible
                              without opening the picker. */}
                          {llmProvider === 'chatgpt' && (
                            <span className="hidden sm:inline px-1.5 py-0.5 rounded text-[9px] font-bold bg-muted text-muted-foreground shrink-0">
                              ChatGPT plan
                            </span>
                          )}
                          {effortSupported && llmEffort && (
                            <span className="hidden sm:inline px-1.5 py-0.5 rounded text-[9px] font-bold bg-primary/10 text-primary shrink-0">
                              {EFFORT_LABELS[llmEffort] ?? llmEffort}
                            </span>
                          )}
                          <ChevronDown className={cn("w-3 h-3 transition-transform duration-200", showModelDropdown && "rotate-180")} />
                        </button>

                        {showModelDropdown && (
                          <>
                            {/* Backdrop */}
                            <div className="fixed inset-0 z-[9998]" onClick={() => setShowModelDropdown(false)} />
                            
                            <div className="absolute top-[calc(100%+8px)] right-0 w-[300px] max-w-[calc(100vw-2rem)] bg-card border border-border rounded-md shadow-lg z-[9999] backdrop-blur-2xl overflow-hidden animate-in slide-in-from-bottom-3 fade-in duration-200">
                              
                              {/* Provider Grid */}
                              <div className="p-3 border-b border-border/30">
                                <label className="text-[11px] font-semibold text-muted-foreground mb-2 block px-1">AI provider</label>
                                <div className="grid grid-cols-4 gap-1.5">
                                  {dynamicProviders.map(p => (
                                    <button
                                      key={p.slug}
                                      onClick={() => {
                                        setLlmProvider(p.slug);
                                        if (p.models.length > 0 && llmProvider !== p.slug) {
                                          saveLLMSettings(p.slug, p.models[0].value);
                                        }
                                      }}
                                      className={cn(
                                        "flex flex-col items-center gap-1 p-2 rounded-md border text-center transition-colors",
                                        llmProvider === p.slug
                                          ? "bg-primary/10 border-primary/30 text-primary shadow-sm ring-1 ring-primary/10"
                                          : "border-transparent hover:bg-muted/50 text-muted-foreground hover:text-foreground",
                                        !p.has_credentials && p.slug !== 'ollama' && "opacity-40"
                                      )}
                                    >
                                      <span className="text-lg leading-none">{p.icon}</span>
                                      <span className="text-[8px] font-bold truncate w-full">{p.name}</span>
                                    </button>
                                  ))}
                                </div>
                              </div>

                              {/* Search */}
                              <div className="px-3 pt-2.5 pb-1.5">
                                <div className="relative">
                                  <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3 h-3 text-muted-foreground/30" />
                                  <input
                                    id="model-search-input"
                                    name="model-search"
                                    type="text"
                                    placeholder="Search models..."
                                    value={modelSearchQuery}
                                    onChange={(e) => setModelSearchQuery(e.target.value)}
                                    className="w-full bg-muted/30 border border-border/20 pl-7 pr-3 py-1.5 rounded-md text-[11px] focus:ring-1 focus:ring-primary/30 outline-none placeholder:text-muted-foreground/30"
                                    onClick={(e) => e.stopPropagation()}
                                  />
                                </div>
                              </div>

                              {/* Model List */}
                              <div className="max-h-[220px] overflow-y-auto px-2 pb-2 space-y-0.5 scrollbar-thin scrollbar-thumb-border">
                                {dynamicProviders.find(p => p.slug === llmProvider)?.models
                                  .filter(m => {
                                    const q = modelSearchQuery.toLowerCase().trim();
                                    if (!q) return true;
                                    return m.name.toLowerCase().includes(q) || m.value.toLowerCase().includes(q) || (q === 'free' && m.is_free);
                                  })
                                  .map(m => (
                                    <button
                                      key={m.value}
                                      onClick={() => {
                                        saveLLMSettings(llmProvider, m.value);
                                        setShowModelDropdown(false);
                                      }}
                                      className={cn(
                                        "w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-left transition-colors text-[12px]",
                                        llmModel === m.value
                                          ? "bg-primary text-primary-foreground shadow-md shadow-primary/20 font-bold"
                                          : "hover:bg-muted/50 text-foreground/70 font-medium"
                                      )}
                                    >
                                      <span className="flex-1 min-w-0">
                                        <span className="truncate block">{m.name}</span>
                                      </span>
                                      {m.is_free && (
                                        <span className={cn(
                                          "text-[7px] font-semibold  px-1.5 py-0.5 rounded shrink-0",
                                          llmModel === m.value
                                            ? "bg-primary-foreground/20 text-primary-foreground"
                                            : "bg-success-subtle text-emerald-500 border border-border"
                                        )}>Free</span>
                                      )}
                                    </button>
                                  ))}
                                {(() => {
                                  const filtered = (dynamicProviders.find(p => p.slug === llmProvider)?.models || [])
                                    .filter(m => {
                                      const q = modelSearchQuery.toLowerCase().trim();
                                      if (!q) return true;
                                      return m.name.toLowerCase().includes(q) || m.value.toLowerCase().includes(q) || (q === 'free' && m.is_free);
                                    });
                                  return filtered.length === 0 ? (
                                    <div className="py-6 text-center text-[10px] text-muted-foreground/40 font-medium italic">
                                      No models match "{modelSearchQuery}"
                                    </div>
                                  ) : null;
                                })()}
                              </div>

                              {/* The ChatGPT plan has no key to paste: it
                                  is a sign-in, and this is where it happens.
                                  Draws nothing on a server where the feature
                                  is off. */}
                              {llmProvider === 'chatgpt' && (
                                <ChatGPTPlanPanel onChanged={() => { void refreshModels(); }} />
                              )}

                              {/* Renders nothing when this model has no effort
                                  control, which is most of the catalogue. */}
                              <EffortPicker
                                available={effortLevels}
                                value={llmEffort}
                                onChange={saveEffort}
                              />
                            </div>
                          </>
                        )}
                      </div>
                      )}
    </div>
  );

  return (
    <FilePreviewProvider
      docked
      storageKey={conversationId ? `pane:${conversationId}` : undefined}
      onOpenChange={setPaneOpen}
      onSendText={sendHandOff}
    >
    <div className="flex h-full w-full bg-background overflow-hidden relative">
      <AutoOpenFiles
        files={live.files}
        browser={live.browser}
        running={isLoading}
        turnKey={turnSeq}
        enabled={autoOpenPane}
      />
      {/* No decorative wash. The three blurred orbs that used to sit here were
          off-palette (raw `purple-500`, not the `--agent` violet) and pushed a
         morphic look the Fluent tokens do not have. An answer surface
          reads better on a flat canvas — the content is the ornament. */}

      {/* Guest banner — encourage login without blocking chat. It carries its
          own in-flow menu button, so banner + header read as one top bar. */}
      {isGuest && <GuestBanner model={llmModel} />}

      {/* 1. History sidebar: an overlay drawer on phones, a column on desktop */}
      <ChatHistorySidebar
        open={showHistory}
        onClose={() => setShowHistory(false)}
        conversations={conversations}
        activeId={conversationId}
        runningKeys={runningKeys}
        onNewConversation={startNewConversation}
        onOpenConversation={loadConversation}
        onDeleteConversation={handleDeleteConversation}
        onRenameConversation={renameConversation}
      />
      {pendingDeleteId && (
        <ConfirmDialog
          title="Delete conversation"
          body={pendingDeleteLive > 0
            ? `This chat has ${pendingDeleteLive} ${pendingDeleteLive === 1 ? 'task' : 'tasks'} running. Deleting it will stop ${pendingDeleteLive === 1 ? 'it' : 'them'}.`
            : 'Are you sure you want to delete this conversation?'}
          confirmLabel="Delete"
          onCancel={() => setPendingDeleteId(null)}
          onConfirm={() => {
            const id = pendingDeleteId;
            setPendingDeleteId(null);
            void deleteConversation(id);
          }}
        />
      )}

      {/* 2. Main Chat Area */}
      <div className="flex-1 flex flex-col h-full relative min-w-0 z-10 transition-colors duration-300">

        <ChatHeader
          isGuest={isGuest}
          historyOpen={showHistory}
          onOpenHistory={() => setShowHistory(true)}
          session={currentSession}
          restoring={isRestoring && !currentSession}
          orgs={orgData?.orgs ?? []}
          newChatOrgId={newChatOrg !== undefined ? newChatOrg : (orgData?.active_org_id ?? null)}
          onNewChatOrgChange={setNewChatOrg}
          mode={autonomy}
          onModeChange={(next) => void setMode(next)}
          runSettings={runSettings}
          onSaveSettings={(patch) => { void handleSaveSessionSettings(patch); }}
          onEditSettings={() => {
            setSystemPromptDraft(currentSession?.system_prompt || '');
            setShowSessionSettings(true);
          }}
        />

        {openChangeSetId !== null && (
          <ChangesSheetContainer setId={openChangeSetId} onClose={() => setOpenChangeSetId(null)} />
        )}

        {/* Per-chat settings: system prompt + memory. */}
        {showSessionSettings && currentSession && (
          <ChatSettingsDialog
            session={currentSession}
            isGuest={isGuest}
            promptDraft={systemPromptDraft}
            onPromptDraftChange={setSystemPromptDraft}
            saving={isSavingSettings}
            onSave={handleSaveSessionSettings}
            onClose={() => setShowSessionSettings(false)}
            readAloud={readAloud}
            onToggleReadAloud={() => setReadAloud((v) => !v)}
            autoOpenPane={autoOpenPane}
            onToggleAutoOpenPane={() => setAutoOpenPane((v) => !v)}
            tab={settingsTab}
            onTabChange={setSettingsTab}
            // Guests have no stored conversation to inspect.
            contextView={isGuest ? undefined : <ChatContextView sessionId={currentSession.id} />}
          />
        )}

        {/* Transcript + plan rail: the panel sits beside the scroll area on
            wide screens and collapses to a bottom sheet on phones. */}
        <div ref={transcriptRowRef} className="flex min-h-0 flex-1">
        {/* Dynamic Transition Area */}
        <div
          className={cn(
            "flex-1 min-w-0 overflow-y-auto px-4 md:px-6 transition-colors duration-1000 ease-in-out relative",
            // Initial state: centre the hero with auto margins, not
            // justify-center, which clips its top when the window is short.
            // Transcript: only enough head room to clear the sticky header —
            // the previous pt-8 sat on top of the 3rem turn rhythm below and
            // read as an unexplained empty band above the first message.
            isInitialState ? "flex flex-col py-4" : "pt-3 pb-24"
          )}
          onMouseUp={syncSelection}
          onKeyUp={syncSelection}
        >
          <TextSelectionMenu
            position={selectionPos}
            onClose={dismissSelection}
            onCopy={() => {
              copySelection();
              toast.success('Text copied to clipboard');
            }}
            onReference={() => {
              if (referenceSelection()) textareaRef.current?.focus();
            }}
          />

          <div className={cn(
            "max-w-4xl 2xl:max-w-5xl mx-auto w-full relative",
            isInitialState ? "my-auto flex flex-col items-center" : "space-y-6"
          )}>
            {showSkeleton ? (
              <TranscriptSkeleton />
            ) : isInitialState ? (
              <ChatWelcome
                isGuest={isGuest}
                userName={authUser?.display_name || authUser?.name || undefined}
                conversations={conversations}
                pendingCount={pendingHitl.length}
                onPick={(text) => { setInput(text); textareaRef.current?.focus(); }}
                onOpenConversation={(id) => void loadConversation(id)}
              />
            ) : (
              // Message List. One continuous thread: 24px on phones, 32px on
              // desktop. The old 48px rhythm plus the 40px separator padding
              // below stacked to ~88px of white between an answer's footer
              // and the next question, which read as separate pages.
              <div className="space-y-6 md:space-y-8">
                {messages.map((message, index) => (
                  <ChatMessageItem
                    /* Keyed by id, not index: rewind, edit and delete all
                       splice `messages`, and index keys re-mount the whole tail
                       — replaying the entrance animation on messages nobody
                       touched. Optimistic rows fall back to the index until
                       the `status` frame hands them their database id. */
                    key={String(message.id ?? `pending-${index}`)}
                    message={message}
                    userName={authUser?.display_name || authUser?.name || undefined}
                    onSendText={sendHandOff}
                    isLatest={index === messages.length - 1}
                    index={index}
                    followingCount={messages.length - 1 - index}
                    animate={message.id !== settledId && !restoredIds.has(message.id)}
                    deleting={deletingMsgId === message.id}
                    copied={copiedId === `msg-${index}`}
                    isSpeaking={speech.speakingId === message.id}
                    speakLoading={speech.loadingId === message.id}
                    isPanelOpen={isPanelOpen}
                    togglePanel={togglePanel}
                    confirmBusy={confirmBusy}
                    onCopy={() => {
                      // `message.content` is the markdown source, not the
                      // rendered text: pasting a table or a fence into an editor
                      // should keep its structure. `copyText` handles the origin
                      // that has no `navigator.clipboard`.
                      void copyText(message.content).then((copied) => {
                        if (!copied) {
                          toast.error('Could not copy to the clipboard');
                          return;
                        }
                        setCopiedId(`msg-${index}`);
                        setTimeout(() => setCopiedId(null), 2000);
                      });
                    }}
                    onSpeak={(messageId, text) => speech.toggle(messageId, text)}
                    onDelete={handleDeleteMessage}
                    onRewrite={handleRewriteMessage}
                    onRewind={handleRewindAfterMessage}
                    onEdit={handleEditMessage}
                    onSwitchVersion={(toId) => { void switchVersion(toId); }}
                    versionsDisabled={isLoading || versionSwitching}
                    onCommandConfirm={(name: string, args: Record<string, unknown>, confirm: Record<string, unknown>) => {
                      void runCommandConfirm(name, args, confirm);
                    }}
                    onReviewSolution={(id, kind) => handleReviewSolution(id, kind)}
                    onOpenChanges={setOpenChangeSetId}
                    onDraftAction={(id, action) => { void handleDraftAction(id, action); }}
                    draftBusy={draftBusyId != null
                      && (message.metadata as { solution_draft?: { id?: number } } | undefined)?.solution_draft?.id === draftBusyId}
                  />
                ))}

                {isLoading && (() => {
                  /* One colour, not six. Every phase here is the agent working
                     unattended, and the token rule says that is violet — a
                     different hue per phase was decoration that implied a
                     distinction the states do not have. The icon shape already
                     says which phase it is. Sized to match the settled
                     "Answer" label so the row does not resize mid-stream. */
                  const statusMessage = live.status?.message || 'Thinking...';

                  /* Hoisted because it renders in one of two slots — above the
                     answer before any text arrives, below it afterwards. */
                  const statusPanel = (
                    <>
                      <div className="flex items-center justify-between gap-2.5">
                        <div className="flex items-center gap-2">
                          {/* Keyed on the text: a new phase fades in rather than the words
                              swapping in place. The pulse lives on the wrapper so the
                              fade and the pulse do not fight over one animation. */}
                          <span className="animate-pulse">
                            <span key={statusMessage} className="inline-block text-[15px] font-semibold text-foreground/80 animate-fade-in">{statusMessage}</span>
                          </span>
                          <ThinkingTimer active={isLoading} />
                          <LiveTurnCost usage={live.turnUsage} />
                        </div>
                        {live.thinking && (
                          <button
                            onClick={() => setIsReasoningExpanded(!isReasoningExpanded)}
                            className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-primary/5 border border-primary/10 hover:bg-primary/10 transition-colors text-[10px] font-semibold  text-primary/60"
                          >
                            {isReasoningExpanded ? 'Hide reasoning' : 'View reasoning'}
                            <ChevronDown className={cn("w-3 h-3 transition-transform duration-300", isReasoningExpanded && "rotate-180")} />
                          </button>
                        )}
                      </div>

                      {live.thinking && isReasoningExpanded && (
                        <div className="mt-2 p-4 rounded-md bg-muted/30 border border-border/40 animate-in fade-in slide-in-from-top-2 duration-300">
                          <div className="flex items-center gap-2 mb-3">
                            <span className="text-[10px] font-semibold  text-muted-foreground/60">Reasoning</span>
                          </div>
                          <div className="prose prose-sm dark:prose-invert max-w-none text-muted-foreground/80 italic font-medium leading-relaxed">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>
                              {live.thinking}
                            </ReactMarkdown>
                          </div>
                        </div>
                      )}
                    </>
                  );

                  // Agents have worked in this turn so far: then the reply is a
                  // block, and its header carries the steps and the workers.
                  const liveWorked = live.activity.length > 0 || live.files.length > 0
                    || live.workerPlans.length > 0 || Boolean(live.agentRun?.execution_id)
                    || live.codeExecutions.length > 0;
                  const liveHeader = (
                    <AssistantHeader
                      right={(
                        <>
                          {liveWorked && <span>{formatSteps(live.activity.length)}</span>}
                          {workerCount > 0 && (
                            <span>working · {workerCount} {workerCount === 1 ? 'worker' : 'workers'}</span>
                          )}
                          <ThinkingTimer active={isLoading} />
                        </>
                      )}
                    />
                  );

                  return (
                    /* Rendered as the last child of the message list, not as
                       a sibling of it: the list carries the 3rem turn rhythm, so
                       a block outside it sat 24px closer and the answer visibly
                       rose as it settled. Same "Answer" label, same left edge,
                       no avatar — the in-flight turn now occupies exactly the
                       slot the settled one will take. */
                    <TurnOrPlain
                      worked={liveWorked}
                      live
                      className="animate-in fade-in slide-in-from-bottom-2 duration-300"
                      header={liveHeader}
                    >
                      <div className="enter-each w-full space-y-3">
                        {/* Progress belongs above the answer only while there is
                            no answer yet. Once text is streaming it moves below,
                            so the first line of the reply sits directly under the
                            "Answer" label in both states — left above, it took
                            ~36px that vanished at settle and dropped the whole
                            answer upward at the exact moment it stopped moving. */}
                        {!live.content && statusPanel}

                        {/* Live Content Stream.

                            Same component and same wrapper classes as a settled
                            answer, deliberately. This was a bare <ReactMarkdown>
                            under different prose classes, so the instant a turn
                            finished the text it had spent the whole stream
                            rendering changed size, colour and leading, and bare
                            [1] refs turned into citation pills. Two renderers
                            for one string can only ever agree by coincidence.
                            No entrance animation either: this content persists
                            across the handoff, it does not arrive at it. */}
                        {live.content && (
                          <div className="prose prose-base dark:prose-invert max-w-none ai-chat-prose break-words min-w-0 text-[16px] leading-[1.75] text-foreground">
                            <MarkdownMessage content={streamedContent} sources={live.sources} streaming={isLoading} />
                          </div>
                        )}

                        {live.content && statusPanel}

                        {/* The plan, updated live — this is what turns forty
                            tool calls into something a person can follow.
                            When the run dispatched a team, the transcript
                            shows a one-line pill that focuses the side panel
                            instead of repeating the list. */}
                        {live.todos.length > 0 && plan.tasks.length > 0 && (() => {
                          const { done, total } = planProgress(plan.tasks);
                          return (
                            <button
                              onClick={() => {
                                document.getElementById('plan-panel')
                                  ?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                              }}
                              className="my-3 flex items-center gap-2 rounded-md border border-primary/30 bg-muted/20 px-3 py-1.5 text-[12px] text-muted-foreground hover:bg-muted/40"
                            >
                              <span className="font-medium text-foreground">Plan updated</span>
                              <span className="tabular-nums">({done}/{total})</span>
                              <span aria-hidden>→</span>
                            </button>
                          );
                        })()}

                        <FileCards files={live.files} />

                        {/* Team solutions read so far this turn: the same chip
                            the saved answer will show after a reload. */}
                        {live.solutionsUsed.length > 0 && (
                          <TeamSolutionsChip
                            items={live.solutionsUsed}
                            orgName={currentSession?.org_name ?? undefined}
                            onReview={(id, kind) => handleReviewSolution(id, kind)}
                          />
                        )}

                        {/* Artifacts as they arrive, before the turn is persisted. */}
                        {live.artifacts.map((art, i) => (
                          <HtmlArtifact key={`live-art-${i}`} artifact={art} artifactKey={`live-${i}`} />
                        ))}

                        {live.charts.map((chart, i) => (
                          <ChartArtifact key={`live-chart-${i}`} chart={chart} />
                        ))}

                        {/* The delegated run's card + command cards, live. */}
                        {live.agentRun?.execution_id && (
                          <CommandCard
                            card={{
                              type: 'agent_run',
                              agent_name: live.agentRun.agent_name,
                              execution_id: live.agentRun.execution_id,
                              status: live.agentRun.status,
                            }}
                            onNavigate={(path) => { window.location.href = path; }}
                          />
                        )}
                        {live.commandCard?.type && (
                          <CommandCard
                            card={live.commandCard}
                            busy={confirmBusy}
                            onConfirm={(confirm) => {
                              const cmd = pickedCommand;
                              if (cmd) void runCommandConfirm(cmd.name, {}, confirm);
                            }}
                            onNavigate={(path) => { window.location.href = path; }}
                          />
                        )}

                        {/* The step being worked on now, as one line. The full list of
                            steps is kept on the saved answer ("Steps"), and the plan in
                            the dock above the composer: a growing timeline here repeated
                            both and pushed the answer down while it was being written. */}
                        {live.activity.length > 0 && (() => {
                          const current = live.activity[live.activity.length - 1];
                          const isThought = current.type === 'thought';
                          const detail = isThought ? '' : stripXmlTags(
                            argText(current.args?.query) || argText(current.args?.question));
                          return (
                            <div className="flex min-w-0 items-center gap-2 text-[13px] leading-5 text-muted-foreground" aria-live="polite">
                              <Loader2 className="h-3 w-3 shrink-0 animate-spin" aria-hidden />
                              <span className="shrink-0 font-mono text-[12px] text-foreground/80">
                                {isThought ? 'thinking' : current.tool}
                              </span>
                              {detail && <span className="min-w-0 truncate">{detail}</span>}
                            </div>
                          );
                        })()}

                        {/* Live Code Timeline */}
                        {live.codeExecutions.length > 0 && (
                          <div className="space-y-3 animate-in fade-in duration-300 mt-4">
                            <button 
                              onClick={() => setIsLiveCodeExpanded(!isLiveCodeExpanded)}
                              className="flex items-center gap-3 px-1 mb-2 w-full group"
                            >
                              <Code className="w-4 h-4 text-emerald-500/60 group-hover:text-emerald-500 transition-colors" />
                              <span className="text-sm font-semibold  text-muted-foreground/90">Code sandbox</span>
                              <div className="h-px flex-1 bg-border/20" />
                              <ChevronDown className={cn("w-4 h-4 text-muted-foreground/40 transition-transform duration-300", isLiveCodeExpanded && "rotate-180")} />
                            </button>
                        
                            {isLiveCodeExpanded && (
                              <div className="space-y-3">
                                {live.codeExecutions.map((exec, i) => (
                                  <div key={i} className="rounded-md overflow-hidden border border-border bg-success-subtle animate-in slide-in-from-bottom-2 duration-300">
                                    <div className="px-4 py-2 bg-success-subtle flex items-center justify-between border-b border-emerald-500/10">
                                       <div className="flex items-center gap-2">
                                          <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                                          <span className="text-[10px] font-semibold text-emerald-600 ">Active Execution {i+1}</span>
                                       </div>
                                    </div>
                                    <div className="p-4 space-y-3">
                                       <pre className="text-[13px] text-foreground/80 font-mono bg-card p-3 rounded-md overflow-x-auto border border-white/5">
                                          <code>{exec.code}</code>
                                       </pre>
                                       {(exec.output || exec.result) && (
                                         <div className="space-y-1.5">
                                            <div className="flex items-center gap-2 px-1">
                                               <div className="h-px flex-1 bg-blue-500/10" />
                                               <span className="text-[9px] font-bold text-blue-500/60 uppercase">Console output</span>
                                               <div className="h-px flex-1 bg-blue-500/10" />
                                            </div>
                                            <pre className="text-[12px] text-blue-400/80 font-mono bg-zinc-950/30 p-3 rounded-md overflow-x-auto border border-blue-500/5 whitespace-pre-wrap">
                                               <code>{exec.output || exec.result}</code>
                                            </pre>
                                         </div>
                                       )}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Media Generation status (Visualize/Motion) */}
                        {(live.status?.phase === 'visualizing' || live.status?.phase === 'motion_generating') && (
                          <div className="mt-4 rounded-md border border-border bg-muted aspect-video max-w-sm w-full flex flex-col items-center justify-center gap-3 text-center p-6">
                            <div className="flex items-center gap-2 text-muted-foreground">
                              {live.status.phase === 'visualizing' ? (
                                  <ImageIcon className="w-6 h-6" />
                              ) : (
                                  <Video className="w-6 h-6" />
                              )}
                              <span className="text-sm font-semibold text-foreground">
                                  {live.status.phase === 'visualizing' ? 'Generating image' : 'Generating video'}
                              </span>
                            </div>
                            <p className="text-xs text-muted-foreground">
                                Working on your media — this stays here when done.
                            </p>
                          </div>
                        )}

                        {/* Live Discoveries Row — Sources and Media */}
                        {(live.sources.length > 0 || live.images.length > 0 || live.videos.length > 0) && (
                          <div className="mt-4 flex flex-wrap gap-2 animate-in fade-in duration-300">
                            {live.sources.length > 0 && (
                              <button
                                onClick={() => setIsLiveSourcesExpanded(!isLiveSourcesExpanded)}
                                className={cn(
                                  "flex items-center gap-2 px-3 py-1.5 rounded-md transition-colors border group",
                                  isLiveSourcesExpanded ? "bg-primary-subtle border-primary-line text-primary" : "bg-secondary border-border text-muted-foreground hover:bg-accent hover:text-foreground"
                                )}
                              >
                                <Globe2 className="w-3.5 h-3.5" />
                                <span className="text-[12px] font-medium">{live.sources.length} Sources</span>
                                <ChevronDown className={cn("w-3 h-3 transition-transform duration-300", isLiveSourcesExpanded && "rotate-180")} />
                              </button>
                            )}

                            {(live.images.length > 0 || live.videos.length > 0) && (
                              <button
                                onClick={() => setIsLiveMediaExpanded(!isLiveMediaExpanded)}
                                className={cn(
                                  "flex items-center gap-2 px-3 py-1.5 rounded-md transition-colors border group",
                                  isLiveMediaExpanded ? "bg-success-subtle border-emerald-500/30 text-emerald-600 shadow-sm" : "bg-muted/30 border-border/40 text-muted-foreground hover:bg-muted/50"
                                )}
                              >
                                <ImageIcon className={cn("w-3.5 h-3.5", isLiveMediaExpanded ? "text-emerald-600" : "text-muted-foreground/60 group-hover:text-emerald-500")} />
                                <span className="text-[12px] font-medium">{live.images.length + live.videos.length} Media</span>
                                <ChevronDown className={cn("w-3 h-3 transition-transform duration-300", isLiveMediaExpanded && "rotate-180")} />
                              </button>
                            )}
                          </div>
                        )}

                        {/* Live Expanded Areas */}
                        {live.sources.length > 0 && isLiveSourcesExpanded && (
                          <div className="mt-3 grid grid-cols-2 sm:grid-cols-3 gap-2 px-1 animate-in slide-in-from-top-2 duration-300">
                            {live.sources.slice(0, 3).map((source, i) => (
                              <MediaPreview 
                                key={i}
                                url={source.url}
                                type="link"
                                title={source.title}
                                thumbnail={source.thumbnail}
                                className="opacity-80 hover:opacity-100 animate-in zoom-in-95 duration-300"
                              />
                            ))}
                            {live.sources.length > 3 && (
                              <div className="flex items-center justify-center rounded-md border border-dashed border-border/40 bg-muted/20 text-[10px] font-bold text-muted-foreground/40 italic">
                                 +{live.sources.length - 3} more...
                              </div>
                            )}
                          </div>
                        )}

                        {(live.images.length > 0 || live.videos.length > 0) && isLiveMediaExpanded && (
                           <div className="mt-3 flex gap-3 overflow-x-auto pb-2 scrollbar-hide px-1 animate-in slide-in-from-top-2 duration-300">
                             {live.images.slice(0, 4).flatMap((img, i) => {
                               const url = img.image || img.url;
                               return url ? [(
                                 <MediaPreview
                                   key={`img-${i}`}
                                   url={url}
                                   type="image"
                                   className="w-32 h-20 shrink-0 shadow-sm"
                                 />
                               )] : [];
                             })}
                             {live.videos.slice(0, 4).flatMap((vid, i) => (
                               vid.url ? [(
                                 <MediaPreview
                                   key={`vid-${i}`}
                                   url={vid.url}
                                   type="video"
                                   className="w-32 h-20 shrink-0 shadow-sm"
                                 />
                               )] : []
                             ))}
                             {(live.images.length > 4 || live.videos.length > 4) && (
                               <div className="w-24 h-20 shrink-0 flex items-center justify-center rounded-md bg-muted/20 border border-dashed border-border/40 text-[9px] font-semibold text-muted-foreground/30  text-center px-2">
                                  +{live.images.length + live.videos.length - 8} more
                               </div>
                             )}
                           </div>
                        )}

                        {/* Progress bar */}
                        {!live.activity.length && (
                          <div className="w-48 h-0.5 bg-muted/30 rounded-full overflow-hidden">
                            <div className="h-full bg-primary/40 rounded-full animate-indeterminate-slide" />
                          </div>
                        )}
                      </div>
                    </TurnOrPlain>
                  );
                })()}
              </div>
            )}

            {isUploading && (
              <div className="flex gap-3 md:gap-6 animate-slide-up">
                <div className="w-10 h-10 rounded-md flex items-center justify-center shrink-0 border border-border/40 shadow-md bg-muted text-muted-foreground">
                  <Settings2 className="w-5 h-5"/>
                </div>
                <div className="min-w-0 flex-1 max-w-[92%] md:max-w-[85%] space-y-3">
                  <div className="bg-muted/30 p-4 rounded-md shadow-sm border border-border/40 inline-flex flex-col gap-3 min-w-[300px] max-w-sm w-full">
                    <div className="flex items-center gap-4">
                      <div className="w-10 h-10 rounded-md bg-background border border-border/50 flex items-center justify-center shrink-0">
                        <Loader2 className="w-5 h-5 text-primary animate-spin" />
                      </div>
                      <div className="flex-1">
                        <h4 className="text-sm font-bold animate-pulse text-foreground/80">Uploading file...</h4>
                        <p className="text-xs text-muted-foreground font-medium mt-0.5">Processing document contents</p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Approval: the assistant wants to run a tool that needs your OK */}
            {pendingToolCall && (
              <div className="animate-slide-up">
              <ToolApprovalCard
                call={pendingToolCall}
                onApprove={handleApproveTool}
                onDeny={handleDenyTool}
              />
              </div>
            )}

            {/* A question the assistant (or one of its agents) asked */}
            {pendingQuestion && !pendingToolCall && (
              <div className="animate-slide-up">
              <QuestionCard
                key={pendingQuestion.call_id}
                spec={pendingQuestion}
                onSubmit={handleAnswerQuestion}
                onSkip={handleSkipQuestion}
                busy={isLoading}
              />
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

          {(plan.tasks.length > 0 || plan.leases.length > 0 || plan.changes.length > 0) && (
            // `contents` so the anchor id does not disturb the flex row —
            // the rail and the phone sheet both live inside PlanPanel.
            <div id="plan-panel" className="contents">
              <PlanPanel
                todos={live.todos}
                todoHistory={live.todoHistory}
                tasks={plan.tasks}
                leases={plan.leases}
                changes={plan.changes}
                collapsed={planCollapsed}
              />
            </div>
          )}
        </div>

        {/* Dynamic Navigation/Input Area */}
        <footer className={cn(
          // pb uses the safe-area inset so the composer toolbar clears the
          // phone gesture bar (needs viewport-fit=cover in index.html).
          "shrink-0 transition-[padding] duration-slow ease-standard px-4",
          isInitialState
            ? "pb-[max(1.5rem,env(safe-area-inset-bottom))] md:pb-16"
            : "pb-[max(1.25rem,env(safe-area-inset-bottom))] md:pb-6 pt-2"
        )}>
          <div className="max-w-4xl 2xl:max-w-5xl mx-auto space-y-4">

            <div className="relative group/input">

              {/* Messages the agent is holding before they go out. Cancel stops
                  one while it is still waiting. */}
              <PendingSends
                holds={pendingSends.holds}
                onCancel={pendingSends.cancel}
                onSendNow={pendingSends.sendNow}
              />

              {/* The plan, pinned above the composer so it never scrolls
                  away. A team run shows it in the side panel instead. */}
              <div className="enter-each">
              {plan.tasks.length === 0 && dockPlan.history.length > 0 && (
                <PlanDock history={dockPlan.history} actions={dockPlan.actions}
                  live={dockPlan.live}
                  onToggle={!dockPlan.live && dockPlan.messageId !== undefined && !isGuest
                    ? togglePlanStep : undefined} />
              )}
              {/* Each agent working for this turn shows its own plan too. */}
              {dockWorkerPlans.map(wp => (
                <PlanDock key={wp.id} history={[wp.todos]} live={isLoading}
                  label={wp.label} />
              ))}
              </div>

              {/* No API key for this provider. Persistent like the blocked-file
                  notice: the fix (add + verify in Credentials) needs to stay
                  on screen while the user does it. */}
              {credentialError && !isGuest && (
                <div className="mb-2 flex items-start gap-2.5 rounded-md border border-amber-500/30 bg-warning-subtle
                                px-3.5 py-2.5 animate-in fade-in slide-in-from-bottom-2 duration-300">
                  <Shield className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                  <div className="flex-1 min-w-0">
                    <p className="text-[11px] leading-relaxed text-amber-600 dark:text-amber-400">
                      {credentialError}
                    </p>
                    <div className="mt-1.5 flex items-center gap-3">
                      <Link
                        to="/credentials"
                        className="text-[11px] font-bold text-amber-700 dark:text-amber-300 hover:underline"
                      >
                        Add + Verify key →
                      </Link>
                      <span className="text-[11px] text-amber-600/70 dark:text-amber-400/70">
                        Only verified keys are used.
                      </span>
                    </div>
                  </div>
                  <button
                    onClick={() => setCredentialError(null)}
                    aria-label="Dismiss"
                    className="shrink-0 rounded p-0.5 text-amber-600/60 transition-colors hover:bg-amber-500/20 hover:text-amber-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {/* A guest hit the free endpoint's rate limit. Persistent for
                  the same reason as the credential banner above: the fix
                  (log in / upgrade) needs to stay clickable after the toast
                  has gone. */}
              {guestRateLimited && isGuest && (
                <div className="mb-2 flex items-start gap-2.5 rounded-md border border-primary-line bg-primary-subtle
                                px-3.5 py-2.5 animate-in fade-in slide-in-from-bottom-2 duration-300">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                  <div className="flex-1 min-w-0">
                    <p className="text-[11px] leading-relaxed text-foreground">
                      {GUEST_RATE_LIMIT_MESSAGE}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-3">
                      <Link
                        to="/login"
                        className="text-[11px] font-bold text-primary hover:underline"
                      >
                        Log in →
                      </Link>
                      <Link
                        to="/signup"
                        className="text-[11px] font-bold text-primary hover:underline"
                      >
                        Create a free account
                      </Link>
                      <span className="text-[11px] text-muted-foreground">
                        Upgrade any time for higher limits.
                      </span>
                    </div>
                  </div>
                  <button
                    onClick={() => setGuestRateLimited(false)}
                    aria-label="Dismiss"
                    className="shrink-0 rounded p-0.5 text-muted-foreground/60 transition-colors hover:bg-primary/10 hover:text-foreground"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {/* An upload the model could not read. Deliberately persistent
                  rather than a toast: the fix is to change model, and the user
                  needs the message to still be on screen while they do it. */}
              {blockedAttachments && (
                <div className="mb-2 flex items-start gap-2.5 rounded-md border border-border bg-warning-subtle
                                px-3.5 py-2.5 animate-in fade-in slide-in-from-bottom-2 duration-300">
                  <FileIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                  <p className="flex-1 text-[11px] leading-relaxed text-amber-600 dark:text-amber-400">
                    {blockedAttachments.message}
                  </p>
                  <button
                    onClick={() => dismissBlockedAttachments()}
                    aria-label="Dismiss"
                    className="shrink-0 rounded p-0.5 text-amber-600/60 transition-colors hover:bg-amber-500/20 hover:text-amber-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {/* Input Capsule — bigger, with pills inside */}
              <div className="relative z-10">

                 {/* Active Reference Pill */}
                 {activeReference && (
                   <div className="flex animate-in fade-in slide-in-from-bottom-2 duration-300 absolute bottom-full mb-3 left-4">
                     <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-success-subtle border border-border rounded-md group">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="text-[10px] font-semibold  text-emerald-600 shrink-0">Reference</span>
                          <div className="w-px h-3 bg-emerald-500/30 shrink-0" />
                          <span className="text-xs font-medium text-emerald-700/80 truncate max-w-[300px] italic">"{activeReference.textSnippet}"</span>
                        </div>
                        <button 
                          onClick={() => clearReference()}
                          className="p-1 hover:bg-emerald-500/20 rounded-md transition-colors shrink-0 text-emerald-600/60 hover:text-emerald-600"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                     </div>
                   </div>
                 )}


                {/* Flat card, not a glowing capsule. The blurred primary wash
                    that used to bloom behind this on focus was the loudest
                    thing on the page; a border that turns primary plus the
                    standard focus ring says "focused" in the same language as
                    every other input in the app. */}
                {/* The border's colour is the approval level (plan, ask, auto,
                    full), so the level shows without opening anything. Focus
                    is the ring, not the border. */}
                <div className={cn(
                  "relative flex flex-col bg-card border rounded-md shadow-sm transition-colors duration-150 focus-within:ring-1 focus-within:ring-ring",
                  approvalBorderClass(autonomy),
                )}>
                  {/* Full auto never asks: say so where the eye already is. */}
                  {!isGuest && autonomy === 'full' && (
                    <span className="pointer-events-none absolute right-3 top-2 z-10 font-mono text-[11px] font-semibold text-destructive">
                      Never asks
                    </span>
                  )}
                  {/* Phone "+" sheet: opens from the "+" button below sm only. */}
                  {!isGuest && composerSheetOpen && (
                    <ComposerMoreSheet
                      onClose={() => setComposerSheetOpen(false)}
                      onAttach={handlePickFiles}
                      onCommands={() => {
                        setCommandError(null);
                        setPaletteOpen(true);
                        textareaRef.current?.focus();
                      }}
                      commandsDisabled={isLoading}
                      searchOn={activeIntent === 'search'}
                      onToggleSearch={() => toggleIntent('search')}
                      researchOn={activeIntent === 'research'}
                      onToggleResearch={() => toggleIntent('research')}
                      mode={autonomy}
                      onModeChange={(next) => void setMode(next)}
                    />
                  )}
                  {/* The `/` palette: fuzzy match, ↑/↓, Enter/Tab, Esc. */}
                  {!isGuest && (
                    <CommandPalette
                      open={paletteOpen && !isLoading}
                      commands={commands}
                      query={(splitCommandLine(input)?.name ?? '').replace(/^\//, '') || (input.replace(/^\s+/, '').startsWith('/') ? input.replace(/^\s+\//, '').replace(/^\//, '').split(/\s/)[0] ?? '' : '')}
                      onPick={(command) => {
                        setPickedCommand(command);
                        setCommandChips([]);
                        setCommandArgText('');
                        // Leave the task text in the box after the name; the
                        // payload carries the structured command, the text
                        // carries what the user typed to say. Prose typed
                        // before opening the palette (e.g. via the Commands
                        // button) is kept as the task, never discarded.
                        setInput(prefillCommandInput(input, command.name));
                        setPaletteOpen(false);
                        textareaRef.current?.focus();
                      }}
                      onClose={() => setPaletteOpen(false)}
                    />
                  )}
                  {/* Textarea row */}
                  <div className="relative p-4 pb-0">
                    {/* Phone: Search and Deep research live in the "+" sheet,
                        so their state shows here as a chip that turns them off. */}
                    {!isGuest && (activeIntent === 'search' || activeIntent === 'research') && (
                      <div className="mb-2 flex sm:hidden flex-wrap items-center gap-1.5 px-2">
                        <span className="inline-flex min-h-[44px] items-center gap-1 rounded-md border border-primary/30 bg-primary/5 pl-2.5 pr-1 text-[13px] font-medium text-foreground">
                          {activeIntent === 'search' ? 'Searching the web' : 'Deep research'}
                          <button
                            type="button"
                            onClick={() => toggleIntent(activeIntent)}
                            aria-label={activeIntent === 'search' ? 'Turn off search' : 'Turn off deep research'}
                            className="flex h-11 w-11 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </span>
                      </div>
                    )}
                    {/* Files attached to this chat. Each chip is a file the
                        agent works with: `/Chat/<name>` for its file tools
                        and the attachment id for `read_attachment_text`. */}
                    {!isGuest && attachedFiles.length > 0 && (
                      <div className="mb-2 flex flex-wrap items-center gap-1.5 px-2" aria-label="Files attached to this chat">
                        {attachedFiles.map((f) => (
                          <span
                            key={f.id}
                            title={f.vfsPath ? `Working file: ${f.vfsPath} — the agent works with this file` : 'The agent works with this file'}
                            className="inline-flex min-h-[28px] max-w-full items-center gap-1.5 rounded-md border border-primary/30 bg-primary/5 px-2 py-1 text-[12px] font-medium text-foreground"
                          >
                            <FileIcon className="h-3.5 w-3.5 shrink-0 text-primary" />
                            <span className="max-w-[180px] truncate sm:max-w-[240px]">{f.name}</span>
                            {f.vfsPath && (
                              <span className="hidden sm:inline max-w-[160px] truncate font-mono text-[11px] text-muted-foreground">
                                {f.vfsPath}
                              </span>
                            )}
                          </span>
                        ))}
                      </div>
                    )}
                    {/* Picked command + chips: the structured input, shown as
                        chips carrying ids — never re-resolved names. */}
                    {pickedCommand && (
                      <div className="mb-2 flex flex-wrap items-center gap-1.5 px-2">
                        <span className="inline-flex min-h-[28px] items-center rounded-md bg-primary/10 px-2 py-1 font-mono text-[12px] font-bold text-primary">
                          /{pickedCommand.name}
                        </span>
                        {commandChips.map((chip) => (
                          <span
                            key={`${chip.arg}:${chip.id}`}
                            className="inline-flex min-h-[28px] items-center gap-1 rounded-md border border-primary/30 bg-primary/5 px-2 py-1 text-[12px] font-medium text-foreground"
                          >
                            {chip.label}
                            <button
                              onClick={() => setCommandChips((prev) => prev.filter((c) => c !== chip))}
                              aria-label={`Remove ${chip.label}`}
                              className="flex h-5 w-5 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
                            >
                              <X className="h-3 w-3" />
                            </button>
                          </span>
                        ))}
                        <button
                          onClick={() => {
                            setPickedCommand(null);
                            setCommandChips([]);
                            setCommandArgText('');
                            setPaletteOpen(false);
                          }}
                          aria-label="Clear command"
                          className="flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                    {/* A typed command that failed to parse: 400 under the
                        input, text left in place — never a model turn. */}
                    {commandError && (
                      <div className="mb-2 flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2">
                        <p className="flex-1 text-[12px] text-destructive">{commandError}</p>
                        <button
                          onClick={() => setCommandError(null)}
                          aria-label="Dismiss"
                          className="shrink-0 rounded p-0.5 text-destructive/60 hover:bg-destructive/10"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                    <textarea
                      id="chat-input-textarea"
                      name="chat-input"
                      ref={textareaRef}
                      value={input}
                      onChange={(e) => {
                        const next = e.target.value;
                        setInput(next);
                        // `/` at the start opens the palette; anywhere else
                        // is plain text (a path mid-sentence never triggers).
                        if (!isGuest && !isLoading) {
                          const atStart = next.replace(/^\s+/, '').startsWith('/');
                          setPaletteOpen(atStart && !pickedCommand);
                          if (atStart) setCommandError(null);
                        }
                      }}
                      onKeyDown={(e) => {
                        // Tab writes the suggested question into the empty box.
                        if (e.key === 'Tab' && !e.shiftKey && composerSuggestion) {
                          e.preventDefault();
                          acceptSuggestion();
                          return;
                        }
                        if (e.key === 'Enter' && !e.shiftKey) {
                          // With the palette open, Enter picks the command.
                          if (paletteOpen) return;
                          e.preventDefault();
                          handleSend();
                        }
                        // Shift+Tab cycles Ask → Auto → Plan without leaving the keyboard.
                        if (e.key === 'Tab' && e.shiftKey && !isGuest) {
                          e.preventDefault();
                          cycleMode();
                        }
                        if (e.key === 'Escape' && paletteOpen) {
                          e.preventDefault();
                          setPaletteOpen(false);
                        }
                      }}
                      onPaste={(e) => {
                        const items = e.clipboardData?.items;
                        if (!items) return;
                        for (let i = 0; i < items.length; i++) {
                          if (items[i].kind === 'file') {
                            const file = items[i].getAsFile();
                            if (file) {
                              e.preventDefault();
                              processFile(file);
                              return;
                            }
                          }
                        }
                      }}
                      placeholder={composerSuggestion ?? (activeIntent !== 'normal' ? `Type your ${activeIntent} query...` : "Ask anything...")}
                      aria-describedby={composerSuggestion ? 'chat-input-suggestion-hint' : undefined}
                      className={cn(composerSuggestion && "pr-16", "w-full min-h-[56px] max-h-[200px] px-2 py-2 bg-transparent border-none focus:ring-0 focus:outline-none resize-none text-[17px] font-medium placeholder:text-muted-foreground/50 scrollbar-none leading-[1.7] tracking-[-0.01em]")}
                      rows={2}
                    />
                    {/* The Tab key, drawn as a button so a phone (no Tab key)
                        can accept the suggestion with a tap. */}
                    {composerSuggestion && (
                      <button
                        type="button"
                        id="chat-input-suggestion-hint"
                        onClick={acceptSuggestion}
                        aria-label="Write the suggested question into the box (Tab)"
                        title="Press Tab to use this suggestion"
                        className="absolute bottom-2 right-6 z-10 inline-flex h-7 items-center rounded-md border border-border bg-muted/60 px-2 font-mono text-[11px] font-semibold text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground animate-in fade-in duration-300"
                      >
                        Tab
                      </button>
                    )}
                  </div>

                  {/* Bottom toolbar — pills + voice + model + send, all inside the chatbox */}
                  <div className="flex items-center justify-between px-2 sm:px-3 pb-3 pt-1 gap-1.5 sm:gap-2">
                    {/* Left: intent pills */}
                    <div className="flex items-center gap-1.5 min-w-0 flex-1 basis-0">
                      <div className="flex items-center gap-1.5 min-w-0 max-w-full overflow-x-auto scrollbar-none scroll-rail pr-1">
                        {/* Attach a file to this chat. Uploads land in `/Chat/`
                            and the marker's `attachment_id` is what the next
                            turn reads — the file the agent works with. Hidden
                            for guests, who have no upload endpoint. */}
                        {!isGuest && (
                          <>
                            <input
                              ref={fileInputRef}
                              type="file"
                              multiple
                              className="hidden"
                              aria-hidden
                              tabIndex={-1}
                              onChange={handleFileInputChange}
                            />
                            {/* Phone: one "+" opens the sheet with every tool
                                the row hides below sm (44px). */}
                            <button
                              type="button"
                              onClick={() => setComposerSheetOpen(true)}
                              disabled={isUploading}
                              aria-label="More options"
                              title="More options"
                              className={cn(
                                "flex sm:hidden items-center justify-center h-11 w-11 rounded-full shrink-0 border",
                                "transition-[color,background-color,border-color,transform] duration-200 ease-out active:scale-95",
                                "disabled:opacity-40",
                                attachedFiles.length > 0
                                  ? 'bg-primary/10 border-primary/30 text-primary'
                                  : "border-transparent text-muted-foreground hover:bg-secondary",
                              )}
                            >
                              {isUploading
                                ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                : <Plus className="w-4 h-4" />}
                            </button>
                            {/* Phone: the approval level, always readable in
                                its colour, one tap from changing (the header
                                select is desktop-only). */}
                            <button
                              type="button"
                              onClick={() => setComposerSheetOpen(true)}
                              aria-label={`Approval: ${AUTONOMY_COPY[autonomy].label}. Change`}
                              // 44px to tap; the pill drawn inside is 32px so it reads as a chip.
                              className="flex sm:hidden h-11 items-center shrink-0 max-w-[11rem] min-w-0"
                            >
                              <span className={cn(
                                "flex h-8 min-w-0 items-center gap-1.5 pl-2.5 pr-2 rounded-full border text-xs font-medium",
                                approvalSelectClass(autonomy),
                              )}>
                                <ShieldCheck className="w-3.5 h-3.5 shrink-0" aria-hidden />
                                <span className="truncate">{AUTONOMY_COPY[autonomy].label}</span>
                                <ChevronDown className="w-3 h-3 shrink-0 opacity-60" aria-hidden />
                              </span>
                            </button>
                            {/* Desktop (and up): attach straight away. */}
                            <button
                              onClick={handlePickFiles}
                              disabled={isUploading}
                              aria-label="Attach a file to this chat"
                              title={attachedFiles.length > 0
                                ? `Attach a file (${attachedFiles.length} attached — the agent works with these)`
                                : 'Attach a file to this chat'}
                              className={cn(
                                "hidden sm:flex items-center justify-center h-8 w-8 rounded-md shrink-0 border",
                                "transition-[color,background-color,border-color,transform] duration-200 ease-out active:scale-95",
                                "disabled:opacity-40",
                                attachedFiles.length > 0
                                  ? 'bg-primary/10 border-primary/30 text-primary'
                                  : "border-transparent text-muted-foreground/50 hover:text-muted-foreground hover:bg-muted/40",
                              )}
                            >
                              {isUploading
                                ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                : <Plus className="w-4 h-4" />}
                            </button>
                          </>
                        )}
                        {/* Slash commands, without typing `/`. Typing a
                            leading slash is undiscoverable — on a phone
                            keyboard it is two taps away behind the symbols
                            page — so this opens the same palette the slash
                            opens. Hidden for guests, who have no commands. */}
                        {!isGuest && (
                          <button
                            onClick={() => {
                              if (isLoading) return;
                              setCommandError(null);
                              setPaletteOpen((open) => !open);
                              textareaRef.current?.focus();
                            }}
                            disabled={isLoading}
                            aria-label="Open slash commands"
                            aria-expanded={paletteOpen}
                            title="Slash commands ( / )"
                            className={cn(
                              "hidden sm:flex items-center gap-1.5 h-8 px-3 rounded-md text-[10px] font-bold shrink-0 border",
                              "transition-[color,background-color,border-color,transform] duration-200 ease-out active:scale-95",
                              "disabled:opacity-40",
                              paletteOpen
                                ? 'bg-primary/10 border-primary/30 text-primary'
                                : "border-transparent text-muted-foreground/50 hover:text-muted-foreground hover:bg-muted/40",
                            )}
                          >
                            <Slash className="w-3.5 h-3.5" />
                            {/* Label stays on phones too, like Search/Research:
                                an icon alone says nothing about what tapping
                                it opens. The row scrolls if space runs out. */}
                            <span className="inline">
                               Commands
                            </span>
                          </button>
                        )}
                        {[
                          // Coding / Files / Workflow removed along with the
                          // server-side tools that backed them. A pill that sets
                          // an intent the backend no longer honours is worse than
                          // no pill: it silently does nothing.
                          { key: 'search' as const, icon: <Search className="w-3.5 h-3.5" />, label: 'Search', color: 'blue' },
                          { key: 'research' as const, icon: <Globe2 className="w-3.5 h-3.5" />, label: 'Research', color: 'purple' },
                        ].map(tool => (
                          <button
                            key={tool.key}
                            onClick={() => toggleIntent(tool.key)}
                            className={cn(
                              "hidden sm:flex items-center gap-1.5 h-8 px-3 rounded-md text-[10px] font-bold shrink-0 border",
                              "transition-[color,background-color,border-color,transform] duration-200 ease-out active:scale-95",
                              activeIntent === tool.key
                                ? tool.color === 'blue' ? 'bg-blue-500/15 border-blue-500/40 text-blue-500'
                                : 'bg-purple-500/15 border-purple-500/40 text-purple-500'
                              : "border-transparent text-muted-foreground/50 hover:text-muted-foreground hover:bg-muted/40",
                              isLocked && tool.key === lockedIntent && activeIntent !== lockedIntent && "border-dashed border-muted-foreground/30 opacity-60"
                            )}
                          >
                            {tool.icon}
                            {/* Labels stay on phones too: two pills fit, and
                                an icon alone says nothing about what tapping
                                it changes. The row scrolls if a third returns. */}
                            <span className="inline">
                               {tool.label}
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>

                    {/* Right: model + voice + send. shrink-0 so the send
                        button is never squeezed off screen; min-w-0 plus the
                        viewport caps below so queued/dropped badges and the
                        model label truncate instead of colliding on phones. */}
                    <div className="flex items-center gap-1 sm:gap-1.5 min-w-0 shrink-0">

                      {/* What is waiting for the running turn. Shown next to
                          the button that queued it, because the message has
                          left the composer and the user needs to see it went
                          somewhere. `dropped` appears only on overflow — a
                          steer someone believes was accepted and that vanished
                          is the failure the mailbox exists to prevent. */}
                      {queuedSteers > 0 && (
                        <span
                          className="mr-1 shrink-0 max-w-[24vw] truncate rounded bg-primary/10 px-2 py-0.5 text-[11px]
                                     font-medium tabular-nums text-primary"
                          title="Delivered at the agent's next tool boundary"
                        >
                          {queuedSteers} queued
                        </span>
                      )}
                      {droppedSteers > 0 && (
                        <span
                          className="mr-1 shrink-0 max-w-[24vw] truncate rounded bg-warning-subtle px-2 py-0.5 text-[11px]
                                     font-medium tabular-nums text-amber-600 dark:text-amber-400"
                          title="The mailbox was full; the oldest messages were dropped"
                        >
                          {droppedSteers} dropped
                        </span>
                      )}

                      {/* Voice input. Shown on every phone width now (the
                          tools that crowded it moved into the "+" sheet); hidden
                          for guests and in browsers that cannot record. */}
                      {showMic && (
                        <div className="flex">
                          <VoiceInputButton
                            state={voice.state}
                            startedAt={voice.startedAt}
                            onToggle={voice.toggle}
                            onCancel={voice.cancel}
                          />
                        </div>
                      )}

                      {/* While a turn runs the button means two different
                          things, decided by whether there is text to send:
                          with text it queues a steer, empty it stops the run.
                          Expressed here rather than as a new SendButton state
                          because four other call sites share that component
                          and none of them can steer. */}
                      {isLoading ? (
                        <>
                          {/* Who the message goes to. "Add" steers the running
                              turn: the lead reads it at its next step, and the
                              workers see it through the lead. */}
                          <span
                            className="hidden sm:inline-flex h-8 items-center rounded-md border border-border px-2 font-mono text-[11px] text-muted-foreground shrink-0"
                            title="What you add is used in this reply, while it is written"
                          >
                            Adds to this reply{workerCount > 0 ? ` · ${workerCount} ${workerCount === 1 ? 'helper' : 'helpers'} working` : ''}
                          </span>
                          <button
                            type="button"
                            onClick={() => void stopGeneration()}
                            aria-label="Stop generating"
                            title="Stop generating"
                            className="h-8 shrink-0 rounded-md border border-border px-3 text-[12px] font-medium text-foreground hover:bg-secondary transition-colors"
                          >
                            Stop
                          </button>
                          <button
                            type="button"
                            onClick={() => handleSend()}
                            disabled={!input.trim()}
                            aria-label="Add to this reply"
                            title="Add to this reply"
                            className="h-8 shrink-0 rounded-md bg-primary px-3 text-[12px] font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-40"
                          >
                            Add
                          </button>
                        </>
                      ) : (
                        <SendButton
                          onClick={() => handleSend()}
                          disabled={!input.trim()}
                        />
                      )}
                    </div>
                  </div>
                </div>
              </div>

            </div>
          </div>
        </footer>
      </div>
    </div>
    </FilePreviewProvider>
  );
}
