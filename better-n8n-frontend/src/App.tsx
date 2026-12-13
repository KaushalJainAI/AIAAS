import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { ThemeProvider } from './contexts/ThemeContext';
import { useThemeContext } from './contexts/themeState';
import { AuthProvider } from './contexts/AuthContext';
import ThemeSync from './components/layout/ThemeSync';
import { useAuth } from './contexts/authState';
import Sidebar from './components/layout/Sidebar';
import MobileTopBar from './components/layout/MobileTopBar';
import VerifyEmailBanner from './components/layout/VerifyEmailBanner';
import MobileBottomNav from './components/layout/MobileBottomNav';
import HubTabs from './components/layout/HubTabs';
import { HubHeaderProvider } from './components/layout/hubHeader';
import { useHITLReminders } from './hooks/useHITLReminders';
import { useWebPush } from './hooks/useWebPush';
import { ImagineProvider } from './contexts/ImagineContext';
import { ImagineGlobalTracker } from './components/imagine/ImagineGlobalTracker';

import Login from './pages/Login';
import ForgotPassword from './pages/ForgotPassword';
import Signup from './pages/Signup';
import GoogleCallback from './pages/GoogleCallback';
// Direct, not lazy: `/` is the entry page and must paint without a second fetch.
import LandingPage from '@/features/landing';

import { Toaster } from 'sonner';
import { ErrorBoundary } from './components/ErrorBoundary';
import { AssistantProvider } from './contexts/AssistantContext';
import RouteTransition from './components/layout/RouteTransition';
import { AppLoader, PaneLoader } from './components/ui/Loading';
import { OPEN_COMMAND_MENU_EVENT, isCommandMenuShortcut } from './lib/commandMenu';
import { useShortcuts } from './hooks/useShortcuts';
import { useRecentPagesTracker } from './hooks/useRecentPages';
import { ShortcutsHelpHost } from './components/layout/ShortcutsHelp';
import { useDocumentHead } from './hooks/useDocumentHead';
import { withNext } from './lib/nextPath';
import { tokenManager } from './api/client';
import { Button } from './components/ui/Button';

// Route-level code splitting.
//
// Everything below is reached by navigation, not by first paint, and some of
// it is expensive: the chat surfaces pull in the markdown stack. Loaded
// eagerly they all landed in one bundle behind a login screen that needs none
// of them. The auth pages stay static imports because they *are* the first
// paint.
// `ComponentType` (props default to `{}`) rather than `ComponentType<any>`:
// every page here is routed and takes no props, so this is the narrowest
// constraint that still accepts them all. `never` is too narrow — `React.lazy`
// itself is declared against `ComponentType<any>`.
const lazyPage = <T extends { default: React.ComponentType }>(
  load: () => Promise<T>,
) => lazy(load);

const AIChat = lazyPage(() => import('@/features/chat'));
const Apps = lazyPage(() => import('./pages/Apps'));
const AppFrame = lazyPage(() => import('./components/apps/AppFrame'));
const Dashboards = lazyPage(() => import('./pages/Dashboards'));
const Legal = lazy(() => import('./pages/Legal'));
const AgentBuilder = lazyPage(() => import('./pages/AgentBuilder'));
const AgentCreateWizard = lazyPage(() => import('./pages/AgentCreateWizard'));
const AgentHistory = lazyPage(() => import('./pages/AgentHistory'));
const Agents = lazyPage(() => import('./pages/Agents'));
const Connections = lazyPage(() => import('./pages/Connections'));
const Credentials = lazyPage(() => import('./pages/Credentials'));
const Documents = lazyPage(() => import('./pages/Documents'));
const Imagine = lazyPage(() => import('./pages/Imagine'));
const OAuthCallback = lazyPage(() => import('./pages/OAuthCallback'));
const VerifyEmail = lazyPage(() => import('./pages/VerifyEmail'));
const Profile = lazyPage(() => import('./pages/Profile'));
const Runs = lazyPage(() => import('./pages/Runs'));
const Schedules = lazyPage(() => import('./pages/Schedules'));
const Settings = lazyPage(() => import('./pages/Settings'));
const Skills = lazyPage(() => import('./pages/Skills'));
const Solutions = lazyPage(() => import('./pages/Solutions'));
const Evals = lazyPage(() => import('./pages/Evals'));
const PublicAgent = lazyPage(() => import('./pages/PublicAgent'));
const PublishedPageView = lazyPage(() => import('./pages/PublishedPageView'));
const Pages = lazyPage(() => import('./pages/Pages'));
const Templates = lazyPage(() => import('./pages/Templates'));
const Tools = lazyPage(() => import('./pages/Tools'));
const Code = lazyPage(() => import('./pages/Code'));
const NotFound = lazyPage(() => import('./pages/NotFound'));
// The command menu is a chunk of its own, fetched the first time it opens.
const CommandMenu = lazy(() => import('./components/command/CommandMenu'));

