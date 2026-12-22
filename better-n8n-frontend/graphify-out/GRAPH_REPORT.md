# Graph Report - better-n8n-frontend  (2026-12-22)

## Corpus Check
- 645 files · ~498,611 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: .css 4, (none) 3, .conf 1)

## Summary
- 3771 nodes · 11313 edges · 164 communities (157 shown, 7 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 52 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9ba490a6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- commandMenu.ts
- Chat Page Core
- ShareDialog.tsx
- sheetGrid.ts
- LaTeX Preview Rendering
- useAuth
- Runtime Dependencies
- Documents and Folders API
- App Routing
- Change Sets and Undo
- LiveList.tsx
- Office File Previews
- Chat Message Rendering
- Schedule Editor
- @tanstack/react-query
- ESLint and Dev Tooling
- NotificationsPanel.tsx
- TipTapEditor.tsx
- Messaging and Held Sends
- Keyboard Shortcuts
- Side Pane Tabs
- Plan View Dock
- File Preview Viewers
- SolutionForm.tsx
- Playwright Flow Tests
- Connector Catalogue UI
- Shared UI Controls
- SidePane.tsx
- CodeMirror Language Packages
- Chat Stream Reducer
- Turn Cost and Spend
- Chat Header and Settings
- PDF.js Viewer
- Modal
- Imagine.tsx
- Remote Browser Preview
- Agent Tool Permissions
- Solution Insights Library
- Browser Tab and Chips
- Landing Page Content
- Live Model E2E Tests
- TipTapEditor.tsx
- RunDetail.tsx
- Insights Dashboard Charts
- Documents.tsx
- OAuth Flow and Handoff
- SEO Document Head
- chatRuns.ts
- Hub Headers and Navigation
- Credentials API and Balance
- Evals.tsx
- lib/commands.ts
- Chat Welcome and Setup
- Turn Receipt Summary
- App Frame and Error Boundary
- HITL Reminders and Events
- MCP Service API
- Button
- Chat History Sidebar
- App TypeScript Config
- vitest
- Auth State and Google Sign-in
- client.ts
- Imagine API and Styles
- Markdown Message Rendering
- FileCards.tsx
- File Explorer Items View
- evals.ts
- Data Extraction Panel
- Settings.tsx
- Theme and Accent Sync
- E2E Session Helpers
- Vite and Vitest Config
- paneState.ts
- Connection Status and Setup
- Organizations and Invites
- AuthContext.tsx
- OfficeEditors.tsx
- Media Preview and Get Started
- apiErrorMessage
- Apps.tsx
- chat.ts
- origins.ts
- NeedsYou.tsx
- auth.ts
- Node TypeScript Config
- Agents.tsx
- LatexEditor.tsx
- Command Result Cards
- Template Packs
- ChartArtifact.tsx
- Markdown Math and Citations
- explorer.ts
- OfficePreview.tsx
- navigation.ts
- Live Test Budget
- Orchestrator Limits
- Voice Input
- Agent Templates API
- Imagine Agent API
- ArgumentsEditor.tsx
- followTurn.ts
- Plan Stream Reducer
- Agent Builder Advanced Fields
- Published Page Rendering
- documents.ts
- Eval Case Editor
- NPM Scripts
- ChatGPT Plan Sign-In
- Media Generation Controls
- MemoryTab.tsx
- nodeService.ts
- File Preview Auto-Open
- Runs.tsx
- Chat Draft Persistence
- Frontend Structure Guide
- agents.ts
- ChatSession
- ToolApprovalCard.tsx
- VFS Path Resolution
- Univer Spreadsheet Editor
- agentConfig.ts
- Decision Model Picker
- Skills Page
- chat.ts
- Tools.tsx
- E2E Bug Reporter
- ModelPicker.tsx
- documentSearch.ts
- useEffortSelection.ts
- Streaming Markdown Healing
- Frontend Test Docs
- TriggerModal.tsx
- Button
- Vite Build Config
- RunDetail.tsx
- StyleGallery.tsx
- HITL Orchestrator API
- Tab Title Progress
- Unique Heading IDs
- Tailwind Theme Config
- PlanPanel.tsx
- markdownMath.ts
- Context Menu
- PendingSends.tsx
- ResultCard.tsx
- bits.tsx
- csv.ts
- DraftCases.tsx
- UsageTable.tsx
- utils.ts
- KnowledgeBaseSharing.tsx
- Agents Walkthrough Spec
- AgentScorecard.tsx
- Landing Page Spec
- TypeScript Project Config
- WorldCard.tsx
- What changed (2026-11-16)
- remarkCodeFence.ts
- MockObserver
- toolShare.test.ts

## God Nodes (most connected - your core abstractions)
1. `cn()` - 320 edges
2. `react` - 229 edges
3. `lucide-react` - 178 edges
4. `vitest` - 154 edges
5. `@tanstack/react-query` - 103 edges
6. `StandaloneChat()` - 92 edges
7. `Button` - 79 edges
8. `react-router-dom` - 76 edges
9. `apiErrorMessage()` - 65 edges
10. `sonner` - 59 edges

## Surprising Connections (you probably didn't know these)
- `Live updates` --references--> `useSocket()`  [INFERRED]
  BEGINNER_GUIDE.md → src/lib/websocket.ts
- `The side pane (`components/pane/`)` --references--> `SidePane()`  [INFERRED]
  BEGINNER_GUIDE.md → src/components/pane/SidePane.tsx
- `Search engines and link previews` --references--> `setDocumentHead()`  [INFERRED]
  BEGINNER_GUIDE.md → src/hooks/useDocumentHead.ts
- `Gotchas` --references--> `safeNext()`  [EXTRACTED]
  BEGINNER_GUIDE.md → src/lib/nextPath.ts
- `The side pane (`components/pane/`)` --references--> `useFilePreview()`  [INFERRED]
  BEGINNER_GUIDE.md → src/components/files/filePreviewState.ts

## Import Cycles
- None detected.

## Communities (164 total, 7 thin omitted)

### Community 0 - "commandMenu.ts"
Cohesion: 0.08
Nodes (52): Agent, ChatSessionSummary, CommandMenu(), optionId(), track(), MODIFIER_KEYS, recordVisit(), titleOverrides (+44 more)

### Community 1 - "Chat Page Core"
Cohesion: 0.09
Nodes (33): 1. Chat is now a feature folder, MIN_PAGE_WIDTH, AIChat(), EffortPicker(), GuestBanner(), UNLOCKS, argText(), ChatIntent (+25 more)

### Community 2 - "ShareDialog.tsx"
Cohesion: 0.22
Nodes (16): react-dom@~19.2.8, react-dom, PageKind, pagesService, PageVisibility, PublishedPage, AUDIENCE_ICON, ShareDialog() (+8 more)

### Community 3 - "sheetGrid.ts"
Cohesion: 0.24
Nodes (13): cellRef(), CellValue, chunk(), columnName(), diffCells(), Grid, parseTasks(), quote() (+5 more)

### Community 4 - "LaTeX Preview Rendering"
Cohesion: 0.06
Nodes (60): Blocks(), HEADING_CLASS, ImageNote(), Inlines(), LatexPreview(), Props, RENDERED, STYLE_CLASS (+52 more)

### Community 5 - "useAuth"
Cohesion: 0.12
Nodes (29): react-router-dom, notificationsService, monthSpendLabel(), spendService, SpendSummary, Layout(), MobileBottomNav(), MobileTopBar() (+21 more)

### Community 6 - "Runtime Dependencies"
Cohesion: 0.04
Nodes (65): dependencies, autoprefixer@^10.4.23, axios@^1.20.0, clsx@^2.1.1, date-fns@^4.1.0, highlight.js@^11.12.0, katex@^0.19.0, lucide-react@^0.562.0 (+57 more)

### Community 7 - "Documents and Folders API"
Cohesion: 0.08
Nodes (39): FileActivityKind, LiveKind, ChangeSetSummary, KnowledgeBase, KnowledgeBaseDetail, AgentRevision, AgentStep, AgentTurn (+31 more)

### Community 8 - "App Routing"
Cohesion: 0.08
Nodes (44): AgentBuilder, AgentCreateWizard, AgentHistory, Agents, AIChat, AppContent(), AppFrame, Apps (+36 more)

### Community 9 - "Change Sets and Undo"
Cohesion: 0.10
Nodes (34): ChangeOutcome, ChangeRow, ChangeSetDetail, ChangeSetNode, ChangeTargetType, getChangeSet(), revertChangeSet(), RevertOutcome (+26 more)

### Community 10 - "LiveList.tsx"
Cohesion: 0.21
Nodes (13): LiveItem, elapsed(), runStatus(), errorText(), LiveList(), LiveRow(), hasLiveItems(), KIND_LABELS (+5 more)

### Community 11 - "Office File Previews"
Cohesion: 0.11
Nodes (23): ChartSpec, pickDeck(), Props, SlideEdit, UniverSheetPreview, WorkbookPreview(), Bullet, Cell (+15 more)

### Community 12 - "Chat Message Rendering"
Cohesion: 0.09
Nodes (35): SolutionUsed, FileCards(), DRAFT_OUTCOME_TEXT, DraftAction, DraftResolved, SolutionDraftCard(), SolutionDraftCardProps, SolutionDraftInfo (+27 more)

### Community 13 - "Schedule Editor"
Cohesion: 0.14
Nodes (27): OverlapPolicy, ScheduleDraft, Field(), fromLocalInput(), OVERLAP_COPY, REPEAT_ORDER, ScheduleEditor(), toLocalInput() (+19 more)

### Community 14 - "@tanstack/react-query"
Cohesion: 0.10
Nodes (41): @tanstack/react-query, Document, documentsService, AppBar(), Props, Props, useFullscreen(), FileMenu() (+33 more)

### Community 15 - "ESLint and Dev Tooling"
Cohesion: 0.05
Nodes (40): FEATURE_BOUNDARY, devDependencies, @babel/core@^8.0.5, babel-plugin-react-compiler@^1.0.0, eslint@^10.10.0, @eslint/js@^10.0.1, eslint-plugin-react-hooks@^7.1.1, eslint-plugin-react-refresh@^0.5.7 (+32 more)

### Community 16 - "NotificationsPanel.tsx"
Cohesion: 0.12
Nodes (23): HITLReminderPayload, Notification, NotificationPreferences, PushSubscriptionPayload, PushSubscriptionRow, ScheduledReminder, ACTION_PATHS, actionLink() (+15 more)

### Community 17 - "TipTapEditor.tsx"
Cohesion: 0.18
Nodes (18): SaveStatus(), StaleBanner(), csvSnapshot(), SheetEditor(), snapshotGrid(), stale(), UniverSheet, get (+10 more)

### Community 18 - "Messaging and Held Sends"
Cohesion: 0.10
Nodes (21): ChannelAccount, ChannelCredential, ChannelCredentialField, ChannelStatus, CreatedAccount, HoldActionResult, HoldList, HoldRow (+13 more)

### Community 19 - "Keyboard Shortcuts"
Cohesion: 0.12
Nodes (29): GROUPS, ShortcutsHelpHost(), useShortcuts(), formatKeys(), formatSpec(), isInEditorSurface(), isMac(), isSingleKeySpec() (+21 more)

### Community 20 - "Side Pane Tabs"
Cohesion: 0.10
Nodes (34): Props, isPhone(), IconFor(), PaneTabStrip(), Props, tabElement(), file, html (+26 more)

### Community 21 - "Plan View Dock"
Cohesion: 0.12
Nodes (33): TodoItem, PlanDock(), Props, segmentClass(), PlanSummary(), Props, numberClass(), PlanRow() (+25 more)

### Community 22 - "File Preview Viewers"
Cohesion: 0.10
Nodes (35): ArchiveList(), ConvertedImage(), CsvTableView(), FilePreview(), formatSize(), HtmlFrame(), LatexPreview, LegacyOfficeNotice() (+27 more)

### Community 23 - "SolutionForm.tsx"
Cohesion: 0.20
Nodes (21): ClaimKind, DraftFields, Field(), SolutionForm(), SolutionFormProps, CLAIM_KINDS, ClaimKindInfo, claimKindInfo() (+13 more)

### Community 24 - "Playwright Flow Tests"
Cohesion: 0.14
Nodes (20): @playwright/test, HoldRow, here, openRowPreview(), visibleText(), agentIdByName(), API, arrangePausedWeeklyRun() (+12 more)

### Community 25 - "Connector Catalogue UI"
Cohesion: 0.09
Nodes (31): MCPServerCategory, mcpService, SetupGuide, GetStartedPanel(), GetStartedPanelProps, HeldToolsPanel(), MessagingChannels(), CATEGORY_BLURBS (+23 more)

### Community 26 - "Shared UI Controls"
Cohesion: 0.13
Nodes (20): TriggerStatus, Switch(), RUN_STATUS_COPY, StatusTone, statusTone(), absoluteHookUrl(), curlFor(), AgentSchedules() (+12 more)

### Community 27 - "SidePane.tsx"
Cohesion: 0.17
Nodes (18): FilePreviewContext, FileTarget, BodyHeader(), FileBody(), HtmlBody(), MediaBody(), PaneBody(), readPersisted() (+10 more)

### Community 28 - "CodeMirror Language Packages"
Cohesion: 0.06
Nodes (28): codemirror@^6.0.2, @codemirror/lang-css@^6.3.1, @codemirror/lang-html@^6.4.12, @codemirror/lang-javascript@^6.2.5, @codemirror/lang-json@^6.0.2, @codemirror/lang-markdown@^6.5.2, @codemirror/lang-python@^6.2.1, @codemirror/lang-sql@^6.10.0 (+20 more)

### Community 29 - "Chat Stream Reducer"
Cohesion: 0.09
Nodes (28): ChatMediaItem, CodeExecutionEntry, FileCardData, HtmlArtifact, Props, Props, Action, appendActivity() (+20 more)

### Community 30 - "Turn Cost and Spend"
Cohesion: 0.14
Nodes (27): SpendSummary(), TurnReceipt(), LiveTurnCost(), PopMenu(), PopMenuItem(), PopMenuProps, CostFigure(), SwitchRow() (+19 more)

### Community 31 - "Chat Header and Settings"
Cohesion: 0.15
Nodes (19): Org, ChatHeader(), ChatHeaderProps, ComposerMoreSheet(), ComposerMoreSheetProps, approvalBorderClass(), approvalSelectClass(), BORDER (+11 more)

### Community 32 - "PDF.js Viewer"
Cohesion: 0.09
Nodes (37): AppSession, AppSessionTab, RecentFile, recentsService, ViewState, ASSETS, describeError(), markHits() (+29 more)

### Community 33 - "Modal"
Cohesion: 0.13
Nodes (22): DocumentImportDialog(), IMPORT_FILE_TYPES, importable(), SolutionInsights(), SolutionInsightsProps, Tile(), focusables(), Modal() (+14 more)

### Community 34 - "Imagine.tsx"
Cohesion: 0.13
Nodes (26): GenerationBubble(), ImagineChat(), KIND_OPTIONS, KindChoice, Props, STARTER_ICON, STARTERS, IntentPreviewCard() (+18 more)

### Community 35 - "Remote Browser Preview"
Cohesion: 0.15
Nodes (16): BrowserPreview, browserService, BrowserStep, BrowserPicture(), Props, kept, LinkTabBody(), previewOnce() (+8 more)

### Community 36 - "Agent Tool Permissions"
Cohesion: 0.11
Nodes (28): ConnectorToolPicker(), MultiSelect(), Option, fieldMessages(), countToolPermissions(), pruneToolPermissions(), toggleToolPermission(), TOOL_PERMISSION_COPY (+20 more)

### Community 37 - "Solution Insights Library"
Cohesion: 0.17
Nodes (24): Card(), CardProps, LibraryEmptyState(), SolutionRow(), TeamDocuments(), attentionLabel(), AttentionReason, cleanTag() (+16 more)

### Community 38 - "Browser Tab and Chips"
Cohesion: 0.16
Nodes (19): BrowserView, ChatMessageMetadata, BrowserTabBody(), Picked, Props, shownIndex(), NeedsUserCard(), Props (+11 more)

### Community 39 - "Landing Page Content"
Cohesion: 0.11
Nodes (24): FeatureId, LANDING_FAQ, LANDING_FEATURES, LANDING_HERO, LANDING_STEPS, LANDING_TEMPLATES, LandingFaq, LandingFeature (+16 more)

### Community 40 - "Live Model E2E Tests"
Cohesion: 0.15
Nodes (23): appendLiveResult(), budgetBlock(), LIVE_ENABLED, LIVE_MODEL, writeResultsJson(), addOpenRouterKey(), ChatReply, createAgent() (+15 more)

### Community 41 - "TipTapEditor.tsx"
Cohesion: 0.17
Nodes (18): alignOf(), DocSpecInput, ImageMaps, inlineNodes(), itemNodes(), listItems(), MarkName, marksOf() (+10 more)

### Community 42 - "RunDetail.tsx"
Cohesion: 0.10
Nodes (21): CALLER_LABELS, errorText(), FILTER_LABELS, FILTERS, HistoryList(), LIVE_STATUSES, retryGoal(), RunFailure() (+13 more)

### Community 43 - "Insights Dashboard Charts"
Cohesion: 0.17
Nodes (25): ChartLegend(), RateTrend(), RunsDayBars(), SpendDayBars(), StatusDonut(), Swatch(), ToolShareBar(), Bar() (+17 more)

### Community 44 - "Documents.tsx"
Cohesion: 0.13
Nodes (24): NameDialog(), Props, FolderPickerModal(), ViewMode, NavPane(), isStorageFull(), canNarrow(), isSearchable() (+16 more)

### Community 45 - "OAuth Flow and Handoff"
Cohesion: 0.13
Nodes (24): APP_SCHEME, APP_STATE_PREFIX, AppReturnKind, AppReturnParams, appReturnUrl(), isAppState(), orphanConnectReturnUrl(), currentPath() (+16 more)

### Community 46 - "SEO Document Head"
Cohesion: 0.06
Nodes (42): Checks before you push, Common jobs, Engineering notes, Folders in `src/`, Frontend Beginner's Guide, Gotchas, How a page gets data (the pattern to copy), Libraries (+34 more)

### Community 47 - "chatRuns.ts"
Cohesion: 0.11
Nodes (26): abortChatRun(), ChatRun, emit(), finish(), getChatRun(), InternalRun, Listener, publish() (+18 more)

### Community 48 - "Hub Headers and Navigation"
Cohesion: 0.12
Nodes (26): react, Dashboard, dashboardsService, DashboardTile, HubHeaderProvider(), HubTabLinks(), HubTabs(), HeaderRow() (+18 more)

### Community 49 - "Credentials API and Balance"
Cohesion: 0.09
Nodes (33): handleApiError(), CreateCredentialData, Credential, CredentialBalance, CredentialField, CredentialFieldSchema, credentialsService, CredentialType (+25 more)

### Community 50 - "Evals.tsx"
Cohesion: 0.15
Nodes (26): EvalRun, GatedCalls, isDraft(), IntentList(), EmptyState(), CaseRow(), changedLines(), ChangedList() (+18 more)

### Community 51 - "lib/commands.ts"
Cohesion: 0.16
Nodes (18): commandsService, CommandPalette(), CommandPaletteProps, GROUP_LABELS, COMMANDS_QUERY_KEY, buildCommandPayload(), chipLabel(), CommandArgDef (+10 more)

### Community 52 - "Chat Welcome and Setup"
Cohesion: 0.13
Nodes (21): ChatWelcome(), ChatWelcomeProps, readSetupHidden(), SetupRow(), writeSetupHidden(), hasConnectedAccount(), hasLiveAgent(), SetupFacts (+13 more)

### Community 53 - "Turn Receipt Summary"
Cohesion: 0.08
Nodes (23): ToolTraceEntry, BROWSE_FILES, BROWSER, CHART, CODE, DELEGATE, fileNameOf(), IMAGE (+15 more)

### Community 54 - "App Frame and Error Boundary"
Cohesion: 0.16
Nodes (9): AppFrame(), SaveProvider(), ErrorBoundary, Props, State, ImagineGlobalTracker(), kindIcon(), useImagineOptional() (+1 more)

### Community 55 - "HITL Reminders and Events"
Cohesion: 0.22
Nodes (18): asText(), SocketMessage, useHITLReminders(), announceChatSessionUpdated(), CHAT_SESSION_UPDATED_EVENT, decideSurface(), IDENTITY_KEYS, isViewingTarget() (+10 more)

### Community 56 - "MCP Service API"
Cohesion: 0.09
Nodes (24): CardField, ConnectorKind, CreateMCPServerData, HeldTool, HeldToolsGroup, isRemoteServerType(), MCPServerType, MCPTool (+16 more)

### Community 57 - "Button"
Cohesion: 0.14
Nodes (28): CapturedBy, DraftOutcome, ReviewKind, Solution, SolutionClaim, SolutionInsights, SolutionList, SolutionListOptions (+20 more)

### Community 58 - "Chat History Sidebar"
Cohesion: 0.15
Nodes (18): ChatHistorySidebar(), ChatHistorySidebarProps, Group, GROUP_LABELS, groupOf(), isPhone(), addDays(), DAY_ORDER (+10 more)

### Community 59 - "App TypeScript Config"
Cohesion: 0.08
Nodes (24): compilerOptions, allowImportingTsExtensions, baseUrl, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+16 more)

