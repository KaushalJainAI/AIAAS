import apiClient from './client';
import { streamSse, type SseEvent } from './sse';
import { followTurn } from '../lib/followTurn';

import type { CostSource } from './logs';
import type { Payer } from '../lib/cost';
import type { BrowserView } from './browser';

export type { BrowserView } from './browser';

export interface ChatSession {
  id: string;
  title: string;
  llm_provider: string;
  llm_model: string;
  /**
   * How hard the model is asked to think: '' (the model's own default),
   * 'none', 'minimal', 'low', 'medium' or 'high'. Which of those a given model
   * actually offers comes from `AIModel.effort_levels` on `/llm/models/` — a
   * level the model has no rung for is snapped server-side rather than
   * refused, so sending a stale one is safe, just not what was asked.
   */
  llm_effort: string;
  intent: string;
  system_prompt: string;
  /**
   * Gates *recall*, not retention. With this off the assistant answers from the
   * current message alone and loses the history-search tool — but nothing is
   * deleted, so switching it back on restores the full conversation.
   */
  memory_enabled: boolean;
  /**
   * How much this conversation asks before acting: 'ask' (approve side
   * effects), 'auto' (the reviewer may allow clear matches) or 'plan'
   * (mutating tools withheld). Absent on payloads from before the mode
   * picker, which behave as 'ask'.
   */
  autonomy?: string;
  /**
   * The organisation this chat belongs to, fixed when it was created from the
   * user's active org (null = personal). Solutions saved from this chat land
   * in that org and no other.
   */
  org?: number | null;
  org_name?: string | null;
  /** Bumps on every path change (send, cut, branch, switch). */
  path_version?: number;
  /** Whether solutions from this chat are shared with `org`. The per-chat switch. */
  share_solutions?: boolean;
  /**
   * The conversation's notes file under /Chat/Conversations/ — summary, task
   * index, how to fetch more — which the assistant reads before every turn.
   * Null until the first reply has been filed.
   */
  notes_document?: number | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
  /** Every token this conversation has consumed, across all its turns. */
  total_tokens_used: number;
  /**
   * What the conversation has cost so far, in USD, as a decimal string.
   *
   * Summed from the assistant messages rather than derived from
   * `total_tokens_used`: the model can be changed mid-conversation, so there
   * is no single rate that could be applied to a running token total.
   */
  total_cost_usd: string;
  /**
   * `billed` | `estimated` | `unpriced` (or `''` on a conversation that has
   * not answered yet). One unpriced turn makes the whole total `unpriced` —
   * see `lib/cost.ts`, and never render that as a number.
   */
  cost_source: CostSource | '';
  /** Whose money the total is — see `lib/cost.ts::Payer`. Absent on an older payload. */
  paid_by?: Payer;
  /**
   * What the agents this chat delegated to spent (USD decimal string) and how
   * many runs that was. Apart from `total_cost_usd`, which is the chat's own
   * model calls. Absent on the list payload and on an older server.
   */
  agent_spend?: { cost_usd: string; runs: number };
  /**
   * What the conversation is doing right now, from the session list. `waiting`
   * means a run is paused on a person (an approval or a question). Absent on
   * an older server, where the sidebar falls back to its plain list.
   */
  run_state?: ChatRunState;
  /** The worker name that last did work in this conversation, or null. */
  last_agent?: string | null;
}

/** What a conversation is doing, as the session list reports it. */
export type ChatRunState = 'running' | 'waiting' | 'idle';

/**
 * The fields `chat/tools/describe.py` adds to an approval's description on top
 * of the sentence and fields. All optional: a server that predates them sends
 * none, and the card falls back to its plain wording.
 */
export interface ApprovalDetailFields {
  /** How reversible the call is: reads run, reversible writes are checked, irreversible ones always ask. */
  effect?: 'read' | 'reversible' | 'irreversible';
  /** The call sends something out of the user's workspace (mail, a post, a publish). */
  leaves_workspace?: boolean;
  /** The recipient or host has not been contacted before. */
  first_contact?: boolean;
  /** Button text for the approve action, e.g. "Send email". Defaults to "Approve". */
  action_label?: string;
}

