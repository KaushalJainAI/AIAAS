# Graph Report - mobile-native  (2026-12-22)

## Corpus Check
- 415 files · ~256,873 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 3013 nodes · 13358 edges · 89 communities
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 55 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9ba490a6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Files API Client
- knowledge/queries.ts
- Agent Explore and Install
- Imagine Agent Chat
- Inbox Approval Requests
- Tools and Memory Settings
- Agent Builder Drafts
- Apps and Recent Screens
- Tab Stack Layouts
- chat/[id].tsx
- Screen
- File Browser List
- ESLint and Expo Dependencies
- evals/types.ts
- CredentialDetailScreen.tsx
- evals/queries.ts
- explore/copy.ts
- API Keys and Orgs
- Run History API
- useTheme
- MissionDetailScreen.tsx
- Chat Stream Frames
- Connections Overview
- Page Sharing
- typography
- credentials/api.ts
- ConnectionDetailScreen
- success
- components/Markdown.tsx
- MCP Connection API
- agents/queries.ts
- Change Sets and Undo
- Auth API Client
- EditIndex.tsx
- Mobile Agent Design Docs
- Run Detail Screen
- Token Refresh and Downloads
- Account Profile API
- tools/index.tsx
- connections/icons.ts
- Section
- File Display Details
- Team Solutions Page
- theme.ts
- Cron Schedule Wording
- Cost Charts
- expo-router
- Dashboards
- Skills Editor
- Schedules API
- [runId].tsx
- Agents List and Detail
- OrganisationScreen
- Schedule Formatting
- Root Layout and Auth Gate
- Solution Review Mutations
- Expo App Config
- Google Sign-In Flow
- OrganisationScreen.tsx
- LiveSection.tsx
- Remote Browser View
- SSE Streaming Client
- Solution Form Model
- Push Notifications
- Text
- CaseForm.tsx
- ConnectionRow.tsx
- New Agent Wizard
- Sheet
- Solutions API Types
- RunFilterSheet.tsx
- Schedule Editor Sheet
- scorecard/[agentId].tsx
- Chart Rendering
- OAuth Connect Flow
- Solution Edit Form
- followTurn.ts
- publishShare
- Solution Cards
- NPM Scripts
- connections/errors.ts
- Cron Test Cases
- IconName
- Generated API Contract
- TypeScript Config
- changePassword
- uploadAvatar
- getAccountProfile
- listApiKeys

## God Nodes (most connected - your core abstractions)
1. `useTheme()` - 480 edges
2. `Text()` - 403 edges
3. `Button()` - 203 edges
4. `api()` - 192 edges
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
- `Approval edits, costs and queued runs` --references--> `describeCostPart()`  [EXTRACTED]
  PARITY.md → src/features/runs/format.ts
- `Touch and feedback` --references--> `success()`  [INFERRED]
  DESIGN.md → src/lib/haptics.ts
- `Touch and feedback` --references--> `warning()`  [INFERRED]
  DESIGN.md → src/lib/haptics.ts

## Import Cycles
- None detected.

## Communities (89 total, 0 thin omitted)

### Community 0 - "Files API Client"
Cohesion: 0.04
Nodes (114): api(), clearRecents(), copyDocument(), createDocument(), createFolder(), downloadDocument(), downloadVersion(), editOffice() (+106 more)

### Community 1 - "knowledge/queries.ts"
Cohesion: 0.10
Nodes (33): SchemaEditRoute(), extractionApi, knowledgeBasesApi, BACKEND_HINT, DEFAULT_FIELD_TEXT, EXTRACT_LIMIT, FIELD_TYPE_LABEL, parseFieldNames() (+25 more)

### Community 2 - "Agent Explore and Install"
Cohesion: 0.08
Nodes (51): ExploreScreen(), paramsFor(), searchable(), styles, ExploreInstallScreen(), initialChoices(), InstallForm(), Limit() (+43 more)

### Community 3 - "Imagine Agent Chat"
Cohesion: 0.06
Nodes (68): ImagineRoute(), View_, Notice(), AgentView(), ConversationsSheet(), MessageRow(), STARTERS, styles (+60 more)

### Community 4 - "Inbox Approval Requests"
Cohesion: 0.06
Nodes (59): RequestScreen(), styles, InboxScreen(), openTarget(), Segment, ArgumentEditor(), styles, ArgumentField (+51 more)

