import { defineConfig, devices } from '@playwright/test';

const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:5173';
const FILM = process.env.E2E_FILM === '1';
const FLOWS = process.env.E2E_FLOWS === '1';

/**
 * Filmed flows (Backend/docs/FLOW_TESTS_PLAN.md Phase 3): two projects, phone
 * 390x844 and desktop 1280x800, `video: 'on'`, slowMo
 * ~250ms when E2E_FILM=1 so a person can follow the recording, and no
 * retries — a flaky flow is fixed or marked test.fail(), never retried
 * silently. The page specs run in the `chromium` project, which also records
 * every test (passing or failing) and uses the same E2E_FILM slowMo, and never
 * run the flows directory. Every run is filmed: the videos are the record.
 *
 * Flows need the scripted-model backend (`manage.py e2e_serve`, port 8765)
 * behind the vite proxy (`E2E_API_TARGET=http://localhost:8765 npm run dev`);
 * CI starts both (the `flows` job in .github/workflows/frontend.yml). The
 * bug reporter writes BUGS.md for a flows run only (E2E_FLOWS=1), so a plain
 * `playwright test` never overwrites it.
 */
const flowUse = (viewport: { width: number; height: number }) => ({
  ...devices['Desktop Chrome'],
  viewport,
  hasTouch: viewport.width < 600,
  video: 'on' as const,
  trace: 'retain-on-failure' as const,
  screenshot: 'only-on-failure' as const,
  ...(FILM ? { launchOptions: { slowMo: 250 } } : {}),
});

export default defineConfig({
  testDir: './tests/e2e',
  testMatch: /.*\.spec\.ts/,
  // Live runs only (E2E_LIVE_MODEL=1): record the spend at the start, print it at the end.
  globalSetup: './tests/e2e/live/helpers/global-setup.ts',
  globalTeardown: './tests/e2e/live/helpers/global-teardown.ts',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  // Flows share one seeded account and one run slot (RUNS_PER_USER_LIMIT=1),
  // so they run one at a time however many projects/workers exist.
  workers: FLOWS ? 1 : undefined,
  retries: process.env.CI ? 2 : 0,
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ...(FLOWS ? [['./tests/e2e/flows/helpers/bugs-reporter.ts', {}] as [string, object]] : []),
  ],
  use: {
    baseURL: BASE,
    // No extraHTTPHeaders here. A custom header on every browser request makes
    // the browser ask CORS first, the API does not allow X-E2E-Bypass-Token, and
    // every page lands on /login (Google Fonts failed too). The rate lane is only
    // needed for the sign-ups the specs make from Node: helpers/session.ts
    // BYPASS_HEADERS.
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      testIgnore: '**/flows/**',
      use: {
        ...devices['Desktop Chrome'],
        video: 'on',
        ...(FILM ? { launchOptions: { slowMo: 250 } } : {}),
      },
    },
    {
      name: 'phone',
      testDir: './tests/e2e/flows',
      testMatch: /.*\.spec\.ts/,
      retries: 0,
      timeout: 180_000,
      use: flowUse({ width: 390, height: 844 }),
    },
    {
      name: 'desktop',
      testDir: './tests/e2e/flows',
      testMatch: /.*\.spec\.ts/,
      retries: 0,
      timeout: 180_000,
      use: flowUse({ width: 1280, height: 800 }),
    },
  ],
  // If `npm run dev` isn't already running, Playwright will start it.
  webServer: process.env.E2E_NO_SERVER
    ? undefined
    : {
        command: 'npm run dev',
        url: BASE,
        reuseExistingServer: true,
        timeout: 60_000,
      },
});