// Protected route wrapper
/**
 * The tokens are still stored but the profile could not be read: the server
 * was unreachable, not refusing us. Offer a retry rather than signing out.
 */
function SessionUnreachable({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <p className="text-muted-foreground">We could not reach the server to check your session.</p>
      <Button variant="secondary" onClick={onRetry}>Try again</Button>
    </div>
  );
}

function ProtectedRoute({ children }: { children?: React.ReactNode }) {
  const { isAuthenticated, isLoading, refreshUser } = useAuth();
  const { pathname, search, hash } = useLocation();

  if (isLoading) {
    return <AppLoader label="Checking your session" />;
  }

  if (!isAuthenticated) {
    if (tokenManager.isAuthenticated()) {
      return <SessionUnreachable onRetry={() => void refreshUser()} />;
    }
    // Sign-in brings the visitor back to the page they asked for (`?next=`),
    // not to chat. The login screens read it through safeNext.
    return <Navigate to={withNext('/login', `${pathname}${search}${hash}`)} replace />;
  }

  return children ? <>{children}</> : <Outlet />;
}

// App shell — navigation shares lib/navigation.
// Desktop: the sidebar is the whole navigation surface (brand and New chat at
// the top, the grouped catalogue, the month's spend, profile and notifications
// at the bottom); there is no top bar. Phones: MobileTopBar on top (one 52px
// title row), MobileBottomNav fixed at the bottom (60px: Ask / Agents / New /
// Activity / More), and the sidebar as a drawer for everything else. <main>
// carries bottom padding below `md` so page content never slides under the
// fixed bar.
const Layout = () => {
  const { isAuthenticated } = useAuth();

  // One per-user HITL socket for the whole authenticated shell: raises OS
  // notifications for escalation/hourly/digest nudges and keeps the ['hitl']
  // cache (Sidebar badge, Activity) fresh.
  useHITLReminders(isAuthenticated);
  // Registers the Web Push service worker so subscribed browsers get OS
  // notifications with every tab closed. Subscription itself is opt-in in
  // Settings (ReminderPreferences) — this only registers the worker.
  useWebPush(isAuthenticated);

  return (
    <div className="flex h-viewport w-full flex-col bg-background text-foreground overflow-hidden">
      <MobileTopBar />
      <VerifyEmailBanner />
      <div className="flex flex-1 min-h-0 overflow-hidden">
        <Sidebar />
        <div className="flex-1 flex min-h-0 overflow-hidden relative">
          <main className="flex flex-col flex-1 min-h-0 overflow-hidden relative pb-[calc(61px+env(safe-area-inset-bottom))] md:pb-0">
            <HubHeaderProvider>
            {/* A hub's tabs (Agents, Library, Connect) for hub pages that have
                no PageHeader of their own. A page with a PageHeader draws the
                tabs inside it instead (one row, not two), and this strip
                hides itself — see components/layout/hubHeader.tsx. */}
            <HubTabs />
            <div className="flex flex-1 min-h-0 flex-col overflow-hidden relative">
              <ErrorBoundary>
                <RouteTransition>
                  {/* Its own boundary, so a page whose code is still loading
                      waits inside the pane instead of replacing the whole
                      shell (sidebar included) with the boot loader. */}
                  <Suspense fallback={<PaneLoader />}>
                    <Outlet />
                  </Suspense>
                </RouteTransition>
              </ErrorBoundary>
            </div>
            </HubHeaderProvider>
          </main>
        </div>
      </div>
      <MobileBottomNav />
      <ImagineGlobalTracker />
    </div>
  );
};

// `/` is the public landing page (features/landing). It renders at once, even
// while the session is still being checked, so a crawler and a first paint both
// get the page. Only a session that resolves as signed-in is sent on to the app.
const LandingRoute = () => {
  const { isAuthenticated, isLoading } = useAuth();
  if (!isLoading && isAuthenticated) return <Navigate to="/ai-chat" replace />;
  return <LandingPage />;
};

// `/chat` is the guest chat: the assistant for a visitor with no account. It used
// to live at `/`. Its shell is the StandaloneChat UI with the sidebar visible;
// auth-only nav items show "Log in" toasts on click. A signed-in user is sent to
// the app's own chat.
const GuestChatRoute = () => {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) {
    return <AppLoader label="Checking your session" />;
  }
  if (isAuthenticated) return <Navigate to="/ai-chat" replace />;
  return (
    <div className="flex h-viewport w-full flex-col bg-background text-foreground overflow-hidden">
      <MobileTopBar />
      <div className="flex flex-1 min-h-0 overflow-hidden">
        <Sidebar />
        <div className="flex-1 flex min-h-0 overflow-hidden relative">
          <main className="flex-1 min-h-0 overflow-hidden relative pb-[calc(61px+env(safe-area-inset-bottom))] md:pb-0">
            <ErrorBoundary>
              <AIChat />
            </ErrorBoundary>
          </main>
        </div>
      </div>
      <MobileBottomNav />
    </div>
  );
};

