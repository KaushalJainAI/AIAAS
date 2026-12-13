# Graph Report - mobile-native  (2026-12-13)

## Corpus Check
- 415 files · ~255,120 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 3011 nodes · 13352 edges · 85 communities
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 55 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `54e5fcc0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Files API Client
- Knowledge Base Routes
- Agent Explore and Install
- Imagine Agent Chat
- Inbox Approval Requests
- Tools and Memory Settings
- Agent Builder Drafts
- Apps and Recent Screens
- Tab Stack Layouts
- Chat Conversation Screen
- Eval Runs and Cases
- File Browser List
- ESLint and Expo Dependencies
- Eval Scorecards
- Detail Route Wrappers
- Eval Case Forms
- Auth and Base Screens
- API Keys and Orgs
- Run History API
- Chat Answer Extras
- Missions
- Chat Stream Frames
- Connections Overview
- Page Sharing
- Agent Edit Helpers
- Credentials and Google OAuth
- Connection Detail Screen
- Account Security Settings
- Markdown Rendering
- MCP Connection API
- Agent Run Types
- Change Sets and Undo
- Auth API Client
- Agent Builder Config
- Mobile Agent Design Docs
- Run Detail Screen
- Token Refresh and Downloads
- Account Profile API
- Pending Outbound Sends
- Messaging Channels and Held Tools
- More Menu Components
- File Display Details
- Team Solutions Page
- Search and Filter Chips
- Cron Schedule Wording
- Cost Charts
- Connection and Share Forms
- Dashboards
- Skills Editor
- Schedules API
- Chat Session List
- Agents List and Detail
- Trash and Confirm Dialogs
- Schedule Formatting
- Root Layout and Auth Gate
- Solution Review Mutations
- Expo App Config
- Google Sign-In Flow
- Profile and Avatar
- Run Steering and Formatting
- Remote Browser View
- SSE Streaming Client
- Solution Form Model
- Push Notifications
- Form Fields and Missions
- App Config and Options
- MCP Server Form
- New Agent Wizard
- Model Defaults Settings
- Solutions API Types
- Run List Filters
- Schedule Editor Sheet
- Embedded Web App
- Chart Rendering
- OAuth Connect Flow
- Solution Edit Form
- Password Reset
- Badges and Status Pills
- Solution Cards
- NPM Scripts
- Command Palette
- Cron Test Cases
- Tab Bar Layout
- Generated API Contract
- TypeScript Config

## God Nodes (most connected - your core abstractions)
1. `useTheme()` - 480 edges
2. `Text()` - 403 edges
3. `Button()` - 203 edges
4. `api()` - 191 edges
5. `react-native` - 176 edges
6. `Screen()` - 172 edges
7. `Icon()` - 156 edges
8. `success()` - 152 edges
9. `spacing` - 145 edges
10. `react` - 144 edges

## Surprising Connections (you probably didn't know these)
- `Build screens from the shared parts` --references--> `Screen()`  [INFERRED]
  DESIGN.md → src/components/Screen.tsx
- `Send window (pending sends)` --references--> `useChatTurn()`  [INFERRED]
  PARITY.md → src/features/chat/useChatTurn.ts
- `Touch and feedback` --references--> `success()`  [INFERRED]
  DESIGN.md → src/lib/haptics.ts
- `Touch and feedback` --references--> `warning()`  [INFERRED]
  DESIGN.md → src/lib/haptics.ts
- `Approval edits, costs and queued runs` --references--> `describeCostPart()`  [EXTRACTED]
  PARITY.md → src/features/runs/format.ts

## Import Cycles
- None detected.

## Communities (85 total, 0 thin omitted)

### Community 0 - "Files API Client"
Cohesion: 0.04
Nodes (110): api(), clearRecents(), copyDocument(), createDocument(), createFolder(), downloadVersion(), editOffice(), emptyTrash() (+102 more)

### Community 1 - "Knowledge Base Routes"
Cohesion: 0.05
Nodes (80): KnowledgeRoute(), KnowledgeReviewRoute(), SchemaEditRoute(), KnowledgeSearchRoute(), react, Card(), Props, styles (+72 more)

### Community 2 - "Agent Explore and Install"
Cohesion: 0.05
Nodes (76): ExploreScreen(), paramsFor(), searchable(), styles, initialChoices(), InstallForm(), Limit(), MISSING_HINT (+68 more)

### Community 3 - "Imagine Agent Chat"
Cohesion: 0.06
Nodes (64): Notice(), AgentView(), ConversationsSheet(), MessageRow(), STARTERS, styles, TextAction(), imagineAgentApi (+56 more)

### Community 4 - "Inbox Approval Requests"
Cohesion: 0.06
Nodes (59): RequestScreen(), styles, InboxScreen(), openTarget(), Segment, ArgumentEditor(), styles, ArgumentField (+51 more)

### Community 5 - "Tools and Memory Settings"
Cohesion: 0.06
Nodes (61): ToolsScreen(), toolSubtitle(), SettingsEditor(), styles, ToolDetailScreen(), MemoryScreen(), confirmForget(), confirmForgetAll() (+53 more)

### Community 6 - "Agent Builder Drafts"
Cohesion: 0.06
Nodes (65): agentsApi, modelsApi, AUTONOMY_LEVELS, DEFAULT_AGENT, FILE_ACCESS_LEVELS, OUTPUT_CONTRACTS, READ_ONLY_AGENT_FIELDS, SCHEDULE_FIELDS (+57 more)

### Community 7 - "Apps and Recent Screens"
Cohesion: 0.07
Nodes (55): RecentRoute(), AppsRoute(), AppsScreen(), Creating, ROUTE_SCREENS, styles, AppMeta, CODE_EXTS (+47 more)

### Community 8 - "Tab Stack Layouts"
Cohesion: 0.09
Nodes (53): AgentsLayout(), ChatLayout(), FilesLayout(), InboxLayout(), ConnectionsLayout(), CredentialsLayout(), KnowledgeLayout(), MoreLayout() (+45 more)

### Community 9 - "Chat Conversation Screen"
Cohesion: 0.07
Nodes (57): ARG_NOUN, ConversationScreen(), messageOf(), Row, Sheet, styles, IconName, Props (+49 more)

### Community 10 - "Eval Runs and Cases"
Cohesion: 0.12
Nodes (46): AgentHistoryRoute(), EditCaseScreen(), EvalsScreen(), StarterKits(), EvalRunScreen(), ResultRow(), ScorecardScreen(), EditSuiteScreen() (+38 more)

### Community 11 - "File Browser List"
Cohesion: 0.07
Nodes (51): FilesScreen(), Crumb, Crumbs(), styles, fileIconName(), formatDate(), formatSize(), Shown (+43 more)

### Community 12 - "ESLint and Expo Dependencies"
Cohesion: 0.05
Nodes (59): { defineConfig, globalIgnores }, expoConfig, dependencies, eslint@^9.39.5, eslint-config-expo@~58.0.4, expo@~58.0.25, expo-clipboard@~58.0.4, expo-constants@~58.0.16 (+51 more)

### Community 13 - "Eval Scorecards"
Cohesion: 0.07
Nodes (52): styles, Tab, HistoryLine(), LatestLine(), SuiteScore(), casesWord(), changedLines(), RUN_STATUS_LABEL (+44 more)

### Community 14 - "Detail Route Wrappers"
Cohesion: 0.08
Nodes (40): SectionRoute(), FileRoute(), FolderRoute(), ConnectionRoute(), CredentialRoute(), CredentialsRoute(), Limit(), OrganisationRoute() (+32 more)

### Community 15 - "Eval Case Forms"
Cohesion: 0.09
Nodes (47): NewCaseScreen(), CaseRow(), GATED_OPTIONS, CaseForm(), styles, CaseForm, EMPTY_FORM, firstError() (+39 more)

### Community 16 - "Auth and Base Screens"
Cohesion: 0.08
Nodes (35): styles, SignupScreen(), styles, ImagineRoute(), View_, RunsRoute(), UsageRoute(), expo-router (+27 more)

### Community 17 - "API Keys and Orgs"
Cohesion: 0.07
Nodes (48): ApiKeysRoute(), createApiKey(), createOrg(), deleteApiKey(), deleteOrg(), getAIModels(), inviteOrgMember(), listApiKeys() (+40 more)

### Community 18 - "Run History API"
Cohesion: 0.07
Nodes (45): RUN_POLL_MS, bulkDeleteExecutions(), cancelRun(), clearFeedback(), deleteExecution(), ExecutionListParams, getCostBreakdown(), getExecution() (+37 more)

### Community 19 - "Chat Answer Extras"
Cohesion: 0.08
Nodes (42): AnswerExtras(), BlockLabel(), BrowserChip(), ChartsBlock(), FILE_ACTION, FilesBlock(), HtmlBlock(), ImagesBlock() (+34 more)

### Community 20 - "Missions"
Cohesion: 0.11
Nodes (38): MissionRoute(), Badge(), createMission(), deleteMission(), getMission(), listMissions(), missionAction(), isLiveMission() (+30 more)

### Community 21 - "Chat Stream Frames"
Cohesion: 0.12
Nodes (42): SseEvent, activeRunIds(), steerTurn(), stopTurn(), arr(), CHART_KINDS, num(), obj() (+34 more)

### Community 22 - "Connections Overview"
Cohesion: 0.09
Nodes (40): ConnectionsRoute(), createApiConnection(), createDataConnection(), deleteApiConnection(), deleteDataConnection(), getSharedTool(), installSharedTool(), listApiConnections() (+32 more)

### Community 23 - "Page Sharing"
Cohesion: 0.11
Nodes (35): PagesRoute(), useShareFile(), Audience, audienceLabel(), AUDIENCES, DEFAULT_AUDIENCE, mailtoLink(), pageUrl() (+27 more)

### Community 24 - "Agent Edit Helpers"
Cohesion: 0.12
Nodes (36): AGENT_STATUSES, GRANT_ITEMS, TOOL_PERMISSION_COPY, addTag(), connectorId(), connectorMode(), delegationBlocker(), normaliseTag() (+28 more)

### Community 25 - "Credentials and Google OAuth"
Cohesion: 0.11
Nodes (36): signInAccount(), connectGoogleAccount(), completeGoogleOAuth(), createCredential(), deleteCredential(), getCredential(), getCredentialBalance(), listCredentials() (+28 more)

### Community 26 - "Connection Detail Screen"
Cohesion: 0.10
Nodes (35): deleteMcpServer(), mcpOAuthDisconnect(), validateCardFields(), connectionAddress(), ConnectionDetailScreen(), connectCardFields(), removeServer(), signIn() (+27 more)

### Community 27 - "Account Security Settings"
Cohesion: 0.10
Nodes (35): AppearanceRoute(), OrganisationsRoute(), SecurityRoute(), changePassword(), confirmEmailChange(), keepFreshPair(), requestEmailChange(), makeKey() (+27 more)

### Community 28 - "Markdown Rendering"
Cohesion: 0.12
Nodes (35): Block, InlinePalette, isBreak(), isWebUrl(), Markdown(), parseBlocks(), Props, renderInline() (+27 more)

### Community 29 - "MCP Connection API"
Cohesion: 0.08
Nodes (32): cardConnect(), cardDisconnect(), getMcpServerTools(), setMcpServerEnabled(), ConnectionToolsError, Bullet(), GetStartedSection(), Props (+24 more)

### Community 30 - "Agent Run Types"
Cohesion: 0.08
Nodes (35): AgentRunStarted, AgentStatus, AgentStep, AgentTurn, Autonomy, CancelResult, CostFields, CostSource (+27 more)

### Community 31 - "Change Sets and Undo"
Cohesion: 0.12
Nodes (30): ChangesRoute(), ChangeOutcome, ChangeRow, ChangeSetDetail, ChangeSetNode, ChangeTargetType, getChangeSet(), revertChangeSet() (+22 more)

### Community 32 - "Auth API Client"
Cohesion: 0.13
Nodes (29): AuthUser, login(), loginError(), LoginResponse, logout(), me(), ProfileResponse, ApiError (+21 more)

### Community 33 - "Agent Builder Config"
Cohesion: 0.09
Nodes (30): EditRoute(), AgentSection, AUTONOMY_COPY, CONNECTOR_MODE_COPY, CONNECTOR_MODES, CONTRACT_COPY, DEFAULT_MODEL, DEFAULT_PROVIDER (+22 more)

### Community 34 - "Mobile Agent Design Docs"
Cohesion: 0.06
Nodes (29): Building with EAS, Commands, Expo has changed — do not trust your training data, Navigation & Routing, Rules, Accessibility, Build screens from the shared parts, Colour and type (+21 more)

### Community 35 - "Run Detail Screen"
Cohesion: 0.15
Nodes (30): RunScreen(), StepRow(), styles, RunRoute(), StatusPill(), DECISION_LABEL, elapsedMs(), finalAnswer() (+22 more)

### Community 36 - "Token Refresh and Downloads"
Cohesion: 0.12
Nodes (30): RFC-5987, endSession(), refreshAccessToken(), getAccessToken(), uploadAvatar(), documentDownloadPath(), downloadDocument(), exportDocument() (+22 more)

### Community 37 - "Account Profile API"
Cohesion: 0.11
Nodes (31): getAccountProfile(), mapProfile(), postAvatar(), updateAccountProfile(), AccountProfile, AccountProfilePatch, AccountProfileResponse, AIModel (+23 more)

### Community 38 - "Pending Outbound Sends"
Cohesion: 0.11
Nodes (29): clock(), describe(), isLive(), left(), PendingSends(), PendingSendsProps, SETTLED_VISIBLE_MS, styles (+21 more)

### Community 39 - "Messaging Channels and Held Tools"
Cohesion: 0.09
Nodes (25): approveHeldTool(), createMessagingAccount(), registerMessagingAccount(), ChannelCard(), Props, STATUS_LABEL, STATUS_TONE, OwnedTool (+17 more)

### Community 40 - "More Menu Components"
Cohesion: 0.16
Nodes (23): MoreScreen(), ListRow(), styles, Props, Section(), styles, BodyProps, Props (+15 more)

### Community 41 - "File Display Details"
Cohesion: 0.09
Nodes (27): DetailsSheet(), SOURCE_LABEL, ALIASES, CODE, CONVERTIBLE_IMAGE_EXTS, formatDateTime(), IMAGE_TYPES, isLatexFile() (+19 more)

### Community 42 - "Team Solutions Page"
Cohesion: 0.13
Nodes (25): TeamRoute(), importable(), ImportSheet(), Notice(), answeredPercent(), cleanTag(), nextPageParam(), problemFromQuery() (+17 more)

### Community 43 - "Search and Filter Chips"
Cohesion: 0.11
Nodes (22): Props, styles, Notice, NoticeTone, styles, ChipItem, styles, ChipProps (+14 more)

### Community 44 - "Cron Schedule Wording"
Cohesion: 0.12
Nodes (27): at(), clamp(), DAY_FULL, DAY_NAMES, DEFAULT_SPEC, describe(), HOUR_INTERVALS, joinWords() (+19 more)

### Community 45 - "Cost Charts"
Cohesion: 0.13
Nodes (27): liveCostFigure(), BarLine(), BarRow, ColumnChart(), ColumnChartProps, HorizontalBars(), styles, useMeasuredWidth() (+19 more)

### Community 46 - "Connection and Share Forms"
Cohesion: 0.15
Nodes (22): ServerFormRoute(), ShareRoute(), ToolFormRoute(), CredentialFormRoute(), @tanstack/react-query, getSharePreview(), publishShare(), sharePrefix() (+14 more)

### Community 47 - "Dashboards"
Cohesion: 0.15
Nodes (22): DashboardsRoute(), deleteDashboard(), getDashboard(), listDashboards(), refreshDashboard(), DashboardsScreen(), dashboardKeys, useDashboard() (+14 more)

### Community 48 - "Skills Editor"
Cohesion: 0.17
Nodes (21): Mode, SkillForm(), styles, skillsApi, CATEGORIES, SKILL_EDITOR_PLACEHOLDER, SKILL_PAGE_SIZE, TABS (+13 more)

### Community 49 - "Schedules API"
Cohesion: 0.14
Nodes (25): createTrigger(), deleteTrigger(), getSchedulerHealth(), listOf(), listTriggers(), patchAgent(), previewSchedule(), rotateTriggerSecret() (+17 more)

### Community 50 - "Chat Session List"
Cohesion: 0.13
Nodes (23): ChatListScreen(), messageOf(), SessionMeta(), styles, chatKeys, completeCommandArg(), confirmCommand(), createSession() (+15 more)

### Community 51 - "Agents List and Detail"
Cohesion: 0.16
Nodes (19): AgentDetailScreen(), styles, AgentsScreen(), lastRunByAgent(), matches(), styles, AGENT_STATUS_LABEL, AUTONOMY_LABEL (+11 more)

### Community 52 - "Trash and Confirm Dialogs"
Cohesion: 0.15
Nodes (22): TrashRoute(), confirm(), ConfirmOptions, Pending, styles, deleteKey(), regenerate(), deleteThisOrg() (+14 more)

### Community 53 - "Schedule Formatting"
Cohesion: 0.14
Nodes (22): absolute(), CopyTone, lastRunCopy(), MONTHS, OUTCOME_COPY, pad(), RUN_STATUS_COPY, statusTone() (+14 more)

### Community 54 - "Root Layout and Auth Gate"
Cohesion: 0.13
Nodes (17): Index(), AUTH_ROUTES, AuthGate(), NavigationTheme(), PushLifecycle(), queryClient, RootLayout(), SIGNED_OUT_ROUTES (+9 more)

### Community 55 - "Solution Review Mutations"
Cohesion: 0.24
Nodes (21): valuesFromSolution(), SolutionText(), solutionKeys, useApproveSolution(), useDiscardSolution(), useImportSolutionDocument(), usePublishSolution(), useRetractSolution() (+13 more)

### Community 56 - "Expo App Config"
Cohesion: 0.09
Nodes (22): backgroundColor, backgroundImage, foregroundImage, monochromeImage, adaptiveIcon, package, predictiveBackGestureEnabled, expo (+14 more)

### Community 57 - "Google Sign-In Flow"
Cohesion: 0.16
Nodes (19): expo-web-browser, APP_STATE_PREFIX, isExpectedState(), newAppState(), readReturnParams(), ReturnParams, safeDecode(), GOOGLE_CLIENT_ID (+11 more)

### Community 58 - "Profile and Avatar"
Cohesion: 0.19
Nodes (17): SettingsRoute(), ProfileRoute(), Avatar(), styles, imageMimeType(), initialsOf(), resolveAvatarUrl(), ProfileScreen() (+9 more)

### Community 59 - "Run Steering and Formatting"
Cohesion: 0.14
Nodes (20): steerRun(), AUTONOMY_OPTIONS, COST_PART_LABEL, costPartLabel(), describeCostPart(), LIVE_ACTION_LABEL, LIVE_ACTION_ORDER, LIVE_KIND_LABEL (+12 more)

### Community 60 - "Remote Browser View"
Cohesion: 0.20
Nodes (17): BrowserRoute(), BrowserScreen(), CallCard(), FramePicture(), NeedsUser(), PictureState, stepText(), styles (+9 more)

### Community 61 - "SSE Streaming Client"
Cohesion: 0.14
Nodes (17): drainFrames(), firstText(), parseObject(), refusalFrom(), StreamRequest, StreamRequestError, streamSse(), attachTurnStream() (+9 more)

### Community 62 - "Solution Form Model"
Cohesion: 0.20
Nodes (19): ClaimKindInfo, claimKindInfo(), ClaimRow, EnvRow, FormErrors, FormField, FormValues, hasErrors() (+11 more)

### Community 63 - "Push Notifications"
Cohesion: 0.19
Nodes (18): expo-device@~58.0.5, expo-notifications@~58.1.9, expo-secure-store@~58.0.3, expo-device, expo-notifications, expo-secure-store, deleteRemote(), disablePush() (+10 more)

### Community 64 - "Form Fields and Missions"
Cohesion: 0.19
Nodes (16): ErrorText(), Props, styles, TextField(), CardFieldsSection(), fieldValue(), Props, styles (+8 more)

### Community 65 - "App Config and Options"
Cohesion: 0.12
Nodes (17): API_ORIGIN, API_URL, AUTONOMY_OPTIONS, CURATOR_HELP, IMAGE_TYPES, ROLE_LABEL, THEME_OPTIONS, CAPTURE_OPTIONS (+9 more)

### Community 66 - "MCP Server Form"
Cohesion: 0.16
Nodes (18): createMcpServer(), listMcpServers(), updateMcpServer(), useMcpServers(), CredRow, EnvRow, HeaderRow, LLM_PROVIDER_SLUGS (+10 more)

### Community 67 - "New Agent Wizard"
Cohesion: 0.18
Nodes (14): NewAgentRoute(), STARTER_EVAL_TEMPLATES, wizardCreateBody(), useWizardPropose(), useWizardQuestions(), firstMessage(), GENERAL_KEYS, refusalFrom() (+6 more)

### Community 68 - "Model Defaults Settings"
Cohesion: 0.21
Nodes (14): DefaultsRoute(), DefaultsScreen(), Sheet, Stepper(), DEFAULT_EFFORT, DEFAULT_MODEL, DEFAULT_PROVIDER, EFFORT_HINTS (+6 more)

### Community 69 - "Solutions API Types"
Cohesion: 0.15
Nodes (14): ApiOptions, Query, solutionsApi, CapturedBy, DraftOutcome, OrgScope, ReviewKind, SolutionClaim (+6 more)

### Community 70 - "Run List Filters"
Cohesion: 0.16
Nodes (16): Agent, AgentConfigSummary, RunStatus, Chip(), ChipRow(), CALLER_LABEL, STATUS_FILTER_LABEL, RunListFilters (+8 more)

### Community 71 - "Schedule Editor Sheet"
Cohesion: 0.25
Nodes (15): fromCron(), localZone(), cronOf(), datesValid(), draftFromTrigger(), emptyDraft(), fromLocalText(), Props (+7 more)

### Community 72 - "Embedded Web App"
Cohesion: 0.16
Nodes (15): react-native-webview@14.0.1, react-native-webview, getRefreshToken(), handleTokenReport(), isInsideOrigin(), isTokenKey(), newSession(), Props (+7 more)

### Community 73 - "Chart Rendering"
Cohesion: 0.24
Nodes (14): formatValue(), ticksFor(), BarMarks(), categoriesOf(), ChartTable(), ChartView(), LineMarks(), PAD (+6 more)

### Community 74 - "OAuth Connect Flow"
Cohesion: 0.20
Nodes (13): getMcpServer(), mcpOAuthInit(), validateMcpCredentials(), GOOGLE_SCOPES, googleScopesFor(), googleAuthorizationUrl(), mcpAuthorizationUrl(), BrowserOutcome (+5 more)

### Community 75 - "Solution Edit Form"
Cohesion: 0.26
Nodes (12): first(), SolutionFormRoute(), SolutionRoute(), emptyValues(), messageOf(), scopeOfParam(), useCreateSolution(), EditForm() (+4 more)

### Community 76 - "Password Reset"
Cohesion: 0.24
Nodes (9): ForgotPasswordScreen(), Step, styles, confirmPasswordReset(), requestPasswordReset(), verifyPasswordResetOtp(), useConfirmPasswordReset(), useRequestPasswordReset() (+1 more)

### Community 77 - "Badges and Status Pills"
Cohesion: 0.22
Nodes (9): base, Props, styles, Tone, toneColors(), LABEL, styles, TONE (+1 more)

### Community 78 - "Solution Cards"
Cohesion: 0.27
Nodes (9): SolutionListWire, attentionLabel(), Badges(), Section(), styles, SolutionCard(), SolutionCardProps, styles (+1 more)

### Community 79 - "NPM Scripts"
Cohesion: 0.22
Nodes (9): scripts, android, contract:check, contract:sync, ios, lint, start, typecheck (+1 more)

### Community 80 - "Command Palette"
Cohesion: 0.38
Nodes (6): CommandPalette(), GROUP_LABELS, Props, Row(), styles, CommandCandidate

### Community 81 - "Cron Test Cases"
Cohesion: 0.29
Nodes (6): CANONICAL, CUSTOM_ONLY, CUSTOM_READING, NO_DAYS_READING, ROUND_TRIP, ZONED

### Community 82 - "Tab Bar Layout"
Cohesion: 0.47
Nodes (5): iconFor(), styles, TAB_ICONS, TabIcon(), TabsLayout()

### Community 83 - "Generated API Contract"
Cohesion: 0.33
Nodes (5): components, $defs, operations, paths, webhooks

### Community 84 - "TypeScript Config"
Cohesion: 0.40
Nodes (4): expo/tsconfig.base, compilerOptions, strict, extends

## Knowledge Gaps
- **2 isolated node(s):** `RFC-5987`, `expo/tsconfig.base`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 581 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `useTheme()` connect `Tab Stack Layouts` to `Files API Client`, `Knowledge Base Routes`, `Agent Explore and Install`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Apps and Recent Screens`, `Chat Conversation Screen`, `Eval Runs and Cases`, `File Browser List`, `Eval Scorecards`, `Detail Route Wrappers`, `Eval Case Forms`, `Auth and Base Screens`, `API Keys and Orgs`, `Chat Answer Extras`, `Missions`, `Connections Overview`, `Page Sharing`, `Agent Edit Helpers`, `Credentials and Google OAuth`, `Connection Detail Screen`, `Account Security Settings`, `Markdown Rendering`, `MCP Connection API`, `Agent Run Types`, `Change Sets and Undo`, `Agent Builder Config`, `Run Detail Screen`, `Token Refresh and Downloads`, `Pending Outbound Sends`, `Messaging Channels and Held Tools`, `More Menu Components`, `File Display Details`, `Team Solutions Page`, `Search and Filter Chips`, `Cron Schedule Wording`, `Cost Charts`, `Connection and Share Forms`, `Dashboards`, `Skills Editor`, `Chat Session List`, `Agents List and Detail`, `Trash and Confirm Dialogs`, `Schedule Formatting`, `Root Layout and Auth Gate`, `Solution Review Mutations`, `Profile and Avatar`, `Run Steering and Formatting`, `Remote Browser View`, `Solution Form Model`, `Push Notifications`, `Form Fields and Missions`, `App Config and Options`, `MCP Server Form`, `New Agent Wizard`, `Model Defaults Settings`, `Run List Filters`, `Schedule Editor Sheet`, `Embedded Web App`, `Chart Rendering`, `Solution Edit Form`, `Password Reset`, `Badges and Status Pills`, `Solution Cards`, `Command Palette`, `Tab Bar Layout`?**
  _High betweenness centrality (0.114) - this node is a cross-community bridge._