/** A model-authored HTML snippet, already clamped server-side. */
export interface HtmlArtifact {
  title: string;
  html: string;
  /**
   * Optional: a frame may omit them, and `HtmlArtifact.tsx` already clamps
   * `Number(artifact.width)` to a default. Declaring them required meant the
   * reducer had to invent a number the renderer would then discard.
   */
  width?: number;
  height?: number;
}

/**
 * One step of the plan a run is working to. `blocked` is a real status so a run
 * can finish honestly — without it a model told not to stop with open work
 * marks things done to escape the loop.
 */
/** What the steer endpoint reports back about the run's mailbox. */
export interface SteerResult {
  steered: boolean;
  delivered: number;
  queued: number;
  dropped: number;
}

/** One task row of a conversation's notes (`chat/turn/session_notes.py`). */
export interface NotesTask {
  id: string;
  title: string;
  status: 'in_progress' | 'done' | 'blocked';
  outcome: string;
  facts: string[];
  files: string[];
  messages: number[];
}

/** Prompt-cache reuse over some turns. `hit_rate` is null with no usage. */
export interface CacheSummary {
  turns: number;
  prompt_tokens: number;
  uncached_tokens: number;
  cached_read_tokens: number;
  cached_write_tokens: number;
  output_tokens: number;
  hit_rate: number | null;
}

/**
 * What the assistant sees in a conversation — `GET sessions/<id>/context/`,
 * built from the same functions the turn uses (`chat/turn/context_view.py`).
 * Token counts are estimates from text length, like the server's own budget.
 */
export interface ChatContext {
  model: string;
  provider: string;
  memory_enabled: boolean;
  context_window: number;
  tokens: { system: number; notes: number; history: number; tools: number; total: number };
  system_prompt: { session_prompt: string; user_memory: string; full: string; tokens: number };
  notes: {
    text: string;
    document_id: number | null;
    tasks: NotesTask[];
    current: string | null;
    through: number;
    tokens: number;
  };
  history: {
    mode: 'task' | 'window' | 'off';
    messages: { id: number; role: 'user' | 'assistant'; preview: string; tokens: number; summarised: boolean }[];
    replayed: number;
    total_messages: number;
    not_shown: number;
    tokens: number;
  };
  plan: { todos: TodoItem[]; revisions: number; worker_plans: Record<string, unknown> } | null;
  tools: { count: number; tokens: number; estimate: boolean };
  cache: {
    last_turn: CacheSummary | null;
    conversation: CacheSummary;
    recent: { message_id: number; hit_rate: number | null }[];
  };
  not_included: string[];
}

export interface TodoItem {
  text: string;
  status: 'open' | 'doing' | 'done' | 'blocked';
  /** Which worker owns this step, and which plan task it mirrors (coding lead). */
  owner?: string;
  task_id?: string;
  /** Why a step is blocked (or what it waits on). Shown under the item. */
  note?: string;
}

/** One point on a chart. `y` is null where the value is unknown, which the
 *  renderer draws as a gap — a missing measurement and a measured zero are
 *  different facts. */
export interface ChartPoint {
  x: string;
  y: number | null;
}

export interface ChartSeries {
  name: string;
  points: ChartPoint[];
}

/**
 * A chart the model described as data. The backend validates the spec and the
 * frontend owns every visual decision, which is why nothing here is a colour,
 * a size or a piece of markup — see `components/chat/ChartArtifact.tsx`.
 */
export interface ChartSpec {
  kind: 'bar' | 'column' | 'line' | 'area' | 'scatter' | 'pie';
  title: string;
  series: ChartSeries[];
  x_label?: string;
  y_label?: string;
  stacked?: boolean;
  note?: string;
}

/**
 * What an assistant message carries besides its text.
 *
 * This was `Record<string, any>`, which meant every read in the transcript —
 * `metadata.tool_trace.length`, `metadata.images`, `metadata.thinking` — was
 * unchecked, and a backend rename would surface as a blank panel rather than a
 * build failure. The fields below are exactly the ones the UI reads; the index
 * signature keeps forward compatibility with anything the backend adds that
 * nothing renders yet.
 */
export interface ChatSource {
  url: string;
  title?: string;
  snippet?: string;
  thumbnail?: string;
  favicon?: string;
  /** Two spellings arrive from different search backends; the UI reads both. */
  publisher?: string;
  source?: string;
  /**
   * Character offsets into the answer for the cited sentence, when the provider
   * reported a span instead of writing a marker (`llm/citations.py`).
   */
  start?: number;
  end?: number;
}