### Community 60 - "vitest"
Cohesion: 0.16
Nodes (9): msw, @testing-library/react, vitest, refreshUser, resendVerification, queue, handlers, THEME (+1 more)

### Community 61 - "Auth State and Google Sign-in"
Cohesion: 0.16
Nodes (23): Alert(), Tone, IconTile(), Tone, TONES, GOOGLE_CLIENT_ID, GOOGLE_OAUTH_ORIGINS, googleAuthAvailable() (+15 more)

### Community 62 - "client.ts"
Cohesion: 0.14
Nodes (16): axios, attachOnce(), API_URL, apiClient, ApiError, endSession(), failedQueue, isAuthFailure() (+8 more)

### Community 63 - "Imagine API and Styles"
Cohesion: 0.10
Nodes (29): EMPTY_CAPABILITIES, findModel(), Generation, GenerationRequest, GenerationStatus, hasModels(), imagineApi, isInFlight() (+21 more)

### Community 64 - "Markdown Message Rendering"
Cohesion: 0.11
Nodes (24): AnchorProps, CARD_STYLES, Citation(), CodeBlock(), CodeProps, ElementProps, FilePathLink(), hostnameOf() (+16 more)

### Community 65 - "FileCards.tsx"
Cohesion: 0.18
Nodes (13): CodeView(), HighlightFn, loadHighlighter(), Props, useHighlighter(), ACTION_LABEL, diffText(), FileCard() (+5 more)

