# Graph Report - better-n8n-frontend  (2026-12-12)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 3657 nodes · 10957 edges · 159 communities (151 shown, 8 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 52 edges (avg confidence: 0.87)
- Token cost: 129,870 input · 2,077 output

## Graph Freshness
- Built from commit: `94a989e8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Auth Context and Logout
- Chat Page Core
- File Editor App Shell
- Editor Chrome Components
- LaTeX Preview Rendering
- Layout and Spend Navigation
- Runtime Dependencies
- Documents and Folders API
- App Routing
- Change Sets and Undo
- Activity Feed
- Office File Previews
- Chat Message Rendering
- Schedule Editor
- Recent Files and App Tabs
- ESLint and Dev Tooling
- Notifications
- Auth API Client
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
- Imagine Result Components
- Remote Browser Preview
- Agent Tool Permissions
- Solution Insights Library
- Browser Tab and Chips
- Landing Page Content
- Live Model E2E Tests
- Frontend Beginner Guide
- Run History and Controls
- Insights Dashboard Charts
- File Properties and Storage
- OAuth Flow and Handoff
- SEO Document Head
- Core UI Primitives
- Hub Headers and Navigation
- Credentials API and Balance
- Evals Page
- Missions and Schedules
- Chat Welcome and Setup
- Turn Receipt Summary
- App Frame and Error Boundary
- HITL Reminders and Events
- MCP Service API
- Solution Form
- Chat History Sidebar
- App TypeScript Config
- Vitest Unit Tests
- Auth State and Google Sign-in
- Slash Command Palette
- Imagine API and Styles
- Markdown Message Rendering
- Code View and File Cards
- File Explorer Items View
- Explorer Navigation Tree
- Data Extraction Panel
- Spreadsheet Editor
- Theme and Accent Sync
- E2E Session Helpers
- Vite and Vitest Config
- Credential Modal and Channels
- Connection Status and Setup
- Organizations and Invites
- Page Publishing and Sharing
- Slide Deck Editor
- Media Preview and Get Started
- TipTap Doc Spec
- Chat API Types
- Chat Context Panel
- Evals API
- Needs-You HITL Cards
- Model Selection and TTS
- Node TypeScript Config
- Agents List and Sharing
- App Editors
- Command Result Cards
- Template Packs
- Agent Config and Public Agent
- Markdown Math and Citations
- Chart Artifacts
- Imagine Chat UI
- Tool Library Page
- Live Test Budget
- Orchestrator Limits
- Voice Input
- Agent Templates API
- Imagine Agent API
- Tool Arguments Editor
- Tool Approval Card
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
- Plan Side Panel
- Chat Draft Persistence
- Frontend Structure Guide
- Agent Revision History
- Run Detail View
- Turn Stream Reconnect
- VFS Path Resolution
- Univer Spreadsheet Editor
- Data Sources API
- Decision Model Picker
- Skills Page
- Solution Draft Presence
- Tools Catalogue API
- E2E Bug Reporter
- Media Model Picker
- Connector Card Fields Form
- Count-Up Animation Hook
- Streaming Markdown Healing
- Frontend Test Docs
- CSV Parsing Preview
- Markdown Math Rendering
- Vite Build Config
- Sandboxed HTML Artifact
- Eval Draft Cases
- HITL Orchestrator API
- Tab Title Progress
- Unique Heading IDs
- Tailwind Theme Config
- Agent Eval Scorecard
- Eval World Card
- Context Menu
- Source Citation Markers
- App Entry Point
- Generated API Types
- Account Data Export
- Assistant Context
- Code Fence Plugin
- Legal Pages
- ANSI Stripping
- Agents Walkthrough Spec
- Chat Model Selection Tests
- Landing Page Spec
- TypeScript Project Config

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

## Communities (159 total, 8 thin omitted)

### Community 0 - "Auth Context and Logout"
Cohesion: 0.05
Nodes (65): ChatSessionSummary, setUnauthorizedCallback(), CommandMenu(), optionId(), AuthProvider(), AuthContext, abortAllChatRuns, renderAuth() (+57 more)

### Community 1 - "Chat Page Core"
Cohesion: 0.05
Nodes (60): 1. Chat is now a feature folder, chatService, SseEvent, AIChat(), EffortPicker(), GuestBanner(), UNLOCKS, argText() (+52 more)

### Community 2 - "File Editor App Shell"
Cohesion: 0.09
Nodes (50): react, @tanstack/react-query, Document, documentsService, AppBar(), Props, Props, useFullscreen() (+42 more)

### Community 3 - "Editor Chrome Components"
Cohesion: 0.12
Nodes (58): CodeMirrorApi, Divider(), EditorError(), EditorLoading(), SaveStatus(), SplitView, StaleBanner(), Toolbar() (+50 more)

### Community 4 - "LaTeX Preview Rendering"
Cohesion: 0.06
Nodes (60): Blocks(), HEADING_CLASS, ImageNote(), Inlines(), LatexPreview(), Props, RENDERED, STYLE_CLASS (+52 more)

### Community 5 - "Layout and Spend Navigation"
Cohesion: 0.07
Nodes (42): monthSpendLabel(), spendService, SpendSummary, Layout(), MobileBottomNav(), MobileTopBar(), MOBILE_QUERY, SEARCH_SHORTCUT (+34 more)

### Community 6 - "Runtime Dependencies"
Cohesion: 0.05
Nodes (52): dependencies, autoprefixer@^10.4.23, clsx@^2.1.1, highlight.js@^11.12.0, lucide-react@^0.562.0, pdfjs-dist@^6.3.289, postcss@^8.5.6, react@~19.2.8 (+44 more)

### Community 7 - "Documents and Folders API"
Cohesion: 0.07
Nodes (48): ChangeSetSummary, ArchiveEntry, Breadcrumb, DocumentChunk, DocumentListPage, DocumentMatchKind, DocumentVersion, FolderDetail (+40 more)

### Community 8 - "App Routing"
Cohesion: 0.09
Nodes (46): AgentBuilder, AgentCreateWizard, AgentHistory, Agents, AIChat, App(), AppContent(), AppFrame (+38 more)

### Community 9 - "Change Sets and Undo"
Cohesion: 0.09
Nodes (36): axios@^1.20.0, axios, ChangeOutcome, ChangeRow, ChangeSetDetail, ChangeSetNode, ChangeTargetType, getChangeSet() (+28 more)

### Community 10 - "Activity Feed"
Cohesion: 0.09
Nodes (34): activityService, FileActivityItem, FileActivityKind, LiveItem, LiveKind, RecentItem, dotColour, elapsed() (+26 more)

### Community 11 - "Office File Previews"
Cohesion: 0.09
Nodes (42): WorkbookGrid, pickDeck(), Presenter(), BulletList(), Colors, Content(), cq(), deckColors() (+34 more)

### Community 12 - "Chat Message Rendering"
Cohesion: 0.09
Nodes (33): SolutionUsed, DraftAction, SolutionDraftCard(), AgentBadge(), AssistantHeader(), ChatMessageItem(), ChatMessageItemProps, CONFIRM_LABEL (+25 more)

### Community 13 - "Schedule Editor"
Cohesion: 0.11
Nodes (35): OverlapPolicy, emptyDraft(), ScheduleDraft, Field(), fromLocalInput(), OVERLAP_COPY, REPEAT_ORDER, ScheduleEditor() (+27 more)

### Community 14 - "Recent Files and App Tabs"
Cohesion: 0.09
Nodes (28): AppSession, AppSessionTab, RecentFile, recentsService, FileIcon(), api, AppTab, keyFor() (+20 more)

### Community 15 - "ESLint and Dev Tooling"
Cohesion: 0.05
Nodes (40): FEATURE_BOUNDARY, devDependencies, @babel/core@^8.0.5, babel-plugin-react-compiler@^1.0.0, eslint@^10.10.0, @eslint/js@^10.0.1, eslint-plugin-react-hooks@^7.1.1, eslint-plugin-react-refresh@^0.5.7 (+32 more)

### Community 16 - "Notifications"
Cohesion: 0.10
Nodes (32): date-fns@^4.1.0, date-fns, HITLReminderPayload, Notification, NotificationPreferences, notificationsService, PushSubscriptionPayload, PushSubscriptionRow (+24 more)

### Community 17 - "Auth API Client"
Cohesion: 0.06
Nodes (28): AuthResponse, BackendProfileResponse, LoginCredentials, OTPVerifyResponse, ProfileUpdatePayload, RegisterData, apiClient, ApiError (+20 more)

### Community 18 - "Messaging and Held Sends"
Cohesion: 0.07
Nodes (30): ChannelAccount, ChannelCredential, ChannelCredentialField, ChannelStatus, CreatedAccount, HoldActionResult, HoldList, HoldRow (+22 more)

### Community 19 - "Keyboard Shortcuts"
Cohesion: 0.12
Nodes (29): GROUPS, ShortcutsHelpHost(), useShortcuts(), formatKeys(), formatSpec(), isInEditorSurface(), isMac(), isSingleKeySpec() (+21 more)

### Community 20 - "Side Pane Tabs"
Cohesion: 0.11
Nodes (31): Props, isPhone(), IconFor(), PaneTabStrip(), Props, tabElement(), tabs, addClosed() (+23 more)

### Community 21 - "Plan View Dock"
Cohesion: 0.13
Nodes (31): TodoItem, PlanDock(), Props, segmentClass(), PlanSummary(), Props, numberClass(), PlanRow() (+23 more)

### Community 22 - "File Preview Viewers"
Cohesion: 0.10
Nodes (32): ArchiveListing, ArchiveList(), ConvertedImage(), CsvTableView(), FilePreview(), formatSize(), HtmlFrame(), LatexPreview (+24 more)

### Community 23 - "Solutions API"
Cohesion: 0.13
Nodes (30): CapturedBy, DraftOutcome, ReviewKind, Solution, SolutionClaim, SolutionInsights, SolutionList, SolutionListOptions (+22 more)

### Community 24 - "Playwright Flow Tests"
Cohesion: 0.14
Nodes (20): @playwright/test, HoldRow, here, openRowPreview(), visibleText(), agentIdByName(), API, arrangePausedWeeklyRun() (+12 more)

### Community 25 - "Connector Catalogue UI"
Cohesion: 0.10
Nodes (28): MCPServerCategory, SetupGuide, GetStartedPanelProps, HeldToolsPanel(), CATEGORY_BLURBS, CATEGORY_LABELS, CATEGORY_ORDER, ConnectorVisual (+20 more)

### Community 26 - "Shared UI Controls"
Cohesion: 0.12
Nodes (28): triggersService, TriggerStatus, OUTCOME_CLS, RecentlyDone(), Option, Select(), SelectProps, Switch() (+20 more)

### Community 27 - "Pane State and Link Preview"
Cohesion: 0.11
Nodes (26): status, FileTarget, isFileTab(), PaneContext, PaneContextValue, parse(), readPersisted(), writePersisted() (+18 more)

### Community 28 - "CodeMirror Language Packages"
Cohesion: 0.06
Nodes (28): codemirror@^6.0.2, @codemirror/lang-css@^6.3.1, @codemirror/lang-html@^6.4.12, @codemirror/lang-javascript@^6.2.5, @codemirror/lang-json@^6.0.2, @codemirror/lang-markdown@^6.5.2, @codemirror/lang-python@^6.2.1, @codemirror/lang-sql@^6.10.0 (+20 more)

### Community 29 - "Chat Stream Reducer"
Cohesion: 0.09
Nodes (27): ChatMediaItem, CodeExecutionEntry, FileCardData, Props, Action, appendActivity(), arr(), BlockedAttachment (+19 more)

### Community 30 - "Turn Cost and Spend"
Cohesion: 0.14
Nodes (26): RunCostSummary(), SpendSummary(), LiveTurnCost(), PopMenu(), PopMenuItem(), PopMenuProps, CostFigure(), SwitchRow() (+18 more)

### Community 31 - "Chat Header and Settings"
Cohesion: 0.11
Nodes (22): ChatSession, Org, ChatHeader(), ChatHeaderProps, ChatSettingsDialog(), ChatSettingsDialogProps, SettingsTab, TABS (+14 more)

### Community 32 - "PDF.js Viewer"
Cohesion: 0.13
Nodes (28): ViewState, PdfJsViewer, ASSETS, describeError(), markHits(), PageSlot(), PasswordPrompt(), PasswordRequest (+20 more)

### Community 33 - "Dialogs and Import"
Cohesion: 0.15
Nodes (26): RunAgentDialog(), RunAgentDialogProps, NameDialog(), Props, DocumentImportDialog(), IMPORT_FILE_TYPES, importable(), API_METHODS (+18 more)

### Community 34 - "Imagine Result Components"
Cohesion: 0.11
Nodes (24): Lightbox(), LightboxItem, LightboxProps, MissingCredentialBanner(), PillSelect(), Props, aspectStyle(), Props (+16 more)

### Community 35 - "Remote Browser Preview"
Cohesion: 0.13
Nodes (21): BrowserPreview, browserService, BrowserStep, BodyHeader(), BrowserPicture(), Props, kept, LinkTabBody() (+13 more)

### Community 36 - "Agent Tool Permissions"
Cohesion: 0.12
Nodes (27): ConnectorToolPicker(), MultiSelect(), Option, countToolPermissions(), pruneToolPermissions(), toggleToolPermission(), TOOL_PERMISSION_COPY, AgentBuilder() (+19 more)

### Community 37 - "Solution Insights Library"
Cohesion: 0.16
Nodes (26): Card(), CardProps, LibraryEmptyState(), SolutionInsights(), SolutionInsightsProps, Tile(), answeredPercent(), AttentionReason (+18 more)

### Community 38 - "Browser Tab and Chips"
Cohesion: 0.15
Nodes (20): BrowserView, ChatMessageMetadata, BrowserChip(), BrowserTabBody(), Picked, Props, shownIndex(), NeedsUserCard() (+12 more)

### Community 39 - "Landing Page Content"
Cohesion: 0.11
Nodes (24): FeatureId, LANDING_FAQ, LANDING_FEATURES, LANDING_HERO, LANDING_STEPS, LANDING_TEMPLATES, LandingFaq, LandingFeature (+16 more)

### Community 40 - "Live Model E2E Tests"
Cohesion: 0.15
Nodes (23): appendLiveResult(), budgetBlock(), LIVE_ENABLED, LIVE_MODEL, writeResultsJson(), addOpenRouterKey(), ChatReply, createAgent() (+15 more)

### Community 41 - "Frontend Beginner Guide"
Cohesion: 0.08
Nodes (26): Checks before you push, Common jobs, Engineering notes, Folders in `src/`, Frontend Beginner's Guide, Gotchas, How a page gets data (the pattern to copy), Libraries (+18 more)

### Community 42 - "Run History and Controls"
Cohesion: 0.10
Nodes (22): CALLER_LABELS, errorText(), FILTER_LABELS, FILTERS, HistoryList(), LIVE_STATUSES, retryGoal(), RunFailure() (+14 more)

### Community 43 - "Insights Dashboard Charts"
Cohesion: 0.17
Nodes (25): ChartLegend(), RateTrend(), RunsDayBars(), SpendDayBars(), StatusDonut(), Swatch(), ToolShareBar(), Bar() (+17 more)

### Community 44 - "File Properties and Storage"
Cohesion: 0.14
Nodes (22): FolderPickerModal(), PropertiesDialog(), statusLabel(), StorageMeter(), isStorageFull(), canNarrow(), isSearchable(), searchParamsFor() (+14 more)

### Community 45 - "OAuth Flow and Handoff"
Cohesion: 0.13
Nodes (24): APP_SCHEME, APP_STATE_PREFIX, AppReturnKind, AppReturnParams, appReturnUrl(), isAppState(), orphanConnectReturnUrl(), currentPath() (+16 more)

### Community 46 - "SEO Document Head"
Cohesion: 0.13
Nodes (25): Search engines and link previews, applyHead(), applyRouteHead(), currentPathname(), ensureCanonical(), ensureMeta(), Override, setDocumentHead() (+17 more)

### Community 47 - "Core UI Primitives"
Cohesion: 0.12
Nodes (18): lucide-react, authService, TeamDocuments(), Alert(), Tone, ButtonProps, Size, SIZES (+10 more)

### Community 48 - "Hub Headers and Navigation"
Cohesion: 0.16
Nodes (19): react-router-dom, HubHeaderProvider(), HubTabLinks(), HubTabs(), HeaderRow(), PageHeader(), PageHeaderProps, RoutedHeader() (+11 more)

### Community 49 - "Credentials API and Balance"
Cohesion: 0.14
Nodes (19): CreateCredentialData, CredentialBalance, CredentialField, CredentialFieldSchema, getCredentialBalance(), CredentialBalanceLine(), Props, SearchInput() (+11 more)

### Community 50 - "Evals Page"
Cohesion: 0.15
Nodes (26): EvalRun, GatedCalls, isDraft(), IntentList(), EmptyState(), CaseRow(), changedLines(), ChangedList() (+18 more)

### Community 51 - "Missions and Schedules"
Cohesion: 0.15
Nodes (21): Mission, missionsService, Trigger, until(), LiveList(), MISSION_STATUS_STYLE, MissionCard(), MissionsSection() (+13 more)

### Community 52 - "Chat Welcome and Setup"
Cohesion: 0.14
Nodes (19): ChatWelcome(), readSetupHidden(), SetupRow(), writeSetupHidden(), hasConnectedAccount(), hasLiveAgent(), setupFinished(), SetupStep (+11 more)

### Community 53 - "Turn Receipt Summary"
Cohesion: 0.08
Nodes (23): ToolTraceEntry, BROWSE_FILES, BROWSER, CHART, CODE, DELEGATE, fileNameOf(), IMAGE (+15 more)

### Community 54 - "App Frame and Error Boundary"
Cohesion: 0.11
Nodes (14): Generation, AppFrame(), SaveProvider(), SaveContext, ErrorBoundary, Props, State, ImagineGlobalTracker() (+6 more)

### Community 55 - "HITL Reminders and Events"
Cohesion: 0.18
Nodes (20): sonner, asText(), SocketMessage, useHITLReminders(), announceChatSessionUpdated(), CHAT_SESSION_UPDATED_EVENT, decideSurface(), IDENTITY_KEYS (+12 more)

### Community 56 - "MCP Service API"
Cohesion: 0.10
Nodes (19): ConnectorKind, CreateMCPServerData, HeldTool, HeldToolsGroup, isRemoteServerType(), MCPServerType, mcpService, MCPTool (+11 more)

### Community 57 - "Solution Form"
Cohesion: 0.20
Nodes (21): ClaimKind, DraftFields, Field(), SolutionForm(), SolutionFormProps, CLAIM_KINDS, ClaimKindInfo, claimKindInfo() (+13 more)

### Community 58 - "Chat History Sidebar"
Cohesion: 0.14
Nodes (19): IconButton, IconButtonProps, ChatHistorySidebar(), Group, GROUP_LABELS, groupOf(), isPhone(), addDays() (+11 more)

### Community 59 - "App TypeScript Config"
Cohesion: 0.08
Nodes (24): compilerOptions, allowImportingTsExtensions, baseUrl, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+16 more)

### Community 60 - "Vitest Unit Tests"
Cohesion: 0.14
Nodes (9): msw, @testing-library/react, vitest, PYTHON, parseToolShareSlug(), handlers, THEME, MockObserver (+1 more)

### Community 61 - "Auth State and Google Sign-in"
Cohesion: 0.19
Nodes (17): User, IconTile(), AuthContextType, GOOGLE_CLIENT_ID, GOOGLE_OAUTH_ORIGINS, googleAuthAvailable(), googleAuthorizeUrl(), googleRedirectUri() (+9 more)

### Community 62 - "Slash Command Palette"
Cohesion: 0.16
Nodes (18): commandsService, CommandPalette(), CommandPaletteProps, GROUP_LABELS, COMMANDS_QUERY_KEY, buildCommandPayload(), chipLabel(), CommandArgDef (+10 more)

### Community 63 - "Imagine API and Styles"
Cohesion: 0.15
Nodes (19): EMPTY_CAPABILITIES, findModel(), GenerationRequest, GenerationStatus, hasModels(), imagineApi, Range, Props (+11 more)

### Community 64 - "Markdown Message Rendering"
Cohesion: 0.14
Nodes (21): AnchorProps, CARD_STYLES, Citation(), CodeProps, ElementProps, FilePathLink(), hostnameOf(), ImageProps (+13 more)

### Community 65 - "Code View and File Cards"
Cohesion: 0.14
Nodes (19): CodeBlock(), CodeView(), HighlightFn, loadHighlighter(), Props, useHighlighter(), ACTION_LABEL, diffText() (+11 more)

### Community 66 - "File Explorer Items View"
Cohesion: 0.19
Nodes (19): DocumentAuthor, AuthorTag(), DetailsView(), ItemIcon(), ItemShell(), ItemsView(), MoreButton(), NameCell() (+11 more)

### Community 67 - "Explorer Navigation Tree"
Cohesion: 0.15
Nodes (17): Folder, NavPane(), Props, TreeNode(), clickSelect(), collator, emptySelection(), Location (+9 more)

### Community 68 - "Data Extraction Panel"
Cohesion: 0.16
Nodes (18): ExtractedRow, ExtractionSchema, extractionService, FieldType, RowStatus, SchemaField, Listing, Page (+10 more)

### Community 69 - "Spreadsheet Editor"
Cohesion: 0.17
Nodes (19): csvSnapshot(), SheetEditor(), snapshotGrid(), stale(), UniverSheet, useRegisterSave(), cellRef(), CellValue (+11 more)

### Community 70 - "Theme and Accent Sync"
Cohesion: 0.17
Nodes (18): ACCENTS, hasLocal(), isAccent(), THEMES, ThemeSync(), mount(), Probe(), updateProfile (+10 more)

### Community 71 - "E2E Session Helpers"
Cohesion: 0.15
Nodes (13): Account, API, apiAs(), BYPASS_HEADERS, PASSWORD, registerAccount(), signIn(), sleep() (+5 more)

### Community 72 - "Vite and Vitest Config"
Cohesion: 0.10
Nodes (12): @vitejs/plugin-react@^6.1.1, @vitejs/plugin-react, entry, result, root, alternatives, app, frontendRoot (+4 more)

### Community 73 - "Credential Modal and Channels"
Cohesion: 0.15
Nodes (18): handleApiError(), credentialsService, MessagingChannel, CredentialModal(), IconMap, CHANNEL_ICONS, ChannelCard(), MessagingChannels() (+10 more)

### Community 74 - "Connection Status and Setup"
Cohesion: 0.19
Nodes (17): Credential, CredentialType, MCPServer, CredentialModalProps, ConnectionFacts, SetupFacts, anyConnected(), ConnectionContext (+9 more)

### Community 75 - "Organizations and Invites"
Cohesion: 0.16
Nodes (20): CaptureMode, CURATOR_ROLES, InviteList, MANAGER_ROLES, MyInvite, OrgInvite, OrgMember, OrgRole (+12 more)

### Community 76 - "Page Publishing and Sharing"
Cohesion: 0.21
Nodes (17): PageKind, pagesService, PageVisibility, PublishedPage, AUDIENCE_ICON, ShareDialog(), Audience, audienceLabel() (+9 more)

### Community 77 - "Slide Deck Editor"
Cohesion: 0.17
Nodes (18): DECK, DECK_THEMES, deckDraft(), DraftBody, NEW_SLIDES, ReadOnlyNotice(), SlideFields(), SlidesEditor() (+10 more)

### Community 78 - "Media Preview and Get Started"
Cohesion: 0.19
Nodes (13): GetStartedPanel(), canOpenInPane(), MediaPreview(), MediaPreviewProps, AuthenticatedMediaPreview(), Props, LinkPreviewButton(), ServerPreviewButton() (+5 more)

### Community 79 - "TipTap Doc Spec"
Cohesion: 0.18
Nodes (18): alignOf(), DocSpecInput, ImageMaps, inlineNodes(), itemNodes(), listItems(), MarkName, marksOf() (+10 more)

### Community 80 - "Chat API Types"
Cohesion: 0.13
Nodes (17): ApprovalDetailFields, attachOnce(), CacheSummary, ChatMessage, ChatRunState, ChatSource, CostPart, NotesTask (+9 more)

### Community 81 - "Chat Context Panel"
Cohesion: 0.20
Nodes (16): ChatContext, CacheBreakdown(), CacheSection(), ChatContextPanel(), ChatContextPanelProps, Empty(), HISTORY_MODE, Labelled() (+8 more)

### Community 82 - "Evals API"
Cohesion: 0.11
Nodes (18): DRAFT_TAG, EvalIntent, EvalResult, EvalReview, EvalSuite, GeneratedWorld, GraderCatalogEntry, GraderSpec (+10 more)

### Community 83 - "Needs-You HITL Cards"
Cohesion: 0.19
Nodes (16): hitlOption(), ACTIONS, NeedsYou(), timeAgo(), timeLeft(), typeConfig, waitedFor(), QuestionCard() (+8 more)

### Community 84 - "Model Selection and TTS"
Cohesion: 0.15
Nodes (16): ChangeEmail(), detail(), DEFAULT_MODEL, DEFAULT_PROVIDER, GUEST_MODEL, GUEST_PROVIDER, TTS_MODELS, TtsModel (+8 more)

### Community 85 - "Node TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, moduleResolution, noEmit (+11 more)

### Community 86 - "Agents List and Sharing"
Cohesion: 0.18
Nodes (17): templatesService, errorText(), ShareAgentDialog(), ShareForm(), VISIBILITY_COPY, VISIBILITY_ORDER, AgentCard(), Agents() (+9 more)

### Community 87 - "App Editors"
Cohesion: 0.19
Nodes (17): AppEditor(), LatexEditor, TipTapEditor, BOARD, Chrome(), COLORS, drawStroke(), needsConversion() (+9 more)

### Community 88 - "Command Result Cards"
Cohesion: 0.29
Nodes (17): AgentRunCard(), CommandCard(), CommandCardData, CommandCardProps, ConfirmButtons(), CostCard(), FindingsCard(), GoalConfirmCard() (+9 more)

### Community 89 - "Template Packs"
Cohesion: 0.20
Nodes (16): isUnavailable(), PackAvailability, packAvailability(), PackMemberAvailability, autonomyStyle, FILTERS, GRANT_COPY, granted() (+8 more)

### Community 90 - "Agent Config and Public Agent"
Cohesion: 0.13
Nodes (17): GRANT_COPY, REQUIREMENT_NOUN, AgentStatus, APPROVAL_TONE, ApprovalTone, Autonomy, AUTONOMY_COPY, CONNECTOR_MODE_COPY (+9 more)

### Community 91 - "Markdown Math and Citations"
Cohesion: 0.13
Nodes (11): react-markdown@^10.1.0, react-markdown, MathPipeline, CitationOptions, citationUrlTransform(), citedIndices(), OPAQUE_NODES, remarkCitations() (+3 more)

### Community 92 - "Chart Artifacts"
Cohesion: 0.22
Nodes (15): ChartPoint, ChartSeries, ChartSpec, bandCentre(), bandStart(), BarMarks(), ChartArtifact(), LineMarks() (+7 more)

### Community 93 - "Imagine Chat UI"
Cohesion: 0.19
Nodes (16): GenerationBubble(), ImagineChat(), KIND_OPTIONS, KindChoice, Props, STARTER_ICON, STARTERS, IntentPreviewCard() (+8 more)

### Community 94 - "Tool Library Page"
Cohesion: 0.21
Nodes (17): CATALOGUE_KEY, CategorySection(), Chip(), EFFECT_VIEW, EffectBadge(), FilterKey, FILTERS, iconMap (+9 more)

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
Cohesion: 0.17
Nodes (15): Agent, AgentTemplate, InstalledTool, InstallResult, PublicAgent, PublishInput, RequirementCandidate, RequirementChoices (+7 more)

### Community 99 - "Imagine Agent API"
Cohesion: 0.24
Nodes (12): imagineAgent, ImagineChatResponse, ImagineConversation, ImagineGeneration, ImagineIntent, ImagineMessage, Props, Props (+4 more)

### Community 100 - "Tool Arguments Editor"
Cohesion: 0.25
Nodes (13): ArgumentsEditor(), ArgumentsEditorProps, FieldInput(), inputClass, ArgumentField, changedKeys(), FieldKind, fromFields() (+5 more)

### Community 101 - "Tool Approval Card"
Cohesion: 0.20
Nodes (14): emailCall, ApplyOption, ApprovalDetail, ApprovalMatch, ApprovalScope, askerOf(), isWorkerRequest(), RECIPIENT_KEYS (+6 more)

### Community 102 - "Plan Stream Reducer"
Cohesion: 0.28
Nodes (11): Action, reducer(), usePlanStream(), arr(), EMPTY_PLAN, num(), planFromOutput(), PlanStreamEvent (+3 more)

### Community 103 - "Agent Builder Advanced Fields"
Cohesion: 0.17
Nodes (12): BUILDER_VIEW_KEY, BuilderView, changedAdvancedFields(), ESSENTIAL, ESSENTIAL_FIELDS, isEssentialField(), NOT_SHOWN, NOT_SHOWN_SET (+4 more)

### Community 104 - "Published Page Rendering"
Cohesion: 0.24
Nodes (13): isLatexFile(), htmlDocument(), KINDS, PAGE_HTML_CSP, ReportPart, splitReport(), describePage(), FilePage() (+5 more)

### Community 105 - "Document Search"
Cohesion: 0.19
Nodes (11): DocumentSearchHit, DocumentSearchResult, FolderSearchHit, docItem(), folderItem(), MIN_SEARCH_CHARS, resultSections(), SEARCH_DEBOUNCE_MS (+3 more)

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
Cohesion: 0.27
Nodes (11): AIProvider, Props, Options, DEFAULT_EFFORT, EFFORT_HINTS, EFFORT_LABELS, EFFORT_LADDER, effortLevelsFor() (+3 more)

### Community 112 - "File Preview Auto-Open"
Cohesion: 0.25
Nodes (9): FilePreviewContext, useFilePreview(), AutoOpenFiles(), AUTO_OPEN_MIN_WIDTH, AutoOpenInput, shouldAutoOpen(), liveRunKey(), ok (+1 more)

### Community 113 - "Plan Side Panel"
Cohesion: 0.27
Nodes (13): ElapsedTime(), initialsOf(), PanelBody(), PanelHeader(), PLAN_RAIL_WIDTH, PlanPanel(), Props, stateOf() (+5 more)

### Community 114 - "Chat Draft Persistence"
Cohesion: 0.26
Nodes (8): CHAT_DRAFT_MAX_CHARS, chatDraftKey(), clearChatDraft(), defaultStore(), DraftStore, readChatDraft(), useChatDraft(), writeChatDraft()

### Community 115 - "Frontend Structure Guide"
Cohesion: 0.15
Nodes (12): 2. Shared renderers moved to `components/content/`, 3. Each feature has a front door, and ESLint guards it, 4. `@/` imports instead of `../../../`, 5. The landing page is a feature folder (2026-11-27), 5. The side pane is shared, in `components/pane/` (2026-11-17), 6. Rules two screens need live in `lib/` (2026-11-19), How the frontend is organised, How to add a new feature (+4 more)

### Community 116 - "Agent Revision History"
Cohesion: 0.27
Nodes (9): AgentInput, AgentRunStarted, agentsService, AgentRevision, RevisionEntry(), summariseValue(), useRestoreRevision(), RevisionHistory() (+1 more)

### Community 117 - "Run Detail View"
Cohesion: 0.29
Nodes (11): logsService, ms(), StatusIcon(), OrchestratorBanner(), RunActions(), RunChanges(), RunDetail(), Step() (+3 more)

### Community 118 - "Turn Stream Reconnect"
Cohesion: 0.23
Nodes (9): followTurn(), FollowTurnOptions, isAbort(), isRefusal(), MAX_FAILED_RECONNECTS, OnEvent, reconnectDelay(), done (+1 more)

### Community 119 - "VFS Path Resolution"
Cohesion: 0.24
Nodes (11): DOCS, FOLDERS, listDocs, listFolders, documentsHrefFor(), findDocument(), linkablePath(), LINKED_ROOTS (+3 more)

### Community 120 - "Univer Spreadsheet Editor"
Cohesion: 0.21
Nodes (9): @univerjs/preset-sheets-core@^1.0.2, @univerjs/presets@^1.0.2, @univerjs/preset-sheets-core, @univerjs/presets, normalise(), Props, stable(), UniverSheet() (+1 more)

### Community 121 - "Data Sources API"
Cohesion: 0.21
Nodes (10): ApiAuth, ApiConnection, CredentialNeed, CustomToolKind, DataConnection, datasourcesService, paged(), SharedTool (+2 more)

### Community 122 - "Decision Model Picker"
Cohesion: 0.26
Nodes (9): DecisionModel, decisionModelLabel(), DecisionModelListing, DecisionProvider, decisionsService, formatPrice(), base, DecisionModelPicker() (+1 more)

### Community 123 - "Skills Page"
Cohesion: 0.23
Nodes (10): Skill, SkillInput, SkillSearchPage, skillsService, SkillTab, CATEGORIES, EditorMode, MODES (+2 more)

### Community 124 - "Solution Draft Presence"
Cohesion: 0.24
Nodes (7): DRAFT_OUTCOME_TEXT, DraftResolved, SolutionDraftCardProps, SolutionDraftInfo, prefersReducedMotion(), PresenceState, usePresence()

### Community 125 - "Tools Catalogue API"
Cohesion: 0.20
Nodes (9): ToolCategory, ToolChange, ToolEffect, ToolEntry, ToolRequirement, ToolsCatalogue, ToolSetting, toolsService (+1 more)

### Community 126 - "E2E Bug Reporter"
Cohesion: 0.29
Nodes (6): attachmentsOf(), BugEntry, BugsReporter, openWorkRef(), stepsOf(), videoName()

### Community 127 - "Media Model Picker"
Cohesion: 0.42
Nodes (7): Capabilities, MediaKind, Props, ModelRail(), Props, shortName(), tagline()

### Community 128 - "Connector Card Fields Form"
Cohesion: 0.36
Nodes (7): CardField, CardFieldsForm(), CardFieldsFormProps, FieldInput(), matchesPattern(), REGION, SUBDOMAIN

### Community 129 - "Count-Up Animation Hook"
Cohesion: 0.31
Nodes (5): queue, COUNT_UP_MS, easeOutCubic(), prefersReducedMotion(), useCountUp()

### Community 130 - "Streaming Markdown Healing"
Cohesion: 0.42
Nodes (7): closeEmphasis(), healCodeSpan(), healLink(), healStreamingTail(), isWordChar(), lastBlockStart(), maskCode()

### Community 131 - "Frontend Test Docs"
Cohesion: 0.22
Nodes (8): Against production (free specs only), E2E: free and live specs, Environment variables, Frontend Tests, One-time install, Run, Running the free specs, Running the live specs

### Community 132 - "CSV Parsing Preview"
Cohesion: 0.36
Nodes (6): RFC-4180, CSV_PREVIEW_ROWS, CsvTable, detectDelimiter(), parseCsv(), splitRows()

### Community 133 - "Markdown Math Rendering"
Cohesion: 0.25
Nodes (8): katex@^0.19.0, rehype-katex@^7.0.1, remark-math@^6.0.0, katex, rehype-katex, remark-math, loadMath(), useMarkdownMath()

### Community 134 - "Vite Build Config"
Cohesion: 0.25
Nodes (5): @rolldown/plugin-babel@^0.2.4, vite@^8.3.0, @rolldown/plugin-babel, vite, PDFJS_ASSET_DIRS

### Community 135 - "Sandboxed HTML Artifact"
Cohesion: 0.43
Nodes (6): HtmlArtifact, clamp(), HtmlArtifact(), Props, ARTIFACT_SANDBOX, artifactSrcDoc()

### Community 136 - "Eval Draft Cases"
Cohesion: 0.39
Nodes (7): GeneratedCases, category(), CATEGORY_LABELS, DraftCases(), DraftFacts(), DraftInputs(), errorText()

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

### Community 141 - "Agent Eval Scorecard"
Cohesion: 0.33
Nodes (6): evalsService, AgentScorecard(), pct(), Scorecard, ScorePoint, SuiteScore

### Community 142 - "Eval World Card"
Cohesion: 0.52
Nodes (6): EvalWorld, errorText(), fixtureSummary(), GenerateForm(), WorldCard(), WorldFacts()

### Community 143 - "Context Menu"
Cohesion: 0.43
Nodes (6): ContextMenu(), MenuEntry, MenuItem, MenuList(), Props, Row()

### Community 144 - "Source Citation Markers"
Cohesion: 0.43
Nodes (5): fenceRanges(), insertSourceMarkers(), inside(), SpanSource, SOURCES

### Community 145 - "App Entry Point"
Cohesion: 0.40
Nodes (3): react-dom@~19.2.8, react-dom, queryClient

### Community 146 - "Generated API Types"
Cohesion: 0.33
Nodes (5): components, $defs, operations, paths, webhooks

### Community 147 - "Account Data Export"
Cohesion: 0.47
Nodes (4): AccountData(), detail(), deleteAccount, exportAccount

### Community 149 - "Code Fence Plugin"
Cohesion: 0.60
Nodes (4): CodeNode, remarkCodeFence(), safeTag(), tag()

### Community 150 - "Legal Pages"
Cohesion: 0.40
Nodes (3): Doc, PRIVACY, TERMS

### Community 152 - "Agents Walkthrough Spec"
Cohesion: 0.67
Nodes (3): AGENTS, beat(), pan()

## Knowledge Gaps
- **1 isolated node(s):** `RFC-4180`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 948 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `react` connect `File Editor App Shell` to `Auth Context and Logout`, `Chat Page Core`, `Editor Chrome Components`, `LaTeX Preview Rendering`, `Layout and Spend Navigation`, `Runtime Dependencies`, `Documents and Folders API`, `App Routing`, `Change Sets and Undo`, `Activity Feed`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Recent Files and App Tabs`, `Notifications`, `Auth API Client`, `Messaging and Held Sends`, `Keyboard Shortcuts`, `Side Pane Tabs`, `Plan View Dock`, `File Preview Viewers`, `Solutions API`, `Connector Catalogue UI`, `Shared UI Controls`, `Pane State and Link Preview`, `CodeMirror Language Packages`, `Chat Stream Reducer`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Dialogs and Import`, `Imagine Result Components`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Frontend Beginner Guide`, `Run History and Controls`, `Insights Dashboard Charts`, `File Properties and Storage`, `OAuth Flow and Handoff`, `SEO Document Head`, `Core UI Primitives`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals Page`, `Missions and Schedules`, `Chat Welcome and Setup`, `App Frame and Error Boundary`, `HITL Reminders and Events`, `MCP Service API`, `Solution Form`, `Chat History Sidebar`, `Vitest Unit Tests`, `Auth State and Google Sign-in`, `Slash Command Palette`, `Imagine API and Styles`, `Markdown Message Rendering`, `Code View and File Cards`, `File Explorer Items View`, `Explorer Navigation Tree`, `Data Extraction Panel`, `Spreadsheet Editor`, `Theme and Accent Sync`, `Credential Modal and Channels`, `Organizations and Invites`, `Page Publishing and Sharing`, `Slide Deck Editor`, `Media Preview and Get Started`, `Chat Context Panel`, `Needs-You HITL Cards`, `Model Selection and TTS`, `Agents List and Sharing`, `App Editors`, `Command Result Cards`, `Template Packs`, `Agent Config and Public Agent`, `Markdown Math and Citations`, `Chart Artifacts`, `Imagine Chat UI`, `Tool Library Page`, `Orchestrator Limits`, `Voice Input`, `Imagine Agent API`, `Tool Arguments Editor`, `Tool Approval Card`, `Plan Stream Reducer`, `Published Page Rendering`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `Media Generation Controls`, `User Memory Tab`, `Effort Level Picker`, `File Preview Auto-Open`, `Plan Side Panel`, `Chat Draft Persistence`, `Agent Revision History`, `Run Detail View`, `Univer Spreadsheet Editor`, `Skills Page`, `Solution Draft Presence`, `Media Model Picker`, `Connector Card Fields Form`, `Count-Up Animation Hook`, `Sandboxed HTML Artifact`, `Eval Draft Cases`, `Tab Title Progress`, `Eval World Card`, `Context Menu`, `App Entry Point`, `Account Data Export`, `Assistant Context`?**
  _High betweenness centrality (0.210) - this node is a cross-community bridge._
- **What connects `RFC-4180` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Auth Context and Logout` be split into smaller, more focused modules?**
  _Cohesion score 0.05465765501028504 - nodes in this community are weakly interconnected._