export interface ToolTraceEntry {
  tool?: string;
  iteration?: number;
  summary?: string;
  thought?: string;
  args?: { query?: string; question?: string; [key: string]: unknown };
  /** The plan step in progress when this call was made. */
  step?: string;
  /** A send the send window is holding: it has not left yet (no tool output is kept). */
  queued?: boolean;
  /** The person edited this call before approving it; `args` is what ran (B3). */
  edited?: boolean;
  [key: string]: unknown;
}

/**
 * One part of a reply's cost (`metadata.cost_breakdown`, see
 * `chat/turn/pipeline.py::_CostBreakdown`). The parts add up to the message's
 * `cost_usd`; each keeps its own `cost_source`.
 */
export interface CostPart {
  kind: 'answer' | 'follow_ups' | 'tools' | 'side_calls' | string;
  cost_usd: string;
  cost_source: CostSource;
  tokens: number;
  models: string[];
}

export interface CodeExecutionEntry {
  iteration?: number;
  code?: string;
  output?: string;
  /** Older runs stored stdout under `result`; both spellings are rendered. */
  result?: string;
  error?: string;
  [key: string]: unknown;
}

export interface ChatMediaItem {
  url?: string;
  /** Image results name the file under `image`, page results under `url`. */
  image?: string;
  thumbnail?: string;
  title?: string;
  /** Where it came from; two spellings, as with `ChatSource`. */
  publisher?: string;
  source?: string;
  [key: string]: unknown;
}

/**
 * A file the turn wrote or edited — one entry per document, built by
 * `chat/turn/agent.py::_on_file`. `document_id` is what the card links by;
 * `path` is for display, and is what the model called it.
 */
export interface FileCardData {
  document_id: number;
  path: string;
  name: string;
  action: 'created' | 'updated' | 'appended' | 'edited';
  chars?: number | null;
  /** Before/after text of each edit, capped server-side. */
  edits?: { old: string; new: string; replacements?: number }[];
  /** Edits past the kept number, counted rather than stored. */
  edits_omitted?: number;
  /** Set for a rendered binary (`render_deck` & co.): its file type and size. */
  type?: 'pptx' | 'xlsx' | 'docx' | 'pdf' | 'image';
  bytes?: number | null;
}

export interface ChatMessageMetadata {
  /**
   * A session record: a failed or stopped reply, or an agent's result that
   * arrived after its turn. Never deleted — a rewind keeps it (H-187).
   */
  record?: boolean;
  /** The reply failed; `error` says why in words the person can act on. */
  failed?: boolean;
  error?: string;
  /** An agent's result posted into the chat after the turn that started it. */
  delegated_run?: { execution_id: string; agent_name?: string; status?: string; title?: string };
  sources?: ChatSource[];
  images?: ChatMediaItem[];
  videos?: ChatMediaItem[];
  thinking?: string;
  summary?: string;
  model?: string;
  tool_trace?: ToolTraceEntry[];
  code_executions?: CodeExecutionEntry[];
  has_code_execution?: boolean;
  has_extracted_text?: boolean;
  file_type?: string;
  html_artifacts?: HtmlArtifact[];
  charts?: ChartSpec[];
  todos?: TodoItem[];
  /** Every revision of the plan, oldest first (`todos.record_revision`). */
  todo_history?: { n?: number; todos?: TodoItem[] }[];
  /** Plans of the agents this turn handed work to, keyed by execution id. */
  worker_plans?: Record<string, { agent_name?: string; todos?: TodoItem[] }>;
  files?: FileCardData[];
  /** The agent's browser calls this turn, newest last (`browser_update`). Absent when it did not browse. */
  browser?: BrowserView[];
  follow_ups?: string[];
  /** Wall-clock time the turn took, in milliseconds. Absent on older messages. */
  elapsed_ms?: number;
  /** Number of tool calls the turn made. Absent on older messages. */
  steps?: number;
  /** What `cost_usd` is made of, part by part. Absent on older messages. */
  cost_breakdown?: CostPart[];
  /**
   * What this turn changed, counted over its change set and the workers it
   * started, at the moment the turn closed (`logs/changes.py::summary`). Absent
   * when nothing changed. The live tree is fetched when the chip is opened.
   */
  changes?: {
    set_id: number;
    total: number;
    revertible: number;
    not_revertible: number;
    incomplete: boolean;
  };
  [key: string]: unknown;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  metadata: ChatMessageMetadata;
  created_at: string;
  /**
   * What this one answer cost. Optional because they are absent in two honest
   * cases: an optimistic message this client just built and has not yet sent,
   * and a message stored before cost was recorded. From the server an
   * assistant row always carries them, and a user row carries zeroes with an
   * empty `cost_source` — which renders as nothing at all either way.
   */
  model_id?: string;
  input_tokens?: number;
  output_tokens?: number;
  cached_read_tokens?: number;
  cached_write_tokens?: number;
  cost_usd?: string;
  cost_source?: CostSource | '';
  paid_by?: Payer;
  /** Sibling version message ids (oldest first) when this prompt has >1 version. */
  versions?: number[] | null;
}