### Community 5 - "Tools and Memory Settings"
Cohesion: 0.10
Nodes (33): MemoryScreen(), confirmForget(), confirmForgetAll(), styles, Group(), NotificationsScreen(), styles, TimeRow() (+25 more)

### Community 6 - "Agent Builder Drafts"
Cohesion: 0.05
Nodes (78): agentsApi, modelsApi, AGENT_STATUSES, AUTONOMY_LEVELS, CONNECTOR_MODES, DEFAULT_AGENT, DEFAULT_MODEL, DEFAULT_PROVIDER (+70 more)

### Community 7 - "Apps and Recent Screens"
Cohesion: 0.08
Nodes (42): RecentRoute(), AppsRoute(), confirm(), AppsScreen(), Creating, ROUTE_SCREENS, styles, AppMeta (+34 more)

### Community 8 - "Tab Stack Layouts"
Cohesion: 0.09
Nodes (72): copyKey(), messageOf(), CONNECTOR_MODE_COPY, EFFORT_LABELS, GRANT_ITEMS, TEMPERATURE_MAX, TEMPERATURE_MIN, TOOL_PERMISSION_COPY (+64 more)

### Community 9 - "chat/[id].tsx"
Cohesion: 0.07
Nodes (56): ARG_NOUN, ConversationScreen(), messageOf(), Row, Sheet, styles, ChatListScreen(), messageOf() (+48 more)

### Community 10 - "Screen"
Cohesion: 0.12
Nodes (37): EditCaseScreen(), EvalsScreen(), StarterKits(), styles, Tab, EditSuiteScreen(), GATED_OPTIONS, NewSuiteScreen() (+29 more)

### Community 11 - "File Browser List"
Cohesion: 0.07
Nodes (52): FilesScreen(), TrashRoute(), Crumb, Crumbs(), fileIconName(), formatDate(), defaultSubtitle(), EntryRow() (+44 more)

### Community 12 - "ESLint and Expo Dependencies"
Cohesion: 0.04
Nodes (68): { defineConfig, globalIgnores }, expoConfig, dependencies, eslint@^9.39.5, eslint-config-expo@~58.0.4, expo@~58.0.25, expo-clipboard@~58.0.4, expo-constants@~58.0.16 (+60 more)

### Community 13 - "evals/types.ts"
Cohesion: 0.14
Nodes (23): Props, AgentScorecard, DRAFT_TAG, DraftReviewResult, EvalCase, EvalResult, EvalReview, EvalRun (+15 more)

### Community 14 - "CredentialDetailScreen.tsx"
Cohesion: 0.11
Nodes (36): CredentialsRoute(), SearchBar(), createCredential(), listCredentials(), listCredentialTypes(), updateCredential(), verifyCredential(), CredentialDetailScreen() (+28 more)

### Community 15 - "evals/queries.ts"
Cohesion: 0.16
Nodes (24): CaseRow(), SuiteDetailScreen(), DraftsPanel(), caseCategory(), casesWord(), EVAL_POLL_MS, evalKeys, useAcceptWorld() (+16 more)

### Community 16 - "explore/copy.ts"
Cohesion: 0.07
Nodes (35): agentKeys, DraftEntry, Props, Agent, AgentConfig, Autonomy, FileAccess, installedAgentsApi (+27 more)

### Community 17 - "API Keys and Orgs"
Cohesion: 0.08
Nodes (34): confirmPasswordReset(), createApiKey(), createOrg(), deleteApiKey(), getAIModels(), listMyInvites(), listOrgs(), refreshModelCatalogue() (+26 more)

### Community 18 - "Run History API"
Cohesion: 0.06
Nodes (56): CostSource, RunCaller, bulkDeleteExecutions(), clearFeedback(), deleteExecution(), ExecutionListParams, getCostBreakdown(), getExecution() (+48 more)

### Community 19 - "useTheme"
Cohesion: 0.07
Nodes (50): AgentsLayout(), ChatLayout(), FilesLayout(), InboxLayout(), ConnectionsLayout(), CredentialsLayout(), KnowledgeLayout(), MoreLayout() (+42 more)

### Community 20 - "MissionDetailScreen.tsx"
Cohesion: 0.05
Nodes (73): MissionRoute(), MissionsRoute(), clock(), describe(), isLive(), left(), PendingSends(), PendingSendsProps (+65 more)