/* Cmd+K / Ctrl+K, and the Search buttons (they fire OPEN_COMMAND_MENU_EVENT),
 * open the command menu. It sits outside <Routes> so it works on every page,
 * including the full-screen app frame. Signed-in users only: a guest's Go to
 * list would be a row of login walls. */
function CommandMenuHost() {
  const { isAuthenticated } = useAuth();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) return;
    const onKey = (e: KeyboardEvent) => {
      if (!isCommandMenuShortcut(e)) return;
      e.preventDefault();
      setOpen((o) => !o);
    };
    const onRequest = () => setOpen(true);
    window.addEventListener('keydown', onKey);
    window.addEventListener(OPEN_COMMAND_MENU_EVENT, onRequest);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener(OPEN_COMMAND_MENU_EVENT, onRequest);
    };
  }, [isAuthenticated]);

  const close = useCallback(() => setOpen(false), []);
  if (!isAuthenticated || !open) return null;
  return (
    <Suspense fallback={null}>
      <CommandMenu onClose={close} />
    </Suspense>
  );
}

/* The page's title, description, canonical link and robots meta, kept in step
 * with the route (lib/seo.ts). Rendered inside the router so it sees every
 * navigation. */
function DocumentHead() {
  const { pathname } = useLocation();
  useDocumentHead(pathname);
  return null;
}

/* The global shortcuts (lib/shortcuts.ts), their help sheet, and the Recent
 * pages tracker that feeds the Cmd+K menu. Signed-in users only, like the
 * menu: a guest's go-to keys would land on login walls. */
function KeyboardHost() {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  useShortcuts(navigate, isAuthenticated);
  useRecentPagesTracker(pathname, search, isAuthenticated);
  return isAuthenticated ? <ShortcutsHelpHost /> : null;
}