### Community 66 - "File Explorer Items View"
Cohesion: 0.19
Nodes (22): DocumentAuthor, AuthorTag(), DetailsView(), ItemIcon(), ItemShell(), ItemsView(), MoreButton(), NameCell() (+14 more)

### Community 67 - "evals.ts"
Cohesion: 0.11
Nodes (18): DRAFT_TAG, EvalIntent, EvalResult, EvalReview, EvalSuite, GeneratedWorld, GraderCatalogEntry, GraderSpec (+10 more)

### Community 68 - "Data Extraction Panel"
Cohesion: 0.10
Nodes (27): lucide-react, ExtractedRow, ExtractionSchema, extractionService, FieldType, RowStatus, SchemaField, Mission (+19 more)

### Community 69 - "Settings.tsx"
Cohesion: 0.13
Nodes (19): AccountData(), detail(), ChangeEmail(), detail(), detail(), SignOutEverywhere(), deleteAccount, exportAccount (+11 more)

### Community 70 - "Theme and Accent Sync"
Cohesion: 0.13
Nodes (21): App(), ACCENTS, hasLocal(), isAccent(), THEMES, ThemeSync(), AssistantProvider(), mount() (+13 more)

### Community 71 - "E2E Session Helpers"
Cohesion: 0.15
Nodes (13): Account, API, apiAs(), BYPASS_HEADERS, PASSWORD, registerAccount(), signIn(), sleep() (+5 more)