### Community 21 - "Chat Stream Frames"
Cohesion: 0.08
Nodes (64): activeRunIds(), steerTurn(), stopTurn(), arr(), CHART_KINDS, num(), obj(), parseApproval() (+56 more)

### Community 22 - "Connections Overview"
Cohesion: 0.07
Nodes (40): approveHeldTool(), cardConnect(), cardDisconnect(), createApiConnection(), createDataConnection(), createMessagingAccount(), deleteApiConnection(), deleteDataConnection() (+32 more)

### Community 23 - "Page Sharing"
Cohesion: 0.12
Nodes (31): useShareFile(), Audience, audienceLabel(), AUDIENCES, DEFAULT_AUDIENCE, mailtoLink(), pageUrl(), shareTitle() (+23 more)

### Community 24 - "typography"
Cohesion: 0.11
Nodes (31): KnowledgeReviewRoute(), SchemaRoute(), ExtractedRowCard(), FixSheet(), RowActions, styles, TONE, extractionSummary() (+23 more)

### Community 25 - "credentials/api.ts"
Cohesion: 0.14
Nodes (18): completeGoogleOAuth(), getCredential(), getCredentialBalance(), formatBalanceLine(), formatDollars(), Props, useCompleteGoogleOAuth(), CreateCredentialInput (+10 more)

### Community 26 - "ConnectionDetailScreen"
Cohesion: 0.16
Nodes (16): deleteMcpServer(), mcpOAuthDisconnect(), validateCardFields(), connectionAddress(), ConnectionDetailScreen(), connectCardFields(), disconnectCredentials(), removeServer() (+8 more)

### Community 27 - "success"
Cohesion: 0.08
Nodes (48): ConnectionsRoute(), ApiKeysRoute(), DefaultsRoute(), OrganisationsRoute(), SecurityRoute(), ApiKeysScreen(), makeKey(), DefaultsScreen() (+40 more)

### Community 28 - "components/Markdown.tsx"
Cohesion: 0.24
Nodes (8): Block, InlinePalette, isBreak(), isWebUrl(), parseBlocks(), Props, renderInline(), styles

### Community 29 - "MCP Connection API"
Cohesion: 0.08
Nodes (35): listApiConnections(), listDataConnections(), Props, Props, Props, hasSetupGuide(), ApiAuth, ApiConnection (+27 more)

### Community 30 - "agents/queries.ts"
Cohesion: 0.13
Nodes (21): isLiveStatus(), listOf(), RUN_POLL_MS, useRun(), Agent, AgentConfigSummary, AgentRunStarted, AgentStatus (+13 more)

### Community 31 - "Change Sets and Undo"
Cohesion: 0.12
Nodes (30): ChangesRoute(), ChangeOutcome, ChangeRow, ChangeSetDetail, ChangeSetNode, ChangeTargetType, getChangeSet(), revertChangeSet() (+22 more)

### Community 32 - "Auth API Client"
Cohesion: 0.09
Nodes (44): AuthUser, login(), loginError(), LoginResponse, logout(), me(), ProfileResponse, ApiError (+36 more)

### Community 33 - "EditIndex.tsx"
Cohesion: 0.16
Nodes (17): EditRoute(), SectionRoute(), AgentSection, CONTRACT_COPY, FILE_ACCESS_COPY, STATUS_COPY, countToolPermissions(), useAgentSchedules() (+9 more)

### Community 34 - "Mobile Agent Design Docs"
Cohesion: 0.06
Nodes (29): Building with EAS, Commands, Expo has changed — do not trust your training data, Navigation & Routing, Rules, Accessibility, Build screens from the shared parts, Colour and type (+21 more)

### Community 35 - "Run Detail Screen"
Cohesion: 0.15
Nodes (31): RunScreen(), StepRow(), styles, RunRoute(), DECISION_LABEL, elapsedMs(), finalAnswer(), formatCost() (+23 more)

### Community 36 - "Token Refresh and Downloads"
Cohesion: 0.14
Nodes (30): RFC-5987, refreshAccessToken(), documentDownloadPath(), extensionOfDoc(), formatJson(), kindOf(), legacySentence(), downloadCopy() (+22 more)

### Community 37 - "Account Profile API"
Cohesion: 0.12
Nodes (29): AccountProfile, AccountProfilePatch, AccountProfileResponse, AIModel, ApiKey, ApiKeyCreated, ApiKeyRotated, AvatarFile (+21 more)