- **What connects `RFC-5987`, `expo/tsconfig.base` to the rest of the system?**
  _2 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Files API Client` be split into smaller, more focused modules?**
  _Cohesion score 0.04271548436308162 - nodes in this community are weakly interconnected._
- **Why does `api()` connect `Files API Client` to `Knowledge Base Routes`, `Agent Explore and Install`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Agent Builder Drafts`, `Eval Scorecards`, `API Keys and Orgs`, `Run History API`, `Missions`, `Chat Stream Frames`, `Connections Overview`, `Page Sharing`, `Credentials and Google OAuth`, `Connection Detail Screen`, `Account Security Settings`, `MCP Connection API`, `Change Sets and Undo`, `Auth API Client`, `Run Detail Screen`, `Token Refresh and Downloads`, `Account Profile API`, `Pending Outbound Sends`, `Messaging Channels and Held Tools`, `Connection and Share Forms`, `Dashboards`, `Skills Editor`, `Schedules API`, `Chat Session List`, `Agents List and Detail`, `Root Layout and Auth Gate`, `Google Sign-In Flow`, `Run Steering and Formatting`, `Push Notifications`, `MCP Server Form`, `Solutions API Types`, `OAuth Connect Flow`, `Password Reset`?**
  _High betweenness centrality (0.088) - this node is a cross-community bridge._