### Community 72 - "Vite and Vitest Config"
Cohesion: 0.10
Nodes (12): @vitejs/plugin-react@^6.1.1, @vitejs/plugin-react, entry, result, root, alternatives, app, frontendRoot (+4 more)

### Community 73 - "paneState.ts"
Cohesion: 0.15
Nodes (12): status, BrowserChip(), isFileTab(), PaneContext, PaneContextValue, parse(), views, cache (+4 more)

### Community 74 - "Connection Status and Setup"
Cohesion: 0.20
Nodes (12): MCPServer, MCPServerModalProps, anyConnected(), ConnectionStatus, connectionStatus(), credentialStatus(), missingCredentialTypes(), GOOGLE (+4 more)

### Community 75 - "Organizations and Invites"
Cohesion: 0.16
Nodes (20): CaptureMode, CURATOR_ROLES, InviteList, MANAGER_ROLES, MyInvite, OrgInvite, OrgMember, OrgRole (+12 more)

### Community 76 - "AuthContext.tsx"
Cohesion: 0.13
Nodes (17): setUnauthorizedCallback(), AuthProvider(), AuthContext, abortAllChatRuns, renderAuth(), { getProfile }, renderProvider(), user (+9 more)

### Community 77 - "OfficeEditors.tsx"
Cohesion: 0.16
Nodes (19): DECK, DECK_THEMES, deckDraft(), DraftBody, NEW_SLIDES, Presenter(), ReadOnlyNotice(), SlideFields() (+11 more)