### Community 38 - "tools/index.tsx"
Cohesion: 0.15
Nodes (24): ToolsScreen(), toolSubtitle(), toolsApi, EFFECT_VIEW, FALLBACK_CATEGORY_ICON, FilterKey, FILTERS, ICON_FOR_CATEGORY (+16 more)

### Community 39 - "connections/icons.ts"
Cohesion: 0.18
Nodes (12): ConnectorTile(), styles, CATEGORY_BLURBS, CATEGORY_LABELS, CATEGORY_ORDER, ConnectorTone, ConnectorVisual, connectorVisual() (+4 more)

### Community 40 - "Section"
Cohesion: 0.10
Nodes (40): MoreScreen(), KnowledgeBaseRoute(), KnowledgeRoute(), KnowledgeSearchRoute(), styles, ToolDetailScreen(), Card(), Props (+32 more)

### Community 41 - "File Display Details"
Cohesion: 0.08
Nodes (33): DetailsSheet(), Props, SOURCE_LABEL, ALIASES, CODE, CONVERTIBLE_IMAGE_EXTS, formatDateTime(), formatSize() (+25 more)

### Community 42 - "Team Solutions Page"
Cohesion: 0.15
Nodes (20): TeamRoute(), @tanstack/react-query, useKnowledgeBases(), Notice(), cleanTag(), nextPageParam(), scopeParam(), statusForTab() (+12 more)

### Community 43 - "theme.ts"
Cohesion: 0.06
Nodes (64): react-native, base, Props, styles, Props, styles, Props, styles (+56 more)

### Community 44 - "Cron Schedule Wording"
Cohesion: 0.12
Nodes (27): at(), clamp(), DAY_FULL, DAY_NAMES, DEFAULT_SPEC, describe(), HOUR_INTERVALS, joinWords() (+19 more)

### Community 45 - "Cost Charts"
Cohesion: 0.14
Nodes (26): BarLine(), BarRow, ColumnChart(), ColumnChartProps, HorizontalBars(), styles, useMeasuredWidth(), compactNumber() (+18 more)

### Community 46 - "expo-router"
Cohesion: 0.17
Nodes (18): FileRoute(), FolderRoute(), ConnectionRoute(), ServerFormRoute(), ShareRoute(), ToolFormRoute(), CredentialFormRoute(), CredentialRoute() (+10 more)

### Community 47 - "Dashboards"
Cohesion: 0.10
Nodes (34): DashboardsRoute(), PagesRoute(), deleteDashboard(), getDashboard(), listDashboards(), refreshDashboard(), DashboardsScreen(), dashboardKeys (+26 more)

### Community 48 - "Skills Editor"
Cohesion: 0.15
Nodes (19): SkillEditorScreen(), SkillForm(), skillsApi, CATEGORIES, SKILL_EDITOR_PLACEHOLDER, SKILL_PAGE_SIZE, TABS, skillKeys (+11 more)

### Community 49 - "Schedules API"
Cohesion: 0.13
Nodes (25): createTrigger(), deleteTrigger(), getSchedulerHealth(), listOf(), listTriggers(), patchAgent(), previewSchedule(), rotateTriggerSecret() (+17 more)

### Community 50 - "[runId].tsx"
Cohesion: 0.16
Nodes (21): EvalRunScreen(), ResultRow(), changedLines(), isLiveRun(), RUN_STATUS_LABEL, scoreText(), SUPERVISION_HELP, SUPERVISION_ORDER (+13 more)

### Community 51 - "Agents List and Detail"
Cohesion: 0.14
Nodes (20): AgentDetailScreen(), styles, AgentsScreen(), lastRunByAgent(), matches(), styles, Tone, toneColors() (+12 more)

### Community 52 - "OrganisationScreen"
Cohesion: 0.11
Nodes (23): deleteOrg(), inviteOrgMember(), listOrgInvites(), listOrgMembers(), removeOrgMember(), revokeOrgInvite(), setOrgMemberRole(), updateOrg() (+15 more)

### Community 53 - "Schedule Formatting"
Cohesion: 0.13
Nodes (24): absolute(), CopyTone, lastRunCopy(), MONTHS, OUTCOME_COPY, pad(), RUN_STATUS_COPY, statusTone() (+16 more)