- **Why does `cn()` connect `Shared UI Controls` to `Auth Context and Logout`, `Chat Page Core`, `File Editor App Shell`, `Editor Chrome Components`, `LaTeX Preview Rendering`, `Layout and Spend Navigation`, `Documents and Folders API`, `Eval Draft Cases`, `Change Sets and Undo`, `Activity Feed`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Eval World Card`, `Context Menu`, `Recent Files and App Tabs`, `Notifications`, `Messaging and Held Sends`, `Side Pane Tabs`, `File Preview Viewers`, `Solutions API`, `Connector Catalogue UI`, `Pane State and Link Preview`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Dialogs and Import`, `Imagine Result Components`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `Run History and Controls`, `File Properties and Storage`, `Core UI Primitives`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals Page`, `Missions and Schedules`, `Chat Welcome and Setup`, `MCP Service API`, `Solution Form`, `Chat History Sidebar`, `Auth State and Google Sign-in`, `Slash Command Palette`, `Imagine API and Styles`, `Markdown Message Rendering`, `Code View and File Cards`, `File Explorer Items View`, `Explorer Navigation Tree`, `Data Extraction Panel`, `Credential Modal and Channels`, `Page Publishing and Sharing`, `Slide Deck Editor`, `Media Preview and Get Started`, `Chat Context Panel`, `Needs-You HITL Cards`, `Model Selection and TTS`, `Agents List and Sharing`, `App Editors`, `Command Result Cards`, `Template Packs`, `Imagine Chat UI`, `Tool Library Page`, `Orchestrator Limits`, `Imagine Agent API`, `Tool Arguments Editor`, `Tool Approval Card`, `Media Generation Controls`, `Effort Level Picker`, `Run Detail View`, `Skills Page`, `Solution Draft Presence`, `Media Model Picker`?**
  _High betweenness centrality (0.138) - this node is a cross-community bridge._
- **Should `Chat Page Core` be split into smaller, more focused modules?**
  _Cohesion score 0.0519311911716975 - nodes in this community are weakly interconnected._
- **Why does `lucide-react` connect `Core UI Primitives` to `Chat Page Core`, `File Editor App Shell`, `Editor Chrome Components`, `LaTeX Preview Rendering`, `Layout and Spend Navigation`, `Runtime Dependencies`, `Documents and Folders API`, `App Routing`, `Change Sets and Undo`, `Activity Feed`, `Office File Previews`, `Chat Message Rendering`, `Schedule Editor`, `Recent Files and App Tabs`, `Notifications`, `Messaging and Held Sends`, `Side Pane Tabs`, `Plan View Dock`, `File Preview Viewers`, `Solutions API`, `Connector Catalogue UI`, `Shared UI Controls`, `Turn Cost and Spend`, `Chat Header and Settings`, `PDF.js Viewer`, `Dialogs and Import`, `Imagine Result Components`, `Remote Browser Preview`, `Agent Tool Permissions`, `Solution Insights Library`, `Browser Tab and Chips`, `Landing Page Content`, `Run History and Controls`, `Insights Dashboard Charts`, `File Properties and Storage`, `OAuth Flow and Handoff`, `Hub Headers and Navigation`, `Credentials API and Balance`, `Evals Page`, `Missions and Schedules`, `Chat Welcome and Setup`, `App Frame and Error Boundary`, `MCP Service API`, `Solution Form`, `Chat History Sidebar`, `Auth State and Google Sign-in`, `Slash Command Palette`, `Markdown Message Rendering`, `Code View and File Cards`, `File Explorer Items View`, `Explorer Navigation Tree`, `Data Extraction Panel`, `Credential Modal and Channels`, `Organizations and Invites`, `Page Publishing and Sharing`, `Slide Deck Editor`, `Media Preview and Get Started`, `Chat Context Panel`, `Evals API`, `Needs-You HITL Cards`, `Model Selection and TTS`, `Agents List and Sharing`, `App Editors`, `Command Result Cards`, `Template Packs`, `Agent Config and Public Agent`, `Chart Artifacts`, `Imagine Chat UI`, `Tool Library Page`, `Orchestrator Limits`, `Voice Input`, `Imagine Agent API`, `Tool Approval Card`, `Published Page Rendering`, `Eval Case Editor`, `ChatGPT Plan Sign-In`, `Media Generation Controls`, `User Memory Tab`, `Plan Side Panel`, `Agent Revision History`, `Run Detail View`, `Skills Page`, `Solution Draft Presence`, `Media Model Picker`, `Connector Card Fields Form`, `Sandboxed HTML Artifact`, `Eval Draft Cases`, `Eval World Card`, `Context Menu`, `Legal Pages`?**
  _High betweenness centrality (0.111) - this node is a cross-community bridge._
- **Should `File Editor App Shell` be split into smaller, more focused modules?**
  _Cohesion score 0.08695652173913043 - nodes in this community are weakly interconnected._