### Community 78 - "Media Preview and Get Started"
Cohesion: 0.19
Nodes (14): canOpenInPane(), MediaPreview(), MediaPreviewProps, AuthenticatedMediaPreview(), Props, LinkPreviewButton(), ServerPreviewButton(), useBrowserAvailable() (+6 more)

### Community 79 - "apiErrorMessage"
Cohesion: 0.17
Nodes (22): AppEditor(), LatexEditor, TipTapEditor, EditorError(), EditorLoading(), BOARD, Chrome(), COLORS (+14 more)

### Community 80 - "Apps.tsx"
Cohesion: 0.13
Nodes (23): PropertiesDialog(), statusLabel(), StorageMeter(), FileIcon(), useRecentFiles(), searchApps(), CODE, fileIcon() (+15 more)

### Community 81 - "chat.ts"
Cohesion: 0.20
Nodes (16): ChatContext, CacheBreakdown(), CacheSection(), ChatContextPanel(), ChatContextPanelProps, Empty(), HISTORY_MODE, Labelled() (+8 more)

### Community 82 - "origins.ts"
Cohesion: 0.23
Nodes (13): errorText(), ShareAgentDialog(), ShareForm(), VISIBILITY_COPY, VISIBILITY_ORDER, API_ORIGIN, configuredApi, configuredSite (+5 more)

### Community 83 - "NeedsYou.tsx"
Cohesion: 0.17
Nodes (17): hitlOption(), ACTIONS, NeedsYou(), timeAgo(), timeLeft(), typeConfig, waitedFor(), QuestionCard() (+9 more)

### Community 84 - "auth.ts"
Cohesion: 0.11
Nodes (16): AuthResponse, authService, BackendProfileResponse, LoginCredentials, OTPVerifyResponse, ProfileUpdatePayload, RegisterData, RegisterResponse (+8 more)

### Community 85 - "Node TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, moduleResolution, noEmit (+11 more)

### Community 86 - "Agents.tsx"
Cohesion: 0.20
Nodes (14): RunAgentDialog(), RunAgentDialogProps, AgentCard(), Agents(), autonomyStyle, CategoryGroup, EmptyStateView(), grants() (+6 more)

### Community 87 - "LatexEditor.tsx"
Cohesion: 0.14
Nodes (47): CodeMirrorApi, Divider(), SplitView, Toolbar(), ToolButton(), ToolMenu(), ToolMenuItem, ViewSwitch() (+39 more)

### Community 88 - "Command Result Cards"
Cohesion: 0.29
Nodes (17): AgentRunCard(), CommandCard(), CommandCardData, CommandCardProps, ConfirmButtons(), CostCard(), FindingsCard(), GoalConfirmCard() (+9 more)

### Community 89 - "Template Packs"
Cohesion: 0.20
Nodes (16): isUnavailable(), PackAvailability, packAvailability(), PackMemberAvailability, autonomyStyle, FILTERS, GRANT_COPY, granted() (+8 more)

### Community 90 - "ChartArtifact.tsx"
Cohesion: 0.25
Nodes (13): ChartPoint, ChartSeries, bandCentre(), bandStart(), BarMarks(), ChartArtifact(), LineMarks(), PAD (+5 more)

### Community 91 - "Markdown Math and Citations"
Cohesion: 0.14
Nodes (11): loadMath(), MathPipeline, useMarkdownMath(), CitationOptions, citationUrlTransform(), citedIndices(), OPAQUE_NODES, remarkCitations() (+3 more)

### Community 92 - "explorer.ts"
Cohesion: 0.15
Nodes (13): Folder, FolderDetail, Props, Props, TreeNode(), collator, Location, modifiedOf() (+5 more)

### Community 93 - "OfficePreview.tsx"
Cohesion: 0.23
Nodes (18): BulletList(), Colors, Content(), cq(), deckColors(), DeckPreview(), DeckSlide(), DocumentPreview() (+10 more)

### Community 94 - "navigation.ts"
Cohesion: 0.12
Nodes (15): ACTIVITY, AGENTS, ASK, CONNECT, LIBRARY, moreNavItems, NavGroup, NavItem (+7 more)

### Community 95 - "Live Test Budget"
Cohesion: 0.21
Nodes (13): BUDGET_FILE, BUDGET_USD, BudgetFile, here, initLiveRun(), LiveResult, readBudgetFile(), readOpenRouterUsage() (+5 more)

### Community 96 - "Orchestrator Limits"
Cohesion: 0.33
Nodes (14): LimitRow(), OrchestratorTab(), clamp(), DEFAULT_LIMITS, describeDuration(), isDefault(), limitsFromProfile(), OrchestratorLimits (+6 more)

### Community 97 - "Voice Input"
Cohesion: 0.24
Nodes (13): Props, RecordingTimer(), VoiceInputButton(), Options, useVoiceInput(), voiceInputSupported(), VoiceState, appendTranscript() (+5 more)

### Community 98 - "Agent Templates API"
Cohesion: 0.12
Nodes (19): AgentInput, AgentRunStarted, GrantCapability, paged(), AgentTemplate, InstalledTool, InstallResult, PublicAgent (+11 more)

### Community 99 - "Imagine Agent API"
Cohesion: 0.24
Nodes (12): imagineAgent, ImagineChatResponse, ImagineConversation, ImagineGeneration, ImagineIntent, ImagineMessage, Props, Props (+4 more)

### Community 100 - "ArgumentsEditor.tsx"
Cohesion: 0.25
Nodes (13): ArgumentsEditor(), ArgumentsEditorProps, FieldInput(), inputClass, ArgumentField, changedKeys(), FieldKind, fromFields() (+5 more)

### Community 101 - "followTurn.ts"
Cohesion: 0.17
Nodes (12): SseEvent, clearOnAccepted(), Send, followTurn(), FollowTurnOptions, isAbort(), isRefusal(), MAX_FAILED_RECONNECTS (+4 more)

### Community 102 - "Plan Stream Reducer"
Cohesion: 0.28
Nodes (11): Action, reducer(), usePlanStream(), arr(), EMPTY_PLAN, num(), planFromOutput(), PlanStreamEvent (+3 more)

### Community 103 - "Agent Builder Advanced Fields"
Cohesion: 0.17
Nodes (12): BUILDER_VIEW_KEY, BuilderView, changedAdvancedFields(), ESSENTIAL, ESSENTIAL_FIELDS, isEssentialField(), NOT_SHOWN, NOT_SHOWN_SET (+4 more)

### Community 104 - "Published Page Rendering"
Cohesion: 0.24
Nodes (13): isLatexFile(), htmlDocument(), KINDS, PAGE_HTML_CSP, ReportPart, splitReport(), describePage(), FilePage() (+5 more)