### Community 54 - "Root Layout and Auth Gate"
Cohesion: 0.19
Nodes (15): Index(), AUTH_ROUTES, AuthGate(), NavigationTheme(), PushLifecycle(), queryClient, RootLayout(), SIGNED_OUT_ROUTES (+7 more)

### Community 55 - "Solution Review Mutations"
Cohesion: 0.17
Nodes (26): deleteKey(), regenerate(), CURATOR_ROLES, removeTool(), removeCredential(), valuesFromSolution(), solutionKeys, useApproveSolution() (+18 more)

### Community 56 - "Expo App Config"
Cohesion: 0.09
Nodes (22): backgroundColor, backgroundImage, foregroundImage, monochromeImage, adaptiveIcon, package, predictiveBackGestureEnabled, expo (+14 more)

### Community 57 - "Google Sign-In Flow"
Cohesion: 0.20
Nodes (13): APP_STATE_PREFIX, newAppState(), readReturnParams(), ReturnParams, safeDecode(), GOOGLE_CLIENT_ID, GOOGLE_LOGIN_REDIRECT_URI, googleLoginAuthorizeUrl() (+5 more)

### Community 58 - "OrganisationScreen.tsx"
Cohesion: 0.10
Nodes (31): AppearanceRoute(), SettingsRoute(), ProfileRoute(), SegmentedControl(), AppearanceScreen(), choose(), Avatar(), styles (+23 more)

### Community 59 - "LiveSection.tsx"
Cohesion: 0.21
Nodes (14): cancelRun(), markExecutionFailed(), steerRun(), stopChatTurn(), stopLiveItem(), liveActions(), formatElapsed(), LiveRow() (+6 more)

### Community 60 - "Remote Browser View"
Cohesion: 0.19
Nodes (18): BrowserRoute(), BrowserScreen(), CallCard(), FramePicture(), NeedsUser(), PictureState, stepText(), styles (+10 more)

### Community 61 - "SSE Streaming Client"
Cohesion: 0.23
Nodes (10): drainFrames(), firstText(), parseObject(), refusalFrom(), StreamRequest, StreamRequestError, streamSse(), API_URL (+2 more)

### Community 62 - "Solution Form Model"
Cohesion: 0.20
Nodes (19): ClaimKindInfo, claimKindInfo(), ClaimRow, EnvRow, FormErrors, FormField, FormValues, hasErrors() (+11 more)

### Community 63 - "Push Notifications"
Cohesion: 0.33
Nodes (12): deleteRemote(), disablePush(), enablePush(), EnablePushResult, ensureChannel(), fetchToken(), isPushEnabled(), registerDevice() (+4 more)

### Community 64 - "Text"
Cohesion: 0.09
Nodes (45): ForgotPasswordScreen(), Step, styles, LoginScreen(), styles, SignupScreen(), styles, Mode (+37 more)

### Community 65 - "CaseForm.tsx"
Cohesion: 0.20
Nodes (17): NewCaseScreen(), CaseForm(), styles, CaseForm, EMPTY_FORM, firstError(), formatParam(), GraderRow (+9 more)

### Community 66 - "ConnectionRow.tsx"
Cohesion: 0.25
Nodes (12): ConnectionRow(), Props, ConnectionStatus, isPlatformOff(), needsCredentials(), STATUS_LABEL, statusIsWorking(), statusOf() (+4 more)

### Community 67 - "New Agent Wizard"
Cohesion: 0.11
Nodes (22): AgentHistoryRoute(), NewAgentRoute(), AUTONOMY_COPY, wizardCreateBody(), useAgentRevisionPages(), useCreateAgent(), useRestoreRevision(), useWizardPropose() (+14 more)

### Community 68 - "Sheet"
Cohesion: 0.08
Nodes (39): Sheet(), SheetBody(), DEFAULT_EFFORT, DEFAULT_MODEL, DEFAULT_PROVIDER, EFFORT_HINTS, EFFORT_LABELS, EFFORT_LADDER (+31 more)

### Community 69 - "Solutions API Types"
Cohesion: 0.15
Nodes (15): ApiOptions, Query, SolutionListWire, solutionsApi, CapturedBy, DraftOutcome, ReviewKind, Solution (+7 more)

### Community 70 - "RunFilterSheet.tsx"
Cohesion: 0.09
Nodes (29): RunsRoute(), RunStatus, AUTONOMY_OPTIONS, CALLER_LABEL, COST_PART_LABEL, costPartLabel(), FAILURE_LABEL, isDeletableRun() (+21 more)