/** What `POST /chat/sessions/{id}/upload/` answers. */
export interface UploadResult {
  status?: string;
  document_id?: number | null;
  attachment_id?: string;
  vfs_path?: string;
  filename?: string;
  file_type?: string;
  message_id?: number;
  attachment?: unknown;
  [key: string]: unknown;
}

/**
 * A session as the history list returns it: no transcript. The list used to
 * nest every message of every conversation to render a sidebar of titles; the
 * transcript now comes only from `getSession`, which is what opening a
 * conversation already calls.
 */
export type ChatSessionSummary = Omit<ChatSession, 'messages'>;

/**
 * The list is paginated at 20 and this used to read page one only, so a
 * user's 21st-oldest conversation could not be reached. Pages are small now
 * (no transcripts), but still bounded: this is a sidebar, not an export.
 */
const SESSION_LIST_MAX_PAGES = 10;

/** One attach request: replays from `fromIndex`, then follows until it closes. */
function attachOnce(
  sessionId: string,
  onEvent: (event: SseEvent) => void,
  signal: AbortSignal | undefined,
  fromIndex: number,
): Promise<void> {
  return streamSse({
    path: `/chat/sessions/${sessionId}/message/attach/`,
    body: { from: fromIndex },
    onEvent,
    signal,
  });
}

/** Whether the server still has a turn running for this session. */
async function isTurnRunning(sessionId: string): Promise<boolean> {
  const response = await apiClient.get<{ active: string[] }>('/chat/runs/');
  return (response.data.active ?? []).includes(sessionId);
}

/** One model a guest may pick: a free OpenRouter row from the registry. */
export interface GuestFreeModel {
  name: string;
  value: string;
  description: string;
  is_free: boolean;
  context_window: number;
  supports_image_input: boolean;
}

/** `GET /chat/guest/models/`: provider, the pre-selected pick, and the list. */
export interface GuestModelsResponse {
  provider: string;
  /** Generally-available free router; listed first and pre-selected. */
  preferred: string;
  models: GuestFreeModel[];
}