### Community 105 - "documents.ts"
Cohesion: 0.09
Nodes (21): ArchiveEntry, ArchiveListing, Breadcrumb, DocumentChunk, DocumentListPage, DocumentMatchKind, DocumentVersion, FolderListPage (+13 more)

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

### Community 110 - "MemoryTab.tsx"
Cohesion: 0.27
Nodes (9): MemoryList, memoryService, UserMemory, MemoryTab(), groupMemories(), isHidden(), MEMORY_CATEGORY_LABELS, MEMORY_CATEGORY_ORDER (+1 more)

### Community 111 - "nodeService.ts"
Cohesion: 0.11
Nodes (19): AIModel, AIProvider, CatalogueMeta, FallbackModel, NodeCategory, nodeService, RefreshSummary, AssistantContext (+11 more)

### Community 112 - "File Preview Auto-Open"
Cohesion: 0.18
Nodes (14): The side pane (`components/pane/`), useFilePreview(), usePane(), AutoOpenFiles(), clamp(), HtmlArtifact(), AUTO_OPEN_MIN_WIDTH, AutoOpenInput (+6 more)

### Community 113 - "Runs.tsx"
Cohesion: 0.12
Nodes (28): activityService, FileActivityItem, RecentItem, triggersService, when(), FileActivity(), Icon(), sub() (+20 more)

### Community 114 - "Chat Draft Persistence"
Cohesion: 0.26
Nodes (8): CHAT_DRAFT_MAX_CHARS, chatDraftKey(), clearChatDraft(), defaultStore(), DraftStore, readChatDraft(), useChatDraft(), writeChatDraft()

### Community 115 - "Frontend Structure Guide"
Cohesion: 0.25
Nodes (7): 5. The side pane is shared, in `components/pane/` (2026-11-17), 6. Rules two screens need live in `lib/` (2026-11-19), How the frontend is organised, How to add a new feature, Practices this app already followed, Still to do, The short version

### Community 116 - "agents.ts"
Cohesion: 0.42
Nodes (6): agentsService, RevisionEntry(), summariseValue(), useRestoreRevision(), RevisionHistory(), AgentHistory()

### Community 117 - "ChatSession"
Cohesion: 0.15
Nodes (11): ChatMessage, ChatSession, CostSource, ChatSettingsDialog(), ChatSettingsDialogProps, SettingsTab, TABS, answer (+3 more)

### Community 118 - "ToolApprovalCard.tsx"
Cohesion: 0.20
Nodes (14): emailCall, ApplyOption, ApprovalDetail, ApprovalMatch, ApprovalScope, askerOf(), isWorkerRequest(), RECIPIENT_KEYS (+6 more)

### Community 119 - "VFS Path Resolution"
Cohesion: 0.24
Nodes (11): DOCS, FOLDERS, listDocs, listFolders, documentsHrefFor(), findDocument(), linkablePath(), LINKED_ROOTS (+3 more)

### Community 120 - "Univer Spreadsheet Editor"
Cohesion: 0.27
Nodes (7): @univerjs/preset-sheets-core@^1.0.2, @univerjs/preset-sheets-core, normalise(), Props, stable(), UniverSheet(), UniverSheetHandle

### Community 121 - "agentConfig.ts"
Cohesion: 0.14
Nodes (15): templatesService, GRANT_COPY, REQUIREMENT_NOUN, AgentStatus, Autonomy, CONNECTOR_MODE_COPY, ConnectorChoice, ConnectorMode (+7 more)

### Community 122 - "Decision Model Picker"
Cohesion: 0.19
Nodes (12): DecisionModel, decisionModelLabel(), DecisionModelListing, DecisionProvider, decisionsService, formatPrice(), base, DecisionModelPicker() (+4 more)

### Community 123 - "Skills Page"
Cohesion: 0.24
Nodes (9): Skill, SkillInput, SkillSearchPage, skillsService, SkillTab, CATEGORIES, EditorMode, MODES (+1 more)

### Community 124 - "chat.ts"
Cohesion: 0.14
Nodes (12): ApprovalDetailFields, CacheSummary, ChatRunState, chatService, ChatSource, CostPart, GuestFreeModel, GuestModelsResponse (+4 more)

### Community 125 - "Tools.tsx"
Cohesion: 0.07
Nodes (47): ApiAuth, ApiConnection, CredentialNeed, CustomToolKind, DataConnection, datasourcesService, SharedTool, ShareVisibility (+39 more)

### Community 126 - "E2E Bug Reporter"
Cohesion: 0.29
Nodes (6): attachmentsOf(), BugEntry, BugsReporter, openWorkRef(), stepsOf(), videoName()

### Community 127 - "ModelPicker.tsx"
Cohesion: 0.36
Nodes (8): Capabilities, MediaKind, capabilitySummary(), Props, ModelRail(), Props, shortName(), tagline()

### Community 128 - "documentSearch.ts"
Cohesion: 0.19
Nodes (11): DocumentSearchHit, DocumentSearchResult, FolderSearchHit, docItem(), folderItem(), MIN_SEARCH_CHARS, resultSections(), SEARCH_DEBOUNCE_MS (+3 more)

### Community 129 - "useEffortSelection.ts"
Cohesion: 0.36
Nodes (8): Props, DEFAULT_EFFORT, EFFORT_HINTS, EFFORT_LABELS, EFFORT_LADDER, effortLevelsFor(), nearestEffort(), useEffortSelection()

### Community 130 - "Streaming Markdown Healing"
Cohesion: 0.42
Nodes (7): closeEmphasis(), healCodeSpan(), healLink(), healStreamingTail(), isWordChar(), lastBlockStart(), maskCode()

### Community 131 - "Frontend Test Docs"
Cohesion: 0.22
Nodes (8): Against production (free specs only), E2E: free and live specs, Environment variables, Frontend Tests, One-time install, Run, Running the free specs, Running the live specs

### Community 132 - "TriggerModal.tsx"
Cohesion: 0.38
Nodes (8): emptyDraft(), draftOf(), TriggerModal(), webhookDraftOf(), emptyWebhookDraft(), WebhookDraft, Field(), WebhookEditor()

### Community 133 - "Button"
Cohesion: 0.08
Nodes (31): components, $defs, operations, paths, webhooks, CLONE_REQUEST_TIMEOUT_MS, CodeProject, CodeProjectCreate (+23 more)

### Community 134 - "Vite Build Config"
Cohesion: 0.25
Nodes (5): @rolldown/plugin-babel@^0.2.4, vite@^8.3.0, @rolldown/plugin-babel, vite, PDFJS_ASSET_DIRS