### Community 71 - "Schedule Editor Sheet"
Cohesion: 0.25
Nodes (15): fromCron(), localZone(), cronOf(), datesValid(), draftFromTrigger(), emptyDraft(), fromLocalText(), Props (+7 more)

### Community 72 - "scorecard/[agentId].tsx"
Cohesion: 0.36
Nodes (9): HistoryLine(), LatestLine(), ScorecardScreen(), SuiteScore(), RunStatusPill(), ScoreText(), useScorecard(), ScorecardPoint (+1 more)

### Community 73 - "Chart Rendering"
Cohesion: 0.26
Nodes (13): formatValue(), ticksFor(), BarMarks(), categoriesOf(), ChartTable(), ChartView(), LineMarks(), PAD (+5 more)

### Community 74 - "OAuth Connect Flow"
Cohesion: 0.14
Nodes (20): isExpectedState(), completeConnectOAuth(), ConnectResult, API_ORIGIN, getMcpServer(), mcpOAuthCallback(), mcpOAuthInit(), validateMcpCredentials() (+12 more)

### Community 75 - "Solution Edit Form"
Cohesion: 0.25
Nodes (14): first(), SolutionFormRoute(), SolutionRoute(), useOrgs(), emptyValues(), messageOf(), scopeOfParam(), useSolution() (+6 more)

### Community 76 - "followTurn.ts"
Cohesion: 0.29
Nodes (9): SseEvent, abortError(), followTurn(), FollowTurnOptions, isAbort(), isRefusal(), MAX_FAILED_RECONNECTS, OnEvent (+1 more)

### Community 77 - "publishShare"
Cohesion: 0.22
Nodes (10): getSharePreview(), publishShare(), sharePrefix(), withdrawShare(), usePublishShare(), useSharePreview(), useWithdrawShare(), publish() (+2 more)

### Community 78 - "Solution Cards"
Cohesion: 0.31
Nodes (8): attentionLabel(), Badges(), Section(), SolutionText(), styles, SolutionCard(), SolutionCardProps, styles

### Community 79 - "NPM Scripts"
Cohesion: 0.22
Nodes (9): scripts, android, contract:check, contract:sync, ios, lint, start, typecheck (+1 more)

### Community 80 - "connections/errors.ts"
Cohesion: 0.32
Nodes (4): getMcpServerTools(), ConnectionToolsError, useMcpServerTools(), MCPToolsErrorCode

### Community 81 - "Cron Test Cases"
Cohesion: 0.29
Nodes (6): CANONICAL, CUSTOM_ONLY, CUSTOM_READING, NO_DAYS_READING, ROUND_TRIP, ZONED

### Community 82 - "IconName"
Cohesion: 0.13
Nodes (17): iconFor(), styles, TAB_ICONS, TabIcon(), TabsLayout(), IconName, Props, MenuAction (+9 more)

### Community 83 - "Generated API Contract"
Cohesion: 0.33
Nodes (5): components, $defs, operations, paths, webhooks

### Community 84 - "TypeScript Config"
Cohesion: 0.40
Nodes (4): expo/tsconfig.base, compilerOptions, strict, extends

### Community 85 - "changePassword"
Cohesion: 0.40
Nodes (5): changePassword(), confirmEmailChange(), keepFreshPair(), useChangePassword(), useConfirmEmailChange()

### Community 86 - "uploadAvatar"
Cohesion: 0.50
Nodes (4): avatarError(), postAvatar(), uploadAvatar(), useUploadAvatar()

### Community 87 - "getAccountProfile"
Cohesion: 0.67
Nodes (3): getAccountProfile(), mapProfile(), updateAccountProfile()

### Community 88 - "listApiKeys"
Cohesion: 0.67
Nodes (3): listApiKeys(), listOf(), useApiKeys()