export const chatService = {
  async getSessions(): Promise<ChatSessionSummary[]> {
    const sessions: ChatSessionSummary[] = [];
    for (let page = 1; page <= SESSION_LIST_MAX_PAGES; page++) {
      // Paginated or bare, depending on the view: hence the two shapes rather
      // than `any`.
      const response = await apiClient.get<
        ChatSessionSummary[] | { results: ChatSessionSummary[]; next: string | null }
      >('/chat/sessions/', { params: { page } });
      const data = response.data;
      if (Array.isArray(data)) return data;
      sessions.push(...data.results);
      if (!data.next) break;
    }
    return sessions;
  },

  async getSession(id: string): Promise<ChatSession> {
    const response = await apiClient.get<ChatSession>(`/chat/sessions/${id}/`);
    return response.data;
  },

  /**
   * `org` on `data` picks where the chat starts: an org id the caller is in,
   * `null` for a personal chat, or left out for the active org. The server
   * refuses an org the caller is not in with a 400.
   */
  async createSession(data: Partial<ChatSession>): Promise<ChatSession> {
    const response = await apiClient.post<ChatSession>('/chat/sessions/', data);
    return response.data;
  },

  async updateSession(id: string, data: Partial<ChatSession>): Promise<ChatSession> {
    const response = await apiClient.patch<ChatSession>(`/chat/sessions/${id}/`, data);
    return response.data;
  },

  async deleteSession(id: string): Promise<void> {
    await apiClient.delete(`/chat/sessions/${id}/`);
  },

  /**
   * How many things are running in a chat (the live turn and the runs it
   * started). Deleting the chat stops them, so the delete confirm reads this
   * first and warns about it.
   */
  async liveRuns(id: string): Promise<number> {
    const response = await apiClient.get<{ live_runs: number }>(`/chat/sessions/${id}/live/`);
    return response.data.live_runs;
  },

  /** Tick a saved reply's plan step done, or open it again (`set_plan_step`). */
  async setPlanStep(sessionId: string, messageId: number, text: string, done: boolean):
    Promise<{ todos: TodoItem[]; todo_history: { n?: number; todos?: TodoItem[]; by?: string }[] }> {
    const { data } = await apiClient.post(
      `/chat/sessions/${sessionId}/messages/${messageId}/plan/`, { text, done });
    return data;
  },

  async deleteMessage(sessionId: string, messageId: number, rewind: boolean = false, rewindAfter: boolean = false): Promise<void> {
    const url = rewindAfter
      ? `/chat/sessions/${sessionId}/messages/${messageId}/?rewind_after=true`
      : rewind 
      ? `/chat/sessions/${sessionId}/messages/${messageId}/?rewind=true` 
      : `/chat/sessions/${sessionId}/messages/${messageId}/`;
    await apiClient.delete(url);
  },

  async switchPath(
    sessionId: string,
    toMessageId: number,
    pathVersion?: number,
  ): Promise<{ path_version: number; messages: ChatMessage[] }> {
    const body: Record<string, unknown> = { to: toMessageId };
    if (pathVersion !== undefined) body.path_version = pathVersion;
    const { data } = await apiClient.post<{ path_version: number; messages: ChatMessage[] }>(
      `/chat/sessions/${sessionId}/path/`, body);
    return data;
  },

  async deleteVersion(sessionId: string, messageId: number): Promise<void> {
    await apiClient.delete(`/chat/sessions/${sessionId}/path/?message_id=${messageId}`);
  },

  /**
   * Stream a message via SSE. Calls onEvent for each parsed event.
   * Event types: the `Event` enum in `Backend/chat/events.py` — status,
   * thinking_chunk, content_chunk, content_reset, agent_trace, sources_update,
   * images_update, videos_update, html_artifact, chart, todos_update, files_update,
   * browser_update (`{browser: BrowserView[]}`, the whole list every time),
   * attachments_blocked,
   * ask_permission, done, error.
   */
  async sendMessageStream(
    sessionId: string,
    content: string,
    intent: string | undefined,
    onEvent: (event: SseEvent) => void,
    reference?: { message_id: number; snippet: string },
    signal?: AbortSignal,
    llmProvider?: string,
    llmModel?: string,
    approveToolCall?: string,
    /** Approve *and* stop asking about this tool. Only read alongside an approval. */
    rememberApproval?: boolean,
    /**
     * Reasoning effort. Appended last rather than placed beside `llmModel`
     * because this list is positional and moving anything would silently
     * reassign every existing call's arguments.
     *
     * `undefined` means "say nothing", so the session's stored level stands.
     * `''` is an explicit request for the model's default and is what clears a
     * stored level — which is why the check below is on `!== undefined` and
     * not on truthiness.
     */
    llmEffort?: string,
    /**
     * Everything added after the positional list stopped being readable.
     * One object rather than three more slots, because the note above is
     * right — appending to a positional list is how a later edit silently
     * reassigns every existing call's arguments.
     */
    extras?: {
      /** 'once' | 'session' | 'always'. Supersedes `rememberApproval`. */
      approvalScope?: string;
      /**
       * Narrows a `session` approval to calls whose arguments carry these
       * values, e.g. `{ to: 'a@b.c' }`. Sent as the body's `match`, and only
       * with `approvalScope: 'session'`: the server checks it is a subset of
       * the paused call's arguments and refuses anything else.
       */
      approvalMatch?: Record<string, unknown>;
      /**
       * The person's edit of the paused call (B3): the call runs with these
       * arguments instead. Sent as `edited_arguments`, only with an approval;
       * the server approves it once and refuses an edit that adds arguments
       * the tool does not take or changes a value's kind.
       */
      editedArguments?: Record<string, unknown>;
      /** Decline a paused call and let the turn carry on without it. */
      rejectToolCall?: string;
      rejectReason?: string;
      /** A slash command: `{ name, args, text }`. Chips carry ids. */
      command?: { name: string; args?: Record<string, unknown>; text?: string };
      /** Regenerate this answer with the same command attached. */
      regenerateOf?: number;
      /** Answer an `ask_user` question card: its call id and the value. */
      answerToolCall?: string;
      answer?: string | number | string[];
      /** Fork from an existing user message instead of deleting it (Phase 3). */
      branch?: { message_id: number; kind: 'edit' | 'retry'; path_version: number };
    },
  ): Promise<void> {
    const body: Record<string, unknown> = { content };
    if (extras?.branch) body.branch = extras.branch;
    if (intent && intent !== 'normal') body.intent = intent;
    if (reference) body.reference = reference;
    if (llmProvider) body.llm_provider = llmProvider;
    if (llmModel) body.llm_model = llmModel;
    if (llmEffort !== undefined) body.llm_effort = llmEffort;
    if (approveToolCall) body.approve_tool_call = approveToolCall;
    if (approveToolCall && rememberApproval) body.remember_approval = true;
    if (approveToolCall && extras?.approvalScope) {
      body.approval_scope = extras.approvalScope;
      if (extras.approvalScope === 'session' && extras.approvalMatch) {
        body.match = extras.approvalMatch;
      }
    }
    if (approveToolCall && extras?.editedArguments) {
      body.edited_arguments = extras.editedArguments;
    }
    if (extras?.rejectToolCall) {
      body.reject_tool_call = extras.rejectToolCall;
      if (extras.rejectReason) body.reject_reason = extras.rejectReason;
    }
    // A slash command the palette resolved. The backend re-resolves it —
    // chips carry ids so a chosen name is never re-parsed — and a failure
    // is a 400 under the input, never a model turn.
    if (extras?.command) body.command = extras.command;
    if (extras?.regenerateOf != null) body.regenerate_of = extras.regenerateOf;
    if (extras?.answerToolCall) {
      body.answer_tool_call = extras.answerToolCall;
      body.answer = extras.answer;
    }

    // Followed to its real end: a stream that closes with the turn still
    // running on the server is re-attached, never read as "finished".
    return followTurn({
      open: (forward) => streamSse({
        path: `/chat/sessions/${sessionId}/message/stream/`,
        body,
        onEvent: forward,
        signal,
      }),
      attach: (forward, from) => attachOnce(sessionId, forward, signal, from),
      isRunning: () => isTurnRunning(sessionId),
      onEvent,
      signal,
    });
  },

  /**
   * Re-attach to a turn that is still running on the server.
   *
   * The turn outlives the request that started it, so after a reload (or any
   * navigation that killed the original `fetch`) this replays every frame it
   * has emitted and then follows it live. A stream that closes without frames
   * means the turn already finished and the transcript has the answer.
   */
  async attachStream(
    sessionId: string,
    onEvent: (event: SseEvent) => void,
    signal?: AbortSignal,
    fromIndex = 0,
  ): Promise<void> {
    return followTurn({
      open: (forward) => attachOnce(sessionId, forward, signal, fromIndex),
      attach: (forward, from) => attachOnce(sessionId, forward, signal, from),
      isRunning: () => isTurnRunning(sessionId),
      onEvent,
      signal,
      fromIndex,
    });
  },

  /**
   * Stop the running turn. The only thing that cancels server-side work —
   * dropping the connection no longer does. Whatever streamed so far is saved
   * as an `interrupted` answer.
   */
  async stopStream(sessionId: string): Promise<{ stopped: boolean; ai_response: ChatMessage | null }> {
    const response = await apiClient.post(`/chat/sessions/${sessionId}/message/stop/`);
    return response.data;
  },

  /**
   * Say something to a turn that is already running.
   *
   * Not a second message: two turns on one session would interleave into one
   * transcript. This lands in the run's mailbox and the graph picks it up at
   * its next tool boundary — same turn, same answer, no restart.
   *
   * Queued rather than last-write-wins, so sending three follow-ups while the
   * agent works delivers all three in order. `dropped` is non-zero only when
   * the mailbox overflowed, which is worth surfacing: an instruction the user
   * believes was accepted and that vanished is the failure the mailbox exists
   * to prevent.
   */
  async steer(sessionId: string, message: string): Promise<SteerResult> {
    const response = await apiClient.post<SteerResult>(
      `/chat/sessions/${sessionId}/message/steer/`, { message },
    );
    return response.data;
  },

  /**
   * Switch how much the running turn asks, mid-run. Rides the same mailbox
   * as a steer and stands for the rest of the run: 'ask' | 'auto' | 'review'.
   * 'plan' is refused (the toolbox is already built) — pick it before sending.
   */
  async setAutonomy(sessionId: string, level: string): Promise<{ autonomy: string }> {
    const response = await apiClient.post<{ autonomy: string }>(
      `/chat/sessions/${sessionId}/message/steer/`, { autonomy: level },
    );
    return response.data;
  },

  /** What the assistant sees in this conversation: prompt, notes, replayed
   *  messages, plan, token counts per part and the prompt-cache hit rate. */
  async getContext(sessionId: string): Promise<ChatContext> {
    const response = await apiClient.get<ChatContext>(`/chat/sessions/${sessionId}/context/`);
    return response.data;
  },

  /** Session ids whose turn is still running server-side, for re-attaching. */
  async getActiveRuns(): Promise<string[]> {
    const response = await apiClient.get<{ active: string[] }>('/chat/runs/');
    return response.data.active ?? [];
  },

  async uploadFile(sessionId: string, file: File): Promise<UploadResult> {
    const formData = new FormData();
    formData.append('file', file);
    const response = await apiClient.post(`/chat/sessions/${sessionId}/upload/`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  /** One recorded clip from the mic, as text for the composer. Starts no turn. */
  async transcribe(clip: Blob, filename: string): Promise<{ text: string; language: string }> {
    const formData = new FormData();
    formData.append('audio', clip, filename);
    const response = await apiClient.post<{ text: string; language: string }>(
      '/chat/transcribe/', formData, { headers: { 'Content-Type': 'multipart/form-data' } },
    );
    return response.data;
  },

  /**
   * `transcribe`'s mirror image: one reply's text, spoken. Starts no turn and
   * saves nothing — 503 when no engine is configured, which the caller reads
   * as "fall back to the browser's own voice."
   */
  async speak(text: string, voice?: string): Promise<{ audioBase64: string; format: string }> {
    const response = await apiClient.post<{ audio_base64: string; format: string }>(
      '/chat/speak/', { text, voice },
    );
    return { audioBase64: response.data.audio_base64, format: response.data.format };
  },

  // --- Guest (unauthenticated) chat ---
  //
  // Guests pick among OpenRouter's free models (the backend's `is_free`
  // registry rows, `chat/guest/runtime.py`). The chosen model is sent on
  // create and on every turn; the backend re-validates it against the same
  // free list and refuses a paid one, so the pick here is a preference, not
  // an entitlement. Omitting the model keeps working: the backend falls
  // back to the session's model, then to the generally-available free router.
  guest: {
    async listModels(): Promise<GuestModelsResponse> {
      const response = await apiClient.get<GuestModelsResponse>('/chat/guest/models/');
      return response.data;
    },

    async createSession(title: string = 'New Chat', model?: string): Promise<ChatSession> {
      const response = await apiClient.post<ChatSession>('/chat/guest/sessions/', {
        title,
        ...(model ? { llm_model: model } : {}),
      });
      return response.data;
    },

    async getSession(id: string): Promise<ChatSession> {
      const response = await apiClient.get<ChatSession>(`/chat/guest/sessions/${id}/`);
      return response.data;
    },

    async sendMessageStream(
      sessionId: string,
      content: string,
      model: string | undefined,
      onEvent: (event: SseEvent) => void,
      signal?: AbortSignal,
    ): Promise<void> {
      return streamSse({
        path: `/chat/guest/sessions/${sessionId}/message/stream/`,
        body: { content, ...(model ? { llm_model: model } : {}) },
        onEvent,
        signal,
        authenticated: false,
      });
    },
  },
};