const AppContent = () => {
  const { resolvedTheme } = useThemeContext();
  
  return (
    <>
      <Router>
        <Suspense fallback={<AppLoader />}>
        <Routes>
          {/* Public routes */}
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/auth/google/callback" element={<GoogleCallback />} />
          <Route path="/terms" element={<Legal doc="terms" />} />
          <Route path="/privacy" element={<Legal doc="privacy" />} />

          {/* Landing: the public page at `/`. Signed-in users go to /ai-chat. The
              guest chat, which used to be `/`, is `/chat` below. */}
          {/* A publicly shared agent. Outside ProtectedRoute on purpose: it is
              the page a link posted off-platform lands on, and bouncing a
              visitor with no account to a login screen is exactly what
              choosing "public" was meant to avoid. */}
          <Route path="/a/:slug" element={<PublicAgent />} />
          <Route path="/p/:slug" element={<PublishedPageView />} />
          {/* U5: the link from the verification email. Public: the token is the credential. */}
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/" element={<LandingRoute />} />
          <Route path="/chat" element={<GuestChatRoute />} />

          {/* Credential OAuth popup. Protected because it completes the exchange
              as the signed-in user, but deliberately outside <Layout /> — it is a
              600px window that reports back to its opener and closes. Distinct
              from /auth/google/callback, which logs a user in. */}
          <Route element={<ProtectedRoute />}>
            <Route path="/oauth/callback" element={<OAuthCallback />} />
          </Route>

          {/* Protected routes */}
          <Route element={<ProtectedRoute />}>
            {/* Document apps run full-screen in AppFrame, outside <Layout />:
                the document gets the whole screen instead of two-thirds of
                it. The launcher (/apps) stays a normal page. */}
            <Route path="/apps/:appId" element={<AppFrame />} />
            <Route element={<Layout />}>
              <Route path="/ai-chat" element={<AIChat />} />
              {/* The workflow *list* is retired: automations are listed on
                  /agents, and a workflow canvas is opened from an agent, a
                  template or a run — never browsed as its own catalogue. The
                  editor routes stay so every existing deep link still opens. */}
              <Route path="/workflows" element={<Navigate to="/agents" replace />} />
              {/* The DAG editor is gone (removed 2026-08-17). Old links land on agents. */}
              <Route path="/workflow/:id" element={<Navigate to="/agents" replace />} />
              <Route path="/workflows/new" element={<Navigate to="/agents" replace />} />
              <Route path="/documents" element={<Documents />} />
              <Route path="/pages" element={<Pages />} />
              <Route path="/dashboards" element={<Dashboards />} />
              <Route path="/apps" element={<Apps />} />
              {/* Connections merges the former "Data sources" (/connectors) and
                  "Tools" (/mcp-servers), which were two views of the same two
                  tables. Both paths redirect so existing links keep working. */}
              <Route path="/connections" element={<Connections />} />
              <Route path="/connectors" element={<Navigate to="/connections" replace />} />
              <Route path="/mcp-servers" element={<Navigate to="/connections" replace />} />
              <Route path="/credentials" element={<Credentials />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/billing" element={<Navigate to="/settings" replace />} />
              {/* Insights lives only in Settings now: one way in, not two.
                  The old top-level path lands on its tab so saved links keep
                  working. */}
              <Route path="/insights" element={<Navigate to="/settings?tab=insights" replace />} />
              {/* Activity (/runs) is the single surface: approvals first, then
                  runs. /overview, /inbox and /orchestrator redirect here so
                  deep links and saved notification links keep working. */}
              <Route path="/overview" element={<Navigate to="/runs" replace />} />
              {/* The live monitor is superseded by Activity (approvals first,
                  then runs). /inbox is kept as redirect. */}
              <Route path="/orchestrator" element={<Navigate to="/runs" replace />} />
              <Route path="/skills" element={<Skills />} />
              {/* Team knowledge. /solutions is the older name and stays, since notifications link to it. */}
              <Route path="/team" element={<Solutions />} />
              <Route path="/solutions" element={<Solutions />} />
              <Route path="/evals" element={<Evals />} />
              <Route path="/imagine" element={<Imagine />} />
              <Route path="/profile" element={<Profile />} />
              <Route path="/tools" element={<Tools />} />
              {/* The /code slash command lands here. The Code tab needs a workspace engine that is not built yet; this placeholder says so instead of showing NotFound. */}
              <Route path="/code" element={<Code />} />
              {/* Work — Activity absorbs Inbox: keep /inbox as redirect so deep links stay valid */}
              <Route path="/inbox" element={<Navigate to="/runs" replace />} />
              <Route path="/runs" element={<Runs />} />
              {/* Missions live inside Activity now (goals above their runs);
                  keep /missions as a redirect so saved links keep working. */}
              <Route path="/missions" element={<Navigate to="/runs" replace />} />
              <Route path="/schedules" element={<Schedules />} />
              {/* Build — creation is the orchestrator wizard; the builder is edit-only */}
              <Route path="/agents" element={<Agents />} />
              <Route path="/agents/new" element={<AgentCreateWizard />} />
              {/* Templates sit beside the agent list rather than inside it:
                  installing one is how most people get their first agent, so
                  it needs a link you can send someone. */}
              <Route path="/templates" element={<Templates />} />
              {/* A deep link to one entry, which is what "anyone with the
                  link" shares. It opens the same install dialog, so a
                  pasted link and a click from the grid land identically. */}
              <Route path="/templates/:slug" element={<Templates />} />
              <Route path="/agents/:id" element={<AgentBuilder />} />
              {/* The configuration timeline grows for the life of the agent, so
                  it is a page rather than a section of the builder, which shows
                  only the newest few and links here. */}
              <Route path="/agents/:id/history" element={<AgentHistory />} />
              {/* The agent canvas was retired 2026-08-24: a run is read on
                  /runs, not projected onto a graph. */}
              <Route path="/agents/:id/canvas" element={<Navigate to="/agents" replace />} />
              {/* Extraction lives inside Documents now (schema admin) and Inbox
                  (the review queue); /extract routes were removed 2026-08-18. */}
              <Route path="/extract/*" element={<Navigate to="/documents" replace />} />
              {/* Runs replaced the old dead-end redirect. */}
              <Route path="/executions" element={<Navigate to="/runs" replace />} />
              {/* Studio is the sidebar's name for Imagine; the obvious guess
                  at its address should land on it. */}
              <Route path="/studio" element={<Navigate to="/imagine" replace />} />
              <Route path="/explore" element={<Navigate to="/templates" replace />} />
              {/* Anything else, signed in: say so inside the shell, where the
                  sidebar is the way back. */}
              <Route path="*" element={<NotFound />} />
            </Route>
          </Route>
        </Routes>
        </Suspense>
        <CommandMenuHost />
        <DocumentHead />
        <KeyboardHost />
      </Router>
      {/* Bottom-right: bottom-left sat on top of the sidebar's lower links and
          swallowed their clicks. Three at most, each closable. */}
      <Toaster richColors closeButton visibleToasts={3} position="bottom-right"
        theme={resolvedTheme} duration={4000} />
    </>
  );
};

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ThemeSync />
        <AssistantProvider>
          <ImagineProvider>
            <AppContent />
          </ImagineProvider>
        </AssistantProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