## Knowledge Gaps
- **2 isolated node(s):** `RFC-5987`, `expo/tsconfig.base`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 581 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `useTheme()` connect `useTheme` to `knowledge/queries.ts`, `Agent Explore and Install`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Apps and Recent Screens`, `Tab Stack Layouts`, `chat/[id].tsx`, `Screen`, `File Browser List`, `CredentialDetailScreen.tsx`, `evals/queries.ts`, `MissionDetailScreen.tsx`, `Page Sharing`, `typography`, `ConnectionDetailScreen`, `success`, `components/Markdown.tsx`, `Change Sets and Undo`, `Auth API Client`, `EditIndex.tsx`, `Run Detail Screen`, `Token Refresh and Downloads`, `tools/index.tsx`, `connections/icons.ts`, `Section`, `File Display Details`, `Team Solutions Page`, `theme.ts`, `Cron Schedule Wording`, `Cost Charts`, `expo-router`, `Dashboards`, `Skills Editor`, `[runId].tsx`, `Agents List and Detail`, `OrganisationScreen`, `Schedule Formatting`, `Root Layout and Auth Gate`, `Solution Review Mutations`, `OrganisationScreen.tsx`, `LiveSection.tsx`, `Remote Browser View`, `Solution Form Model`, `Push Notifications`, `Text`, `CaseForm.tsx`, `ConnectionRow.tsx`, `New Agent Wizard`, `Sheet`, `RunFilterSheet.tsx`, `Schedule Editor Sheet`, `scorecard/[agentId].tsx`, `Chart Rendering`, `Solution Edit Form`, `Solution Cards`, `IconName`?**
  _High betweenness centrality (0.151) - this node is a cross-community bridge._
- **What connects `RFC-5987`, `expo/tsconfig.base` to the rest of the system?**
  _2 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Files API Client` be split into smaller, more focused modules?**
  _Cohesion score 0.04085180356366797 - nodes in this community are weakly interconnected._
- **Why does `Text()` connect `Text` to `knowledge/queries.ts`, `Agent Explore and Install`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Apps and Recent Screens`, `Tab Stack Layouts`, `chat/[id].tsx`, `Screen`, `File Browser List`, `CredentialDetailScreen.tsx`, `evals/queries.ts`, `useTheme`, `MissionDetailScreen.tsx`, `Page Sharing`, `typography`, `ConnectionDetailScreen`, `success`, `components/Markdown.tsx`, `Change Sets and Undo`, `EditIndex.tsx`, `Run Detail Screen`, `Token Refresh and Downloads`, `tools/index.tsx`, `Section`, `File Display Details`, `Team Solutions Page`, `theme.ts`, `Cron Schedule Wording`, `Cost Charts`, `expo-router`, `Dashboards`, `Skills Editor`, `[runId].tsx`, `Agents List and Detail`, `OrganisationScreen`, `Schedule Formatting`, `Root Layout and Auth Gate`, `Solution Review Mutations`, `OrganisationScreen.tsx`, `LiveSection.tsx`, `Remote Browser View`, `Solution Form Model`, `Push Notifications`, `CaseForm.tsx`, `ConnectionRow.tsx`, `New Agent Wizard`, `Sheet`, `RunFilterSheet.tsx`, `Schedule Editor Sheet`, `scorecard/[agentId].tsx`, `Chart Rendering`, `Solution Edit Form`, `Solution Cards`?**
  _High betweenness centrality (0.102) - this node is a cross-community bridge._
- **Should `knowledge/queries.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.10128205128205128 - nodes in this community are weakly interconnected._
- **Why does `api()` connect `Files API Client` to `knowledge/queries.ts`, `Imagine Agent Chat`, `Inbox Approval Requests`, `Tools and Memory Settings`, `Agent Builder Drafts`, `chat/[id].tsx`, `evals/types.ts`, `CredentialDetailScreen.tsx`, `explore/copy.ts`, `API Keys and Orgs`, `Run History API`, `MissionDetailScreen.tsx`, `Chat Stream Frames`, `Connections Overview`, `Page Sharing`, `credentials/api.ts`, `ConnectionDetailScreen`, `success`, `MCP Connection API`, `agents/queries.ts`, `Change Sets and Undo`, `Auth API Client`, `Run Detail Screen`, `Token Refresh and Downloads`, `Account Profile API`, `tools/index.tsx`, `Dashboards`, `Skills Editor`, `Schedules API`, `Agents List and Detail`, `OrganisationScreen`, `Google Sign-In Flow`, `LiveSection.tsx`, `Push Notifications`, `Solutions API Types`, `OAuth Connect Flow`, `publishShare`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Should `Agent Explore and Install` be split into smaller, more focused modules?**
  _Cohesion score 0.08182349503214495 - nodes in this community are weakly interconnected._