- **Should `Knowledge Base Routes` be split into smaller, more focused modules?**
  _Cohesion score 0.05171717171717172 - nodes in this community are weakly interconnected._
- **Why does `Text()` connect `Markdown Rendering` to `Files API Client`, `Knowledge Base Routes`, `Agent Explore and Install`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Apps and Recent Screens`, `Tab Stack Layouts`, `Chat Conversation Screen`, `Eval Runs and Cases`, `File Browser List`, `Eval Scorecards`, `Detail Route Wrappers`, `Eval Case Forms`, `Auth and Base Screens`, `API Keys and Orgs`, `Chat Answer Extras`, `Missions`, `Connections Overview`, `Page Sharing`, `Agent Edit Helpers`, `Credentials and Google OAuth`, `Connection Detail Screen`, `Account Security Settings`, `MCP Connection API`, `Agent Run Types`, `Change Sets and Undo`, `Agent Builder Config`, `Run Detail Screen`, `Pending Outbound Sends`, `Messaging Channels and Held Tools`, `More Menu Components`, `File Display Details`, `Team Solutions Page`, `Search and Filter Chips`, `Cron Schedule Wording`, `Cost Charts`, `Connection and Share Forms`, `Dashboards`, `Skills Editor`, `Chat Session List`, `Agents List and Detail`, `Trash and Confirm Dialogs`, `Schedule Formatting`, `Root Layout and Auth Gate`, `Solution Review Mutations`, `Profile and Avatar`, `Run Steering and Formatting`, `Remote Browser View`, `Solution Form Model`, `Push Notifications`, `Form Fields and Missions`, `App Config and Options`, `MCP Server Form`, `New Agent Wizard`, `Model Defaults Settings`, `Run List Filters`, `Schedule Editor Sheet`, `Chart Rendering`, `Solution Edit Form`, `Password Reset`, `Badges and Status Pills`, `Solution Cards`, `Command Palette`?**
  _High betweenness centrality (0.084) - this node is a cross-community bridge._
- **Should `Agent Explore and Install` be split into smaller, more focused modules?**
  _Cohesion score 0.0485958485958486 - nodes in this community are weakly interconnected._