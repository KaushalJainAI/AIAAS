# Graph Report - better-n8n-frontend  (2026-12-13)

## Corpus Check
- 614 files · ~484,997 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: .css 4, (none) 3, .conf 1)

## Summary
- 3668 nodes · 10948 edges · 160 communities (154 shown, 6 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 52 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `54e5fcc0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- commandMenu.ts
- Chat Page Core
- File Editor App Shell
- Editor Chrome Components
- LaTeX Preview Rendering
- Layout and Spend Navigation
- Runtime Dependencies
- Documents and Folders API
- App Routing
- Change Sets and Undo
- LiveList.tsx
- Office File Previews
- Chat Message Rendering
- Schedule Editor
- Recent Files and App Tabs
- ESLint and Dev Tooling
- NotificationsTab.tsx
- client.ts
- Messaging and Held Sends
- Keyboard Shortcuts
- Side Pane Tabs
- Plan View Dock
- File Preview Viewers
- Solutions API
- Playwright Flow Tests
- Connector Catalogue UI
- Shared UI Controls
- Pane State and Link Preview
- CodeMirror Language Packages
- Chat Stream Reducer
- Turn Cost and Spend
- Chat Header and Settings
- PDF.js Viewer
- Dialogs and Import
- Imagine.tsx
- Remote Browser Preview
- Agent Tool Permissions
- Solution Insights Library
- Browser Tab and Chips
- Landing Page Content
- Live Model E2E Tests
- Frontend Beginner's Guide
- Run History and Controls
- Insights Dashboard Charts
- File Properties and Storage
- OAuth Flow and Handoff
- SEO Document Head
- chatRuns.ts
- Hub Headers and Navigation
- Credentials API and Balance
- Evals.tsx
- ScheduledSection.tsx
- Chat Welcome and Setup
- Turn Receipt Summary
- App Frame and Error Boundary
- HITL Reminders and Events
- MCP Service API
- recentPages.ts
- Chat History Sidebar
- App TypeScript Config
- Vitest Unit Tests
- Auth State and Google Sign-in
- documents.ts
- Imagine API and Styles
- Markdown Message Rendering
- FileCards.tsx
- File Explorer Items View
- Explorer Navigation Tree
- Data Extraction Panel
- Spreadsheet Editor
- Theme and Accent Sync
- E2E Session Helpers
- Vite and Vitest Config
- CredentialModal.tsx
- Connection Status and Setup
- Organizations and Invites
- AuthContext.tsx
- Slide Deck Editor
- Media Preview and Get Started
- RecentList.tsx
- filePreview.ts
- chat.ts
- PaneTabStrip.tsx
- NeedsYou.tsx
- Settings.tsx
- Node TypeScript Config
- Agents.tsx
- TipTapEditor.tsx
- Command Result Cards
- Template Packs
- oauthFlow.ts
- Markdown Math and Citations
- websocket.ts
- usePersistedState
- Button
- Live Test Budget
- Orchestrator Limits
- Voice Input
- Agent Templates API
- Imagine Agent API
- CodeView.tsx
- RecentlyDone.tsx
- Plan Stream Reducer
- Agent Builder Advanced Fields
- Published Page Rendering
- Document Search
- Eval Case Editor
- NPM Scripts
- ChatGPT Plan Sign-In
- Media Generation Controls
- User Memory Tab
- Effort Level Picker
- File Preview Auto-Open
- Runs.tsx
- Chat Draft Persistence
- Frontend Structure Guide
- Agent Revision History
- lucide-react
- Turn Stream Reconnect
- VFS Path Resolution
- Univer Spreadsheet Editor
- notifications.ts
- Decision Model Picker
- Skills Page
- Solution Draft Presence
- Tools Catalogue API
- E2E Bug Reporter
- Media Model Picker
- Connector Card Fields Form
- explainRunError.ts
- Streaming Markdown Healing
- Frontend Test Docs
- TriggerModal.tsx
- LatexPreview.tsx
- Vite Build Config
- useMarkdownMath.ts
- PaneBody.tsx
- HITL Orchestrator API
- Tab Title Progress
- Unique Heading IDs
- Tailwind Theme Config
- ReminderPreferences.tsx
- markdownMath.ts
- Context Menu
- Dashboards.tsx
- ResultCard.tsx
- Generated API Types
- vitest
- AIAAS Web App
- Code Fence Plugin
- Legal Pages
- knowledgeBases.ts
- Agents Walkthrough Spec
- NavPane.tsx
- Landing Page Spec
- TypeScript Project Config
- toolShare.test.ts

## God Nodes (most connected - your core abstractions)
1. `cn()` - 320 edges
2. `react` - 224 edges
3. `lucide-react` - 173 edges
4. `vitest` - 140 edges
5. `@tanstack/react-query` - 96 edges
6. `StandaloneChat()` - 89 edges
7. `react-router-dom` - 74 edges
8. `Button` - 71 edges
9. `apiErrorMessage()` - 61 edges
10. `sonner` - 54 edges

## Surprising Connections (you probably didn't know these)
- `The side pane (`components/pane/`)` --references--> `useFilePreview()`  [INFERRED]
  BEGINNER_GUIDE.md → src/components/files/filePreviewState.ts
- `The side pane (`components/pane/`)` --references--> `SidePane()`  [INFERRED]
  BEGINNER_GUIDE.md → src/components/pane/SidePane.tsx
- `Live updates` --references--> `useSocket()`  [INFERRED]
  BEGINNER_GUIDE.md → src/lib/websocket.ts
- `Search engines and link previews` --references--> `setDocumentHead()`  [INFERRED]
  BEGINNER_GUIDE.md → src/hooks/useDocumentHead.ts
- `Gotchas` --references--> `safeNext()`  [EXTRACTED]
  BEGINNER_GUIDE.md → src/lib/nextPath.ts

## Import Cycles
- None detected.

## Communities (160 total, 6 thin omitted)

### Community 0 - "commandMenu.ts"
Cohesion: 0.12
Nodes (31): Agent, ChatSessionSummary, CommandMenu(), optionId(), useRecentPages(), AGENT_SEARCH_LIMIT, AGENTS_KEY, buildCommands() (+23 more)

### Community 1 - "Chat Page Core"
Cohesion: 0.06
Nodes (46): 1. Chat is now a feature folder, commandsService, AIChat(), CommandPalette(), CommandPaletteProps, GROUP_LABELS, GuestBanner(), UNLOCKS (+38 more)

### Community 2 - "File Editor App Shell"
Cohesion: 0.09
Nodes (47): Document, documentsService, PageKind, pagesService, PageVisibility, PublishedPage, AppBar(), Props (+39 more)

### Community 3 - "Editor Chrome Components"
Cohesion: 0.14
Nodes (44): CodeMirrorApi, SplitView, ToolButton(), ToolMenu(), ViewSwitch(), copyText(), useFontSize(), BIBLIOGRAPHY (+36 more)

### Community 4 - "LaTeX Preview Rendering"
Cohesion: 0.09
Nodes (41): accent(), ACCENTS, CITES, command(), Ctx, DROP, DROP_ARGS, escapeRe() (+33 more)

### Community 5 - "Layout and Spend Navigation"
Cohesion: 0.09
Nodes (32): react-dom@~19.2.8, react-dom, @tanstack/react-query, notificationsService, Layout(), MobileBottomNav(), MobileTopBar(), MOBILE_QUERY (+24 more)

### Community 6 - "Runtime Dependencies"
Cohesion: 0.05
Nodes (52): dependencies, autoprefixer@^10.4.23, clsx@^2.1.1, lucide-react@^0.562.0, postcss@^8.5.6, react@~19.2.8, react-router-dom@^7.18.4, rehype-katex@^7.0.1 (+44 more)

### Community 7 - "Documents and Folders API"
Cohesion: 0.13
Nodes (27): ChangeSetSummary, AgentStep, AgentTurn, CostBreakdown, CostFields, CursorPage, DailyTrendPoint, DelegatedBy (+19 more)

### Community 8 - "App Routing"
Cohesion: 0.09
Nodes (45): AgentBuilder, AgentCreateWizard, AgentHistory, Agents, AIChat, App(), AppContent(), AppFrame (+37 more)

### Community 9 - "Change Sets and Undo"
Cohesion: 0.09
Nodes (36): axios@^1.20.0, axios, ChangeOutcome, ChangeRow, ChangeSetDetail, ChangeSetNode, ChangeTargetType, getChangeSet() (+28 more)

### Community 10 - "LiveList.tsx"
Cohesion: 0.23
Nodes (12): LiveItem, elapsed(), errorText(), LiveList(), LiveRow(), hasLiveItems(), KIND_LABELS, kindLabel() (+4 more)

### Community 11 - "Office File Previews"
Cohesion: 0.05
Nodes (68): ChartSpec, WorkbookGrid, bandCentre(), bandStart(), BarMarks(), ChartArtifact(), LineMarks(), PAD (+60 more)

### Community 12 - "Chat Message Rendering"
Cohesion: 0.08
Nodes (37): SolutionUsed, MediaPreview(), NeedsUserCard(), Props, DRAFT_OUTCOME_TEXT, DraftAction, DraftResolved, SolutionDraftCard() (+29 more)

### Community 13 - "Schedule Editor"
Cohesion: 0.13
Nodes (29): OverlapPolicy, emptyDraft(), ScheduleDraft, Field(), fromLocalInput(), OVERLAP_COPY, REPEAT_ORDER, ScheduleEditor() (+21 more)

### Community 14 - "Recent Files and App Tabs"
Cohesion: 0.08
Nodes (39): AppSession, AppSessionTab, RecentFile, recentsService, ViewState, UnsavedDialog(), useSave(), FileIcon() (+31 more)

### Community 15 - "ESLint and Dev Tooling"
Cohesion: 0.05
Nodes (40): FEATURE_BOUNDARY, devDependencies, @babel/core@^8.0.5, babel-plugin-react-compiler@^1.0.0, eslint@^10.10.0, @eslint/js@^10.0.1, eslint-plugin-react-hooks@^7.1.1, eslint-plugin-react-refresh@^0.5.7 (+32 more)

### Community 16 - "NotificationsTab.tsx"
Cohesion: 0.23
Nodes (9): date-fns@^4.1.0, date-fns, Notification, ACTION_PATHS, actionLink(), NotificationsTab(), ScheduledReminders(), IN_APP_ROUTES (+1 more)

### Community 17 - "client.ts"
Cohesion: 0.11
Nodes (18): GuestFreeModel, apiClient, ApiError, failedQueue, tokenManager, AIModel, CatalogueMeta, FallbackModel (+10 more)

### Community 18 - "Messaging and Held Sends"
Cohesion: 0.07
Nodes (31): ChannelAccount, ChannelCredential, ChannelCredentialField, ChannelStatus, CreatedAccount, HoldActionResult, HoldList, HoldRow (+23 more)

### Community 19 - "Keyboard Shortcuts"
Cohesion: 0.12
Nodes (29): GROUPS, ShortcutsHelpHost(), useShortcuts(), formatKeys(), formatSpec(), isInEditorSurface(), isMac(), isSingleKeySpec() (+21 more)

### Community 20 - "Side Pane Tabs"
Cohesion: 0.15
Nodes (21): addClosed(), bump(), close(), closeMany(), EMPTY_PANE, materialise(), MAX_CLOSED, MAX_TABS (+13 more)

### Community 21 - "Plan View Dock"
Cohesion: 0.12
Nodes (33): TodoItem, PlanDock(), Props, segmentClass(), PlanSummary(), Props, numberClass(), PlanRow() (+25 more)

### Community 22 - "File Preview Viewers"
Cohesion: 0.11
Nodes (27): RFC-4180, ArchiveListing, AuthenticatedMediaPreview(), Props, ArchiveList(), ConvertedImage(), CsvTableView(), FilePreview() (+19 more)

### Community 23 - "Solutions API"
Cohesion: 0.10
Nodes (46): CapturedBy, ClaimKind, DraftFields, DraftOutcome, ReviewKind, Solution, SolutionClaim, SolutionInsights (+38 more)

### Community 24 - "Playwright Flow Tests"
Cohesion: 0.14
Nodes (20): @playwright/test, HoldRow, here, openRowPreview(), visibleText(), agentIdByName(), API, arrangePausedWeeklyRun() (+12 more)

### Community 25 - "Connector Catalogue UI"
Cohesion: 0.09
Nodes (30): MCPServerCategory, mcpService, SetupGuide, GetStartedPanel(), GetStartedPanelProps, HeldToolsPanel(), CATEGORY_BLURBS, CATEGORY_LABELS (+22 more)

### Community 26 - "Shared UI Controls"
Cohesion: 0.15
Nodes (20): TriggerStatus, Switch(), lastRunCopy(), RUN_STATUS_COPY, StatusTone, statusTone(), absoluteHookUrl(), curlFor() (+12 more)

### Community 27 - "Pane State and Link Preview"
Cohesion: 0.14
Nodes (24): FilePreviewContext, FileTarget, isFileTab(), PaneContext, PaneContextValue, parse(), readPersisted(), writePersisted() (+16 more)

### Community 28 - "CodeMirror Language Packages"
Cohesion: 0.06
Nodes (28): codemirror@^6.0.2, @codemirror/lang-css@^6.3.1, @codemirror/lang-html@^6.4.12, @codemirror/lang-javascript@^6.2.5, @codemirror/lang-json@^6.0.2, @codemirror/lang-markdown@^6.5.2, @codemirror/lang-python@^6.2.1, @codemirror/lang-sql@^6.10.0 (+20 more)

### Community 29 - "Chat Stream Reducer"
Cohesion: 0.09
Nodes (30): ChatMediaItem, CodeExecutionEntry, HtmlArtifact, clamp(), HtmlArtifact(), Props, Action, appendActivity() (+22 more)

### Community 30 - "Turn Cost and Spend"
Cohesion: 0.10
Nodes (37): ms(), StatusIcon(), OrchestratorBanner(), RunActions(), RunChanges(), RunCostSummary(), RunDetail(), Step() (+29 more)

### Community 31 - "Chat Header and Settings"
Cohesion: 0.13
Nodes (21): Org, ChatHeader(), ChatHeaderProps, ComposerMoreSheet(), ComposerMoreSheetProps, PopMenuItem(), PopMenuProps, approvalBorderClass() (+13 more)

### Community 32 - "PDF.js Viewer"
Cohesion: 0.13
Nodes (28): pdfjs-dist@^6.3.289, pdfjs-dist, ASSETS, describeError(), markHits(), PageSlot(), PasswordPrompt(), PasswordRequest (+20 more)

### Community 33 - "Dialogs and Import"
Cohesion: 0.12
Nodes (25): solutionsService, RunAgentDialog(), RunAgentDialogProps, NameDialog(), Props, DocumentImportDialog(), IMPORT_FILE_TYPES, importable() (+17 more)

### Community 34 - "Imagine.tsx"
Cohesion: 0.15
Nodes (23): GenerationBubble(), ImagineChat(), KIND_OPTIONS, KindChoice, Props, STARTER_ICON, STARTERS, IntentPreviewCard() (+15 more)

### Community 35 - "Remote Browser Preview"
Cohesion: 0.11
Nodes (18): BrowserPreview, browserService, status, BrowserPicture(), Props, kept, LinkTabBody(), previewOnce() (+10 more)

### Community 36 - "Agent Tool Permissions"
Cohesion: 0.08
Nodes (40): ConnectorToolPicker(), MultiSelect(), Option, countToolPermissions(), pruneToolPermissions(), toggleToolPermission(), TOOL_PERMISSION_COPY, AgentBuilder() (+32 more)

### Community 37 - "Solution Insights Library"
Cohesion: 0.12
Nodes (29): CutNotice(), KEY, KnowledgeBaseSharing(), OwnRow(), Card(), CardProps, LibraryEmptyState(), ListRow (+21 more)

### Community 38 - "Browser Tab and Chips"
Cohesion: 0.16
Nodes (20): BrowserStep, BrowserView, ChatMessageMetadata, BrowserChip(), BrowserTabBody(), Picked, Props, shownIndex() (+12 more)

### Community 39 - "Landing Page Content"
Cohesion: 0.11
Nodes (24): FeatureId, LANDING_FAQ, LANDING_FEATURES, LANDING_HERO, LANDING_STEPS, LANDING_TEMPLATES, LandingFaq, LandingFeature (+16 more)

### Community 40 - "Live Model E2E Tests"
Cohesion: 0.16
Nodes (23): API, appendLiveResult(), budgetBlock(), LIVE_ENABLED, LIVE_MODEL, addOpenRouterKey(), ChatReply, createAgent() (+15 more)

### Community 41 - "Frontend Beginner's Guide"
Cohesion: 0.17
Nodes (12): Checks before you push, Common jobs, Folders in `src/`, Frontend Beginner's Guide, Gotchas, How a page gets data (the pattern to copy), Libraries, Team knowledge (`/team`) (+4 more)

### Community 42 - "Run History and Controls"
Cohesion: 0.13
Nodes (21): dotColour, runStatus(), statusConfig, StatusDot(), StatusPill(), statusTitle(), CALLER_LABELS, errorText() (+13 more)

### Community 43 - "Insights Dashboard Charts"
Cohesion: 0.17
Nodes (25): ChartLegend(), RateTrend(), RunsDayBars(), SpendDayBars(), StatusDonut(), Swatch(), ToolShareBar(), Bar() (+17 more)

### Community 44 - "File Properties and Storage"
Cohesion: 0.12
Nodes (26): foldersService, DocumentPreviewModal(), Props, FolderPickerModal(), FolderPickerModalProps, ViewMode, PropertiesDialog(), statusLabel() (+18 more)

### Community 45 - "OAuth Flow and Handoff"
Cohesion: 0.15
Nodes (20): APP_SCHEME, APP_STATE_PREFIX, AppReturnKind, AppReturnParams, appReturnUrl(), isAppState(), orphanConnectReturnUrl(), decodePending() (+12 more)

### Community 46 - "SEO Document Head"
Cohesion: 0.13
Nodes (26): Search engines and link previews, applyHead(), applyRouteHead(), currentPathname(), ensureCanonical(), ensureMeta(), Override, setDocumentHead() (+18 more)

### Community 47 - "chatRuns.ts"
Cohesion: 0.11
Nodes (27): SseEvent, abortChatRun(), ChatRun, emit(), finish(), getChatRun(), InternalRun, Listener (+19 more)

### Community 48 - "Hub Headers and Navigation"
Cohesion: 0.09
Nodes (31): react-router-dom, HubHeaderProvider(), HubTabLinks(), HubTabs(), HeaderRow(), PageHeader(), PageHeaderProps, RoutedHeader() (+23 more)

### Community 49 - "Credentials API and Balance"
Cohesion: 0.14
Nodes (20): CreateCredentialData, CredentialBalance, CredentialField, CredentialFieldSchema, credentialsService, getCredentialBalance(), CredentialBalanceLine(), Props (+12 more)

### Community 50 - "Evals.tsx"
Cohesion: 0.05
Nodes (63): DRAFT_TAG, EvalIntent, EvalResult, EvalReview, EvalRun, evalsService, EvalSuite, EvalWorld (+55 more)

### Community 51 - "ScheduledSection.tsx"
Cohesion: 0.27
Nodes (9): Mission, missionsService, Trigger, until(), MISSION_STATUS_STYLE, MissionCard(), MissionsSection(), ScheduledSection() (+1 more)

### Community 52 - "Chat Welcome and Setup"
Cohesion: 0.13
Nodes (21): ChatWelcome(), ChatWelcomeProps, readSetupHidden(), SetupRow(), writeSetupHidden(), hasConnectedAccount(), hasLiveAgent(), SetupFacts (+13 more)

### Community 53 - "Turn Receipt Summary"
Cohesion: 0.08
Nodes (23): ToolTraceEntry, BROWSE_FILES, BROWSER, CHART, CODE, DELEGATE, fileNameOf(), IMAGE (+15 more)

### Community 54 - "App Frame and Error Boundary"
Cohesion: 0.11
Nodes (15): AppFrame(), SaveProvider(), ErrorBoundary, Props, State, ImagineGlobalTracker(), kindIcon(), useNotifiedSet() (+7 more)

### Community 55 - "HITL Reminders and Events"
Cohesion: 0.22
Nodes (18): asText(), SocketMessage, useHITLReminders(), announceChatSessionUpdated(), CHAT_SESSION_UPDATED_EVENT, decideSurface(), IDENTITY_KEYS, isViewingTarget() (+10 more)

### Community 56 - "MCP Service API"
Cohesion: 0.10
Nodes (20): ConnectorKind, CreateMCPServerData, HeldTool, HeldToolsGroup, isRemoteServerType(), MCPServer, MCPServerType, MCPTool (+12 more)

### Community 57 - "recentPages.ts"
Cohesion: 0.17
Nodes (21): track(), MODIFIER_KEYS, recordVisit(), titleOverrides, useRecentPagesTracker(), useRecentTitle(), VISIT_MS, EXCLUDED (+13 more)

### Community 58 - "Chat History Sidebar"
Cohesion: 0.15
Nodes (18): ChatHistorySidebar(), ChatHistorySidebarProps, Group, GROUP_LABELS, groupOf(), isPhone(), addDays(), DAY_ORDER (+10 more)

### Community 59 - "App TypeScript Config"
Cohesion: 0.08
Nodes (24): compilerOptions, allowImportingTsExtensions, baseUrl, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+16 more)

### Community 60 - "Vitest Unit Tests"
Cohesion: 0.23
Nodes (5): msw, handlers, THEME, MockObserver, server

### Community 61 - "Auth State and Google Sign-in"
Cohesion: 0.12
Nodes (25): react, User, Alert(), Tone, IconTile(), Tone, TONES, AssistantContext (+17 more)

### Community 62 - "documents.ts"
Cohesion: 0.10
Nodes (21): ArchiveEntry, Breadcrumb, DocumentAuthor, DocumentChunk, DocumentListPage, DocumentMatchKind, DocumentVersion, Folder (+13 more)

### Community 63 - "Imagine API and Styles"
Cohesion: 0.15
Nodes (19): EMPTY_CAPABILITIES, findModel(), GenerationRequest, GenerationStatus, hasModels(), imagineApi, Range, Props (+11 more)

### Community 64 - "Markdown Message Rendering"
Cohesion: 0.11
Nodes (23): AnchorProps, CARD_STYLES, Citation(), CodeBlock(), CodeProps, ElementProps, FilePathLink(), hostnameOf() (+15 more)

### Community 65 - "FileCards.tsx"
Cohesion: 0.27
Nodes (10): ACTION_LABEL, diffText(), FileCard(), formatBytes(), TYPE_ICON, useDocumentWhenVisible(), ALIASES, languageFor() (+2 more)

### Community 66 - "File Explorer Items View"
Cohesion: 0.25
Nodes (17): AuthorTag(), DetailsView(), ItemIcon(), ItemShell(), ItemsView(), MoreButton(), NameCell(), RenameInput() (+9 more)

### Community 67 - "Explorer Navigation Tree"
Cohesion: 0.18
Nodes (12): Props, clickSelect(), collator, emptySelection(), modifiedOf(), nextSort(), Selection, Sort (+4 more)

### Community 68 - "Data Extraction Panel"
Cohesion: 0.16
Nodes (18): ExtractedRow, ExtractionSchema, extractionService, FieldType, RowStatus, SchemaField, Listing, Page (+10 more)

### Community 69 - "Spreadsheet Editor"
Cohesion: 0.27
Nodes (12): cellRef(), CellValue, chunk(), columnName(), diffCells(), parseTasks(), quote(), serializeTasks() (+4 more)

### Community 70 - "Theme and Accent Sync"
Cohesion: 0.17
Nodes (18): ACCENTS, hasLocal(), isAccent(), THEMES, ThemeSync(), mount(), Probe(), updateProfile (+10 more)

### Community 71 - "E2E Session Helpers"
Cohesion: 0.16
Nodes (12): Account, apiAs(), BYPASS_HEADERS, PASSWORD, registerAccount(), signIn(), sleep(), PHONE (+4 more)

### Community 72 - "Vite and Vitest Config"
Cohesion: 0.11
Nodes (10): entry, result, root, alternatives, app, frontendRoot, here, nginx (+2 more)

### Community 73 - "CredentialModal.tsx"
Cohesion: 0.22
Nodes (13): handleApiError(), Credential, CredentialType, CredentialModal(), CredentialModalProps, IconMap, CHANNEL_ICONS, ChannelCard() (+5 more)

### Community 74 - "Connection Status and Setup"
Cohesion: 0.24
Nodes (9): anyConnected(), ConnectionStatus, connectionStatus(), credentialStatus(), missingCredentialTypes(), GOOGLE, HELD, NONE (+1 more)

### Community 75 - "Organizations and Invites"
Cohesion: 0.16
Nodes (20): CaptureMode, CURATOR_ROLES, InviteList, MANAGER_ROLES, MyInvite, OrgInvite, OrgMember, OrgRole (+12 more)

### Community 76 - "AuthContext.tsx"
Cohesion: 0.18
Nodes (14): setUnauthorizedCallback(), AuthProvider(), AuthContext, abortAllChatRuns, renderAuth(), claimAccountData(), clearAccountQueries(), forgetAccountData() (+6 more)

### Community 77 - "Slide Deck Editor"
Cohesion: 0.13
Nodes (24): DECK, DECK_THEMES, deckDraft(), DraftBody, NEW_SLIDES, pickDeck(), Presenter(), ReadOnlyNotice() (+16 more)

### Community 78 - "Media Preview and Get Started"
Cohesion: 0.31
Nodes (8): canOpenInPane(), MediaPreviewProps, LinkPreviewButton(), ServerPreviewButton(), useBrowserAvailable(), isOwnOrigin(), isSafeExternalUrl(), openExternal()

### Community 79 - "RecentList.tsx"
Cohesion: 0.22
Nodes (13): activityService, FileActivityKind, LiveKind, RecentItem, ChatStatus(), RecentList(), RecentRow(), ACTIVITY_FILES_KEY (+5 more)

### Community 80 - "filePreview.ts"
Cohesion: 0.16
Nodes (14): CONVERTIBLE_IMAGE_EXTS, IMAGE_TYPES, joinSource(), LEGACY_OFFICE_EXTS, LEGACY_OFFICE_TYPES, LEGACY_TARGET, Notebook, NotebookCell (+6 more)

### Community 81 - "chat.ts"
Cohesion: 0.06
Nodes (40): ApprovalDetailFields, CacheSummary, ChartPoint, ChartSeries, ChatContext, ChatMessage, ChatRunState, chatService (+32 more)

### Community 82 - "PaneTabStrip.tsx"
Cohesion: 0.24
Nodes (11): Props, isPhone(), IconFor(), PaneTabStrip(), Props, tabElement(), tabs, isSwipeDownToClose() (+3 more)

### Community 83 - "NeedsYou.tsx"
Cohesion: 0.07
Nodes (43): hitlOption(), ACTIONS, NeedsYou(), timeAgo(), timeLeft(), typeConfig, waitedFor(), ArgumentsEditor() (+35 more)

### Community 84 - "Settings.tsx"
Cohesion: 0.11
Nodes (22): AuthResponse, authService, BackendProfileResponse, LoginCredentials, OTPVerifyResponse, ProfileUpdatePayload, RegisterData, AccountData() (+14 more)

### Community 85 - "Node TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, moduleResolution, noEmit (+11 more)

### Community 86 - "Agents.tsx"
Cohesion: 0.12
Nodes (21): AgentInput, AgentRunStarted, agentsService, DELAYED_ENTRANCE, PaneLoader(), Spinner(), AgentCreateWizard(), Question (+13 more)

### Community 87 - "TipTapEditor.tsx"
Cohesion: 0.12
Nodes (38): AppEditor(), LatexEditor, TipTapEditor, Divider(), EditorError(), EditorLoading(), SaveStatus(), StaleBanner() (+30 more)

### Community 88 - "Command Result Cards"
Cohesion: 0.29
Nodes (17): AgentRunCard(), CommandCard(), CommandCardData, CommandCardProps, ConfirmButtons(), CostCard(), FindingsCard(), GoalConfirmCard() (+9 more)

### Community 89 - "Template Packs"
Cohesion: 0.20
Nodes (16): isUnavailable(), PackAvailability, packAvailability(), PackMemberAvailability, autonomyStyle, FILTERS, GRANT_COPY, granted() (+8 more)

### Community 90 - "oauthFlow.ts"
Cohesion: 0.25
Nodes (12): currentPath(), encodePending(), OAuthFlowKind, OAuthResult, PENDING_OAUTH_KEY, PENDING_OAUTH_TTL_MS, PendingOAuth, prefersRedirect() (+4 more)

### Community 91 - "Markdown Math and Citations"
Cohesion: 0.21
Nodes (10): react-markdown@^10.1.0, react-markdown, CitationOptions, citationUrlTransform(), citedIndices(), OPAQUE_NODES, remarkCitations(), rewrite() (+2 more)

### Community 92 - "websocket.ts"
Cohesion: 0.21
Nodes (11): Engineering notes, Live updates, useLiveRun(), backoffDelay(), buildSocketUrl(), ReconnectPolicy, SocketStatus, useSocket() (+3 more)

### Community 93 - "usePersistedState"
Cohesion: 0.53
Nodes (5): backingStore(), Options, PersistedStorage, read(), usePersistedState()

### Community 94 - "Button"
Cohesion: 0.10
Nodes (38): ApiAuth, ApiConnection, CredentialNeed, CustomToolKind, DataConnection, datasourcesService, SharedTool, ShareVisibility (+30 more)

### Community 95 - "Live Test Budget"
Cohesion: 0.20
Nodes (14): BUDGET_FILE, BUDGET_USD, BudgetFile, here, initLiveRun(), LiveResult, readBudgetFile(), readOpenRouterUsage() (+6 more)

### Community 96 - "Orchestrator Limits"
Cohesion: 0.33
Nodes (14): LimitRow(), OrchestratorTab(), clamp(), DEFAULT_LIMITS, describeDuration(), isDefault(), limitsFromProfile(), OrchestratorLimits (+6 more)

### Community 97 - "Voice Input"
Cohesion: 0.24
Nodes (13): Props, RecordingTimer(), VoiceInputButton(), Options, useVoiceInput(), voiceInputSupported(), VoiceState, appendTranscript() (+5 more)

### Community 98 - "Agent Templates API"
Cohesion: 0.13
Nodes (19): AgentTemplate, InstalledTool, InstallResult, PublicAgent, PublishInput, RequirementCandidate, RequirementChoices, RequirementType (+11 more)

### Community 99 - "Imagine Agent API"
Cohesion: 0.24
Nodes (12): imagineAgent, ImagineChatResponse, ImagineConversation, ImagineGeneration, ImagineIntent, ImagineMessage, Props, Props (+4 more)

### Community 100 - "CodeView.tsx"
Cohesion: 0.24
Nodes (8): highlight.js@^11.12.0, highlight.js, CodeView(), HighlightFn, loadHighlighter(), Props, useHighlighter(), GRAMMARS

### Community 101 - "RecentlyDone.tsx"
Cohesion: 0.27
Nodes (9): FileActivityItem, triggersService, when(), FileActivity(), Icon(), sub(), OUTCOME_CLS, RecentlyDone() (+1 more)

### Community 102 - "Plan Stream Reducer"
Cohesion: 0.15
Nodes (24): ElapsedTime(), initialsOf(), PanelBody(), PanelHeader(), PLAN_RAIL_WIDTH, PlanPanel(), Props, stateOf() (+16 more)

### Community 103 - "Agent Builder Advanced Fields"
Cohesion: 0.17
Nodes (12): BUILDER_VIEW_KEY, BuilderView, changedAdvancedFields(), ESSENTIAL, ESSENTIAL_FIELDS, isEssentialField(), NOT_SHOWN, NOT_SHOWN_SET (+4 more)

### Community 104 - "Published Page Rendering"
Cohesion: 0.24
Nodes (13): isLatexFile(), htmlDocument(), KINDS, PAGE_HTML_CSP, ReportPart, splitReport(), describePage(), FilePage() (+5 more)

### Community 105 - "Document Search"
Cohesion: 0.17
Nodes (14): DocumentSearchHit, DocumentSearchResult, FolderSearchHit, canNarrow(), docItem(), folderItem(), isSearchable(), MIN_SEARCH_CHARS (+6 more)

### Community 106 - "Eval Case Editor"
Cohesion: 0.34
Nodes (12): EvalCase, CaseEditor(), saveError(), CaseForm, EMPTY_FORM, firstError(), formatParam(), GraderRow (+4 more)

### Community 107 - "NPM Scripts"
Cohesion: 0.14
Nodes (14): scripts, build, build:deployment, contract:check, contract:sync, dev, lint, preview (+6 more)

### Community 108 - "ChatGPT Plan Sign-In"
Cohesion: 0.30
Nodes (9): chatgptPlanService, ChatGPTPlanStatus, ChatGPTPlanPanel(), Props, planErrorMessage(), PlanView, planView(), SIGN_IN_POLL_MS (+1 more)

### Community 109 - "Media Generation Controls"
Cohesion: 0.24
Nodes (12): ModelCapability, AspectRatioSelector(), parseRatio(), previewSize(), Props, ChipRow(), Field(), FRAME_LABELS (+4 more)

### Community 110 - "User Memory Tab"
Cohesion: 0.27
Nodes (9): MemoryList, memoryService, UserMemory, MemoryTab(), groupMemories(), isHidden(), MEMORY_CATEGORY_LABELS, MEMORY_CATEGORY_ORDER (+1 more)

### Community 111 - "Effort Level Picker"
Cohesion: 0.13
Nodes (19): AIProvider, EffortPicker(), Props, GUEST_MODELS, PROVIDERS, DEFAULT_MODEL, DEFAULT_PROVIDER, GUEST_MODEL (+11 more)

### Community 112 - "File Preview Auto-Open"
Cohesion: 0.25
Nodes (10): FileCardData, useFilePreview(), AutoOpenFiles(), Props, AUTO_OPEN_MIN_WIDTH, AutoOpenInput, shouldAutoOpen(), liveRunKey() (+2 more)

### Community 113 - "Runs.tsx"
Cohesion: 0.33
Nodes (7): PageTab, PageTabs(), PageTabsProps, ACTIVITY_TAB_LABELS, ACTIVITY_TABS, ActivityTab, parseActivityTab()

### Community 114 - "Chat Draft Persistence"
Cohesion: 0.26
Nodes (8): CHAT_DRAFT_MAX_CHARS, chatDraftKey(), clearChatDraft(), defaultStore(), DraftStore, readChatDraft(), useChatDraft(), writeChatDraft()

### Community 115 - "Frontend Structure Guide"
Cohesion: 0.15
Nodes (12): 2. Shared renderers moved to `components/content/`, 3. Each feature has a front door, and ESLint guards it, 4. `@/` imports instead of `../../../`, 5. The landing page is a feature folder (2026-11-27), 5. The side pane is shared, in `components/pane/` (2026-11-17), 6. Rules two screens need live in `lib/` (2026-11-19), How the frontend is organised, How to add a new feature (+4 more)

### Community 116 - "Agent Revision History"
Cohesion: 0.36
Nodes (7): AgentRevision, logsService, RevisionEntry(), summariseValue(), useRestoreRevision(), RevisionHistory(), AgentHistory()

### Community 117 - "lucide-react"
Cohesion: 0.18
Nodes (9): lucide-react, sonner, PillSelect(), Props, REASONS, REPEAT_LABEL, SendButtonProps, SendButtonSize (+1 more)

### Community 118 - "Turn Stream Reconnect"
Cohesion: 0.14
Nodes (15): attachOnce(), API_URL, drainFrames(), StreamRequest, StreamRequestError, streamSse(), followTurn(), FollowTurnOptions (+7 more)

### Community 119 - "VFS Path Resolution"
Cohesion: 0.24
Nodes (11): DOCS, FOLDERS, listDocs, listFolders, documentsHrefFor(), findDocument(), linkablePath(), LINKED_ROOTS (+3 more)

### Community 120 - "Univer Spreadsheet Editor"
Cohesion: 0.21
Nodes (9): @univerjs/preset-sheets-core@^1.0.2, @univerjs/presets@^1.0.2, @univerjs/preset-sheets-core, @univerjs/presets, normalise(), Props, stable(), UniverSheet() (+1 more)

### Community 121 - "notifications.ts"
Cohesion: 0.25
Nodes (7): paged(), HITLReminderPayload, NotificationPreferences, PushSubscriptionPayload, PushSubscriptionRow, ScheduledReminder, asArray()

### Community 122 - "Decision Model Picker"
Cohesion: 0.19
Nodes (11): DecisionModel, decisionModelLabel(), DecisionModelListing, DecisionProvider, decisionsService, formatPrice(), base, DecisionModelPicker() (+3 more)

### Community 123 - "Skills Page"
Cohesion: 0.18
Nodes (14): Skill, SkillInput, SkillSearchPage, skillsService, SkillTab, IconButton, IconButtonProps, CATEGORIES (+6 more)

### Community 124 - "Solution Draft Presence"
Cohesion: 0.31
Nodes (6): SolutionRow(), SolutionRowProps, prefersReducedMotion(), PresenceState, usePresence(), attentionLabel()

### Community 125 - "Tools Catalogue API"
Cohesion: 0.20
Nodes (9): ToolCategory, ToolChange, ToolEffect, ToolEntry, ToolRequirement, ToolsCatalogue, ToolSetting, toolsService (+1 more)

### Community 126 - "E2E Bug Reporter"
Cohesion: 0.25
Nodes (6): attachmentsOf(), BugEntry, BugsReporter, openWorkRef(), stepsOf(), videoName()

### Community 127 - "Media Model Picker"
Cohesion: 0.36
Nodes (8): Capabilities, MediaKind, capabilitySummary(), Props, ModelRail(), Props, shortName(), tagline()

### Community 128 - "Connector Card Fields Form"
Cohesion: 0.36
Nodes (7): CardField, CardFieldsForm(), CardFieldsFormProps, FieldInput(), matchesPattern(), REGION, SUBDOMAIN

### Community 129 - "explainRunError.ts"
Cohesion: 0.18
Nodes (7): ActionFor, Rule, RULES, RunErrorAction, RunErrorContext, RunErrorExplanation, ctx

### Community 130 - "Streaming Markdown Healing"
Cohesion: 0.42
Nodes (7): closeEmphasis(), healCodeSpan(), healLink(), healStreamingTail(), isWordChar(), lastBlockStart(), maskCode()

### Community 131 - "Frontend Test Docs"
Cohesion: 0.22
Nodes (8): Against production (free specs only), E2E: free and live specs, Environment variables, Frontend Tests, One-time install, Run, Running the free specs, Running the live specs

### Community 132 - "TriggerModal.tsx"
Cohesion: 0.42
Nodes (7): draftOf(), TriggerModal(), webhookDraftOf(), emptyWebhookDraft(), WebhookDraft, Field(), WebhookEditor()

### Community 133 - "LatexPreview.tsx"
Cohesion: 0.13
Nodes (21): katex@^0.19.0, katex, Blocks(), HEADING_CLASS, ImageNote(), Inlines(), LatexPreview(), Props (+13 more)

### Community 134 - "Vite Build Config"
Cohesion: 0.18
Nodes (7): @rolldown/plugin-babel@^0.2.4, vite@^8.3.0, @vitejs/plugin-react@^6.1.1, @rolldown/plugin-babel, vite, @vitejs/plugin-react, PDFJS_ASSET_DIRS

### Community 135 - "useMarkdownMath.ts"
Cohesion: 0.29
Nodes (3): loadMath(), MathPipeline, useMarkdownMath()

### Community 136 - "PaneBody.tsx"
Cohesion: 0.54
Nodes (5): BodyHeader(), FileBody(), HtmlBody(), MediaBody(), PaneBody()

### Community 137 - "HITL Orchestrator API"
Cohesion: 0.29
Nodes (6): HITLDetail, HITLOption, HITLRequest, HITLRespondOutcome, HITLResponse, orchestratorService

### Community 138 - "Tab Title Progress"
Cohesion: 0.36
Nodes (5): idle, Input, progressTitle(), TitleProgressState, useTitleProgress()

### Community 139 - "Unique Heading IDs"
Cohesion: 0.32
Nodes (7): HastNode, HastProperty, ID_ATTRIBUTES, rehypeUniqueIds(), scoped(), UniqueIdsOptions, visit()

### Community 140 - "Tailwind Theme Config"
Cohesion: 0.25
Nodes (6): amber, green, human, neutral, red, violet

### Community 141 - "ReminderPreferences.tsx"
Cohesion: 0.46
Nodes (7): ReminderPreferences(), Row(), toApiTime(), Toggle(), toInputTime(), deviceNotificationState(), requestDeviceNotificationPermission()

### Community 142 - "markdownMath.ts"
Cohesion: 0.46
Nodes (6): codeSpanEnd(), escapeCurrencyLine(), inlineMathCloser(), looksLikeMath(), normalizeLine(), normalizeMathDelimiters()

### Community 143 - "Context Menu"
Cohesion: 0.29
Nodes (9): ContextMenu(), MenuEntry, MenuItem, MenuList(), Props, Row(), currentlyDesktop(), DESKTOP_QUERY (+1 more)

### Community 144 - "Dashboards.tsx"
Cohesion: 0.43
Nodes (5): Dashboard, dashboardsService, DashboardTile, Dashboards(), Tile()

### Community 145 - "ResultCard.tsx"
Cohesion: 0.43
Nodes (6): Generation, aspectStyle(), Props, ResultCard(), downloadFile(), extensionFor()

### Community 146 - "Generated API Types"
Cohesion: 0.33
Nodes (5): components, $defs, operations, paths, webhooks

### Community 147 - "vitest"
Cohesion: 0.12
Nodes (9): @testing-library/react, vitest, PYTHON, deleteAccount, exportAccount, answer, question, emailCall (+1 more)

### Community 148 - "AIAAS Web App"
Cohesion: 0.33
Nodes (4): AIAAS Web App, Checks, Engineering notes, Screens

### Community 149 - "Code Fence Plugin"
Cohesion: 0.60
Nodes (4): CodeNode, remarkCodeFence(), safeTag(), tag()

### Community 150 - "Legal Pages"
Cohesion: 0.40
Nodes (3): Doc, PRIVACY, TERMS

### Community 151 - "knowledgeBases.ts"
Cohesion: 0.40
Nodes (5): KnowledgeBaseBackend, KnowledgeBaseListPage, KnowledgeBaseRow, KnowledgeBaseSharingPatch, knowledgeBasesService

### Community 152 - "Agents Walkthrough Spec"
Cohesion: 0.67
Nodes (3): AGENTS, beat(), pan()

### Community 153 - "NavPane.tsx"
Cohesion: 0.53
Nodes (5): NavPane(), Props, TreeNode(), Location, sameLocation()

## Knowledge Gaps
- **1 isolated node(s):** `RFC-4180`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 955 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `react` connect `Auth State and Google Sign-in` to `commandMenu.ts`, `Chat Page Core`, `File Editor App Shell`, `Editor Chrome Components`, `Layout and Spend Navigation`, `Runtime Dependencies`, `App Routing`, `Change Sets and Undo`, `LiveList.tsx`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Recent Files and App Tabs`, `client.ts`, `Messaging and Held Sends`, `Keyboard Shortcuts`, `Plan View Dock`, `File Preview Viewers`, `Solutions API`, `Connector Catalogue UI`, `Shared UI Controls`, `Pane State and Link Preview`, `CodeMirror Language Packages`, `Chat Stream Reducer`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Dialogs and Import`, `Imagine.tsx`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Run History and Controls`, `Insights Dashboard Charts`, `File Properties and Storage`, `OAuth Flow and Handoff`, `SEO Document Head`, `chatRuns.ts`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals.tsx`, `ScheduledSection.tsx`, `Chat Welcome and Setup`, `App Frame and Error Boundary`, `HITL Reminders and Events`, `MCP Service API`, `recentPages.ts`, `Chat History Sidebar`, `Imagine API and Styles`, `Markdown Message Rendering`, `FileCards.tsx`, `File Explorer Items View`, `Data Extraction Panel`, `Theme and Accent Sync`, `CredentialModal.tsx`, `Organizations and Invites`, `AuthContext.tsx`, `Slide Deck Editor`, `Media Preview and Get Started`, `RecentList.tsx`, `chat.ts`, `PaneTabStrip.tsx`, `NeedsYou.tsx`, `Settings.tsx`, `Agents.tsx`, `TipTapEditor.tsx`, `Command Result Cards`, `Template Packs`, `websocket.ts`, `usePersistedState`, `Button`, `Orchestrator Limits`, `Voice Input`, `Agent Templates API`, `Imagine Agent API`, `CodeView.tsx`, `Plan Stream Reducer`, `Published Page Rendering`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `Media Generation Controls`, `User Memory Tab`, `Effort Level Picker`, `File Preview Auto-Open`, `Runs.tsx`, `Chat Draft Persistence`, `Agent Revision History`, `lucide-react`, `Univer Spreadsheet Editor`, `Decision Model Picker`, `Skills Page`, `Solution Draft Presence`, `Media Model Picker`, `Connector Card Fields Form`, `TriggerModal.tsx`, `LatexPreview.tsx`, `useMarkdownMath.ts`, `PaneBody.tsx`, `Tab Title Progress`, `ReminderPreferences.tsx`, `Context Menu`, `Dashboards.tsx`, `ResultCard.tsx`, `vitest`, `NavPane.tsx`?**
  _High betweenness centrality (0.233) - this node is a cross-community bridge._
- **What connects `RFC-4180` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `commandMenu.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.12380952380952381 - nodes in this community are weakly interconnected._
- **Why does `cn()` connect `File Explorer Items View` to `commandMenu.ts`, `Chat Page Core`, `File Editor App Shell`, `Editor Chrome Components`, `LatexPreview.tsx`, `Layout and Spend Navigation`, `Change Sets and Undo`, `LiveList.tsx`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Recent Files and App Tabs`, `Context Menu`, `NotificationsTab.tsx`, `ResultCard.tsx`, `Messaging and Held Sends`, `ReminderPreferences.tsx`, `Dashboards.tsx`, `File Preview Viewers`, `Solutions API`, `NavPane.tsx`, `Shared UI Controls`, `Pane State and Link Preview`, `Connector Catalogue UI`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Dialogs and Import`, `Imagine.tsx`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `Run History and Controls`, `File Properties and Storage`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals.tsx`, `ScheduledSection.tsx`, `Chat Welcome and Setup`, `MCP Service API`, `Chat History Sidebar`, `Auth State and Google Sign-in`, `Imagine API and Styles`, `Markdown Message Rendering`, `FileCards.tsx`, `Data Extraction Panel`, `CredentialModal.tsx`, `Slide Deck Editor`, `Media Preview and Get Started`, `RecentList.tsx`, `chat.ts`, `PaneTabStrip.tsx`, `NeedsYou.tsx`, `Settings.tsx`, `Agents.tsx`, `TipTapEditor.tsx`, `Command Result Cards`, `Template Packs`, `Button`, `Orchestrator Limits`, `Agent Templates API`, `Imagine Agent API`, `CodeView.tsx`, `RecentlyDone.tsx`, `Media Generation Controls`, `Effort Level Picker`, `Runs.tsx`, `lucide-react`, `Decision Model Picker`, `Skills Page`, `Solution Draft Presence`, `Media Model Picker`?**
  _High betweenness centrality (0.123) - this node is a cross-community bridge._
- **Should `Chat Page Core` be split into smaller, more focused modules?**
  _Cohesion score 0.06189640035118525 - nodes in this community are weakly interconnected._
- **Why does `vitest` connect `vitest` to `commandMenu.ts`, `Chat Page Core`, `File Editor App Shell`, `Editor Chrome Components`, `Layout and Spend Navigation`, `Runtime Dependencies`, `Change Sets and Undo`, `LiveList.tsx`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Recent Files and App Tabs`, `ESLint and Dev Tooling`, `NotificationsTab.tsx`, `client.ts`, `Messaging and Held Sends`, `Keyboard Shortcuts`, `Side Pane Tabs`, `Plan View Dock`, `File Preview Viewers`, `Solutions API`, `Connector Catalogue UI`, `Shared UI Controls`, `Pane State and Link Preview`, `Chat Stream Reducer`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `Run History and Controls`, `Insights Dashboard Charts`, `File Properties and Storage`, `OAuth Flow and Handoff`, `SEO Document Head`, `chatRuns.ts`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals.tsx`, `Chat Welcome and Setup`, `Turn Receipt Summary`, `HITL Reminders and Events`, `recentPages.ts`, `Chat History Sidebar`, `Vitest Unit Tests`, `Auth State and Google Sign-in`, `Markdown Message Rendering`, `File Explorer Items View`, `Explorer Navigation Tree`, `Spreadsheet Editor`, `Theme and Accent Sync`, `Vite and Vitest Config`, `Connection Status and Setup`, `AuthContext.tsx`, `Media Preview and Get Started`, `chat.ts`, `PaneTabStrip.tsx`, `NeedsYou.tsx`, `Template Packs`, `oauthFlow.ts`, `Orchestrator Limits`, `Voice Input`, `Plan Stream Reducer`, `Agent Builder Advanced Fields`, `Published Page Rendering`, `Document Search`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `User Memory Tab`, `Effort Level Picker`, `File Preview Auto-Open`, `Runs.tsx`, `Chat Draft Persistence`, `Turn Stream Reconnect`, `VFS Path Resolution`, `Decision Model Picker`, `Solution Draft Presence`, `Connector Card Fields Form`, `explainRunError.ts`, `Streaming Markdown Healing`, `LatexPreview.tsx`, `Vite Build Config`, `PaneBody.tsx`, `HITL Orchestrator API`, `Tab Title Progress`, `markdownMath.ts`, `toolShare.test.ts`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Should `File Editor App Shell` be split into smaller, more focused modules?**
  _Cohesion score 0.09234972677595628 - nodes in this community are weakly interconnected._