### Community 135 - "RunDetail.tsx"
Cohesion: 0.27
Nodes (12): logsService, ms(), StatusIcon(), OrchestratorBanner(), RunActions(), RunChanges(), RunCostSummary(), RunDetail() (+4 more)

### Community 136 - "StyleGallery.tsx"
Cohesion: 0.36
Nodes (6): Props, StyleGallery(), IMAGE_STYLES, StylePreset, stylesFor(), VIDEO_STYLES

### Community 137 - "HITL Orchestrator API"
Cohesion: 0.20
Nodes (11): HITLDetail, HITLOption, HITLRequest, HITLRespondOutcome, HITLResponse, orchestratorService, listeners, setHitlSocketLive() (+3 more)

### Community 138 - "Tab Title Progress"
Cohesion: 0.36
Nodes (5): idle, Input, progressTitle(), TitleProgressState, useTitleProgress()

### Community 139 - "Unique Heading IDs"
Cohesion: 0.32
Nodes (7): HastNode, HastProperty, ID_ATTRIBUTES, rehypeUniqueIds(), scoped(), UniqueIdsOptions, visit()

### Community 140 - "Tailwind Theme Config"
Cohesion: 0.25
Nodes (6): amber, green, human, neutral, red, violet

### Community 141 - "PlanPanel.tsx"
Cohesion: 0.27
Nodes (13): ElapsedTime(), initialsOf(), PanelBody(), PanelHeader(), PLAN_RAIL_WIDTH, PlanPanel(), Props, stateOf() (+5 more)

### Community 142 - "markdownMath.ts"
Cohesion: 0.46
Nodes (6): codeSpanEnd(), escapeCurrencyLine(), inlineMathCloser(), looksLikeMath(), normalizeLine(), normalizeMathDelimiters()

### Community 143 - "Context Menu"
Cohesion: 0.43
Nodes (6): ContextMenu(), MenuEntry, MenuItem, MenuList(), Props, Row()

### Community 144 - "PendingSends.tsx"
Cohesion: 0.23
Nodes (9): HoldStatus, clock(), describe(), left(), PendingSendItem, PendingSends(), PendingSendsProps, SETTLED_VISIBLE_MS (+1 more)

### Community 145 - "ResultCard.tsx"
Cohesion: 0.28
Nodes (10): sonner, Lightbox(), LightboxItem, LightboxProps, aspectStyle(), ResultCard(), DEFAULT_EXTENSION, downloadFile() (+2 more)

### Community 146 - "bits.tsx"
Cohesion: 0.24
Nodes (9): dotColour, statusConfig, StatusDot(), StatusPill(), statusTitle(), until(), ScheduledSection(), UpcomingRow() (+1 more)

### Community 147 - "csv.ts"
Cohesion: 0.36
Nodes (6): RFC-4180, CSV_PREVIEW_ROWS, CsvTable, detectDelimiter(), parseCsv(), splitRows()

### Community 148 - "DraftCases.tsx"
Cohesion: 0.39
Nodes (7): GeneratedCases, category(), CATEGORY_LABELS, DraftCases(), DraftFacts(), DraftInputs(), errorText()

### Community 149 - "UsageTable.tsx"
Cohesion: 0.57
Nodes (7): Cost(), count(), dollars(), FailedCell(), rupees(), SOURCE_NOTE, UsageTable()

### Community 150 - "utils.ts"
Cohesion: 0.33
Nodes (4): SendButtonProps, SendButtonSize, SIZES, generateUniqueNodeLabel()

### Community 151 - "KnowledgeBaseSharing.tsx"
Cohesion: 0.18
Nodes (13): KnowledgeBaseBackend, KnowledgeBaseListPage, KnowledgeBaseRow, KnowledgeBaseSharingPatch, knowledgeBasesService, CutNotice(), KEY, KnowledgeBaseSharing() (+5 more)

### Community 152 - "Agents Walkthrough Spec"
Cohesion: 0.67
Nodes (3): AGENTS, beat(), pan()

### Community 153 - "AgentScorecard.tsx"
Cohesion: 0.33
Nodes (6): evalsService, AgentScorecard(), pct(), Scorecard, ScorePoint, SuiteScore

### Community 159 - "WorldCard.tsx"
Cohesion: 0.52
Nodes (6): EvalWorld, errorText(), fixtureSummary(), GenerateForm(), WorldCard(), WorldFacts()

### Community 160 - "What changed (2026-11-16)"
Cohesion: 0.33
Nodes (6): 2. Shared renderers moved to `components/content/`, 3. Each feature has a front door, and ESLint guards it, 4. `@/` imports instead of `../../../`, 5. The landing page is a feature folder (2026-11-27), The Code page is a feature folder (2026-12-22), What changed (2026-11-16)

### Community 161 - "remarkCodeFence.ts"
Cohesion: 0.60
Nodes (4): CodeNode, remarkCodeFence(), safeTag(), tag()

## Knowledge Gaps
- **1 isolated node(s):** `RFC-4180`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 978 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `react` connect `Hub Headers and Navigation` to `commandMenu.ts`, `Chat Page Core`, `ShareDialog.tsx`, `LaTeX Preview Rendering`, `useAuth`, `Runtime Dependencies`, `App Routing`, `Change Sets and Undo`, `LiveList.tsx`, `Chat Message Rendering`, `Schedule Editor`, `@tanstack/react-query`, `NotificationsPanel.tsx`, `TipTapEditor.tsx`, `Messaging and Held Sends`, `Keyboard Shortcuts`, `Side Pane Tabs`, `Plan View Dock`, `File Preview Viewers`, `SolutionForm.tsx`, `Connector Catalogue UI`, `Shared UI Controls`, `SidePane.tsx`, `CodeMirror Language Packages`, `Chat Stream Reducer`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Modal`, `Imagine.tsx`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `RunDetail.tsx`, `Insights Dashboard Charts`, `Documents.tsx`, `OAuth Flow and Handoff`, `SEO Document Head`, `chatRuns.ts`, `Credentials API and Balance`, `Evals.tsx`, `lib/commands.ts`, `Chat Welcome and Setup`, `App Frame and Error Boundary`, `HITL Reminders and Events`, `MCP Service API`, `Button`, `Chat History Sidebar`, `vitest`, `Auth State and Google Sign-in`, `Imagine API and Styles`, `Markdown Message Rendering`, `FileCards.tsx`, `File Explorer Items View`, `Data Extraction Panel`, `Settings.tsx`, `Theme and Accent Sync`, `paneState.ts`, `Organizations and Invites`, `AuthContext.tsx`, `OfficeEditors.tsx`, `Media Preview and Get Started`, `apiErrorMessage`, `Apps.tsx`, `chat.ts`, `origins.ts`, `NeedsYou.tsx`, `auth.ts`, `Agents.tsx`, `LatexEditor.tsx`, `Command Result Cards`, `Template Packs`, `ChartArtifact.tsx`, `Markdown Math and Citations`, `explorer.ts`, `OfficePreview.tsx`, `Orchestrator Limits`, `Voice Input`, `Imagine Agent API`, `ArgumentsEditor.tsx`, `Plan Stream Reducer`, `Published Page Rendering`, `documents.ts`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `Media Generation Controls`, `MemoryTab.tsx`, `nodeService.ts`, `File Preview Auto-Open`, `Runs.tsx`, `Chat Draft Persistence`, `agents.ts`, `ChatSession`, `ToolApprovalCard.tsx`, `Univer Spreadsheet Editor`, `agentConfig.ts`, `Decision Model Picker`, `Skills Page`, `chat.ts`, `Tools.tsx`, `ModelPicker.tsx`, `useEffortSelection.ts`, `TriggerModal.tsx`, `Button`, `RunDetail.tsx`, `HITL Orchestrator API`, `Tab Title Progress`, `PlanPanel.tsx`, `Context Menu`, `PendingSends.tsx`, `ResultCard.tsx`, `bits.tsx`, `DraftCases.tsx`, `KnowledgeBaseSharing.tsx`, `WorldCard.tsx`?**
  _High betweenness centrality (0.206) - this node is a cross-community bridge._
- **What connects `RFC-4180` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `commandMenu.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.07782898105478751 - nodes in this community are weakly interconnected._
- **Why does `lucide-react` connect `Data Extraction Panel` to `Chat Page Core`, `ShareDialog.tsx`, `LaTeX Preview Rendering`, `useAuth`, `Runtime Dependencies`, `App Routing`, `Change Sets and Undo`, `LiveList.tsx`, `Chat Message Rendering`, `Schedule Editor`, `@tanstack/react-query`, `NotificationsPanel.tsx`, `TipTapEditor.tsx`, `Side Pane Tabs`, `Plan View Dock`, `File Preview Viewers`, `SolutionForm.tsx`, `Connector Catalogue UI`, `Shared UI Controls`, `SidePane.tsx`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Modal`, `Imagine.tsx`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `RunDetail.tsx`, `Insights Dashboard Charts`, `Documents.tsx`, `OAuth Flow and Handoff`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals.tsx`, `lib/commands.ts`, `Chat Welcome and Setup`, `App Frame and Error Boundary`, `MCP Service API`, `Button`, `Chat History Sidebar`, `Auth State and Google Sign-in`, `Markdown Message Rendering`, `FileCards.tsx`, `File Explorer Items View`, `evals.ts`, `Settings.tsx`, `paneState.ts`, `Organizations and Invites`, `OfficeEditors.tsx`, `Media Preview and Get Started`, `apiErrorMessage`, `Apps.tsx`, `chat.ts`, `origins.ts`, `NeedsYou.tsx`, `auth.ts`, `Agents.tsx`, `LatexEditor.tsx`, `Command Result Cards`, `Template Packs`, `ChartArtifact.tsx`, `explorer.ts`, `OfficePreview.tsx`, `navigation.ts`, `Orchestrator Limits`, `Voice Input`, `Imagine Agent API`, `Published Page Rendering`, `documents.ts`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `Media Generation Controls`, `MemoryTab.tsx`, `File Preview Auto-Open`, `Runs.tsx`, `agents.ts`, `ChatSession`, `ToolApprovalCard.tsx`, `agentConfig.ts`, `Decision Model Picker`, `Skills Page`, `Tools.tsx`, `ModelPicker.tsx`, `TriggerModal.tsx`, `Button`, `RunDetail.tsx`, `PlanPanel.tsx`, `Context Menu`, `PendingSends.tsx`, `ResultCard.tsx`, `bits.tsx`, `DraftCases.tsx`, `UsageTable.tsx`, `utils.ts`, `KnowledgeBaseSharing.tsx`, `WorldCard.tsx`?**
  _High betweenness centrality (0.129) - this node is a cross-community bridge._
- **Should `Chat Page Core` be split into smaller, more focused modules?**
  _Cohesion score 0.0851063829787234 - nodes in this community are weakly interconnected._
- **Why does `cn()` connect `File Explorer Items View` to `commandMenu.ts`, `Chat Page Core`, `ShareDialog.tsx`, `LaTeX Preview Rendering`, `useAuth`, `Change Sets and Undo`, `LiveList.tsx`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `@tanstack/react-query`, `NotificationsPanel.tsx`, `Side Pane Tabs`, `File Preview Viewers`, `SolutionForm.tsx`, `Connector Catalogue UI`, `Shared UI Controls`, `SidePane.tsx`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Modal`, `Imagine.tsx`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `RunDetail.tsx`, `Documents.tsx`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals.tsx`, `lib/commands.ts`, `Chat Welcome and Setup`, `MCP Service API`, `Button`, `Chat History Sidebar`, `Auth State and Google Sign-in`, `Markdown Message Rendering`, `FileCards.tsx`, `Data Extraction Panel`, `Settings.tsx`, `OfficeEditors.tsx`, `Media Preview and Get Started`, `apiErrorMessage`, `Apps.tsx`, `chat.ts`, `origins.ts`, `NeedsYou.tsx`, `Agents.tsx`, `LatexEditor.tsx`, `Command Result Cards`, `Template Packs`, `explorer.ts`, `OfficePreview.tsx`, `Orchestrator Limits`, `Imagine Agent API`, `ArgumentsEditor.tsx`, `documents.ts`, `Media Generation Controls`, `Runs.tsx`, `ChatSession`, `ToolApprovalCard.tsx`, `Decision Model Picker`, `Skills Page`, `Tools.tsx`, `ModelPicker.tsx`, `useEffortSelection.ts`, `Button`, `RunDetail.tsx`, `StyleGallery.tsx`, `Context Menu`, `PendingSends.tsx`, `ResultCard.tsx`, `bits.tsx`, `DraftCases.tsx`, `utils.ts`, `KnowledgeBaseSharing.tsx`, `WorldCard.tsx`?**
  _High betweenness centrality (0.118) - this node is a cross-community bridge._
- **Should `LaTeX Preview Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.0625 - nodes in this community are weakly interconnected._