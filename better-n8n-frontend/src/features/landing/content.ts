/**
 * The landing page's words, as plain data.
 *
 * No React and no icons in this file, so the SEO test can import it under
 * node. `index.html` repeats the hero, the features and the FAQ for crawlers
 * that do not run JavaScript; `__tests__/landingFaqJsonLd.test.ts` fails when
 * that copy and this file disagree, so change both together.
 *
 * Every claim here must be true of the app today. Source for each one: the
 * FEATURE_MAP.md section named in the comment, or the Terms and Privacy pages.
 * Plain ASCII apostrophes and ampersands are avoided in the copy the static
 * block mirrors, so the text can be compared as it is written.
 */

export const LANDING_HERO = {
  title: 'AI agents that plan, delegate and get work done',
  subtitle:
    'Ask the chat for an outcome. It plans the steps, does what it can itself, and hands the rest to agents you configure, with only the tools, files and approvals you allow.',
} as const;

export type FeatureId =
  | 'delegate'
  | 'agents'
  | 'files'
  | 'connectors'
  | 'schedules'
  | 'evals'
  | 'sandbox'
  | 'documents';

export interface LandingFeature {
  id: FeatureId;
  title: string;
  body: string;
}

/** FEATURE_MAP A2-A5 (chat and delegation), A17 and A18 (agents), A22 (schedules), A25, A42. */
export const LANDING_FEATURES: LandingFeature[] = [
  {
    id: 'delegate',
    title: 'A chat that delegates',
    body: 'The chat plans the work, reads and searches for you, and hands writing, sending and long jobs to agents you set up.',
  },
  {
    id: 'agents',
    title: 'Agents with permissions and approvals',
    body: 'Each agent has its own instructions, model and tool list. Anything that sends, deletes or changes data waits for your approval.',
  },
  {
    id: 'files',
    title: 'Files and knowledge bases',
    body: 'Upload documents, keep them in folders, and group them into knowledge bases the assistant can search by meaning and by keyword.',
  },
  {
    id: 'connectors',
    title: 'Connectors to the tools you use',
    body: 'Gmail, Google Drive, Sheets, Docs, Calendar and Notion, plus Slack and other messaging channels. Keys are encrypted at rest.',
  },
  {
    id: 'schedules',
    title: 'Schedules and webhooks',
    body: 'Run an agent on a cron schedule, or when an outside system calls its secret webhook URL, and read every run afterwards.',
  },
  {
    id: 'evals',
    title: 'Evals and run history with undo',
    body: 'Write test cases for an agent and have graders score its answers. Every run is kept turn by turn, and a reply or run can be undone.',
  },
  {
    id: 'sandbox',
    title: 'A secure code sandbox',
    body: 'Python and JavaScript that the assistant runs go to a separate, hardened sandbox, not to the web server.',
  },
  {
    id: 'documents',
    title: 'Documents, sheets and slides',
    body: 'Ask for a deck, a spreadsheet or a report and get a real file that opens in the built-in Docs, Sheets and Slides apps.',
  },
];

export interface LandingStep {
  title: string;
  body: string;
}

/** README.md: the chat, agents and control sections. */
export const LANDING_STEPS: LandingStep[] = [
  {
    title: 'Ask in chat',
    body: 'Describe the result you want. The chat reads your files and searches the web, and answers straight away when it can.',
  },
  {
    title: 'It plans and delegates',
    body: 'For bigger work it writes a plan and hands each part to an agent, which has only the tools it was given.',
  },
  {
    title: 'You approve what matters',
    body: 'Sending, deleting and other risky steps wait for your yes. Every run is recorded, so you can review it or undo its changes.',
  },
];

export interface LandingTemplate {
  name: string;
  body: string;
}

/**
 * A few entries from Backend/agents/gallery/ (name and tagline as written there).
 * Templates install into an account, so each one links to sign-up.
 */
export const LANDING_TEMPLATES: LandingTemplate[] = [
  { name: 'Invoice chaser', body: 'Says exactly who owes what, and prepares the chase.' },
  { name: 'Analyst', body: 'Cleans messy spreadsheets and returns a workbook with live formulas.' },
  { name: 'Deep research', body: 'Researches a topic across several angles and reports with sources.' },
  { name: 'Inbox triage', body: 'Sorts what arrived, drafts the replies, and says what needs you.' },
  { name: 'Document Q&A', body: 'Answers strictly from a knowledge base you choose, with quotes.' },
  { name: 'Weekly report', body: 'Runs every Monday morning and writes up what changed.' },
];

export interface LandingFaq {
  question: string;
  answer: string;
}

/**
 * Also written into index.html as FAQPage JSON-LD. Google asks that the
 * structured data match what the page shows, so the same strings go in both.
 */
export const LANDING_FAQ: LandingFaq[] = [
  {
    question: 'What is AIAAS?',
    answer:
      'AIAAS is a web app for building AI agents that do real work. You chat with an assistant that plans the work and hands parts of it to agents you configure. Each agent has its own instructions, model and set of allowed tools.',
  },
  {
    question: 'Is it free?',
    answer:
      'Creating an account is free and needs no card. The service is in early access, and each account has a usage allowance. The Terms of Service describe the rules.',
  },
  {
    question: 'Which AI models does it use?',
    answer:
      'Model calls go through OpenRouter by default, and you can pick the model for a chat or an agent. You can also add your own provider key in Credentials. Self-hosted installs can also run local models with Ollama.',
  },
  {
    question: 'Is my data safe?',
    answer:
      'API keys and connection tokens are encrypted at rest with AES and are never sent back to the browser. Code runs in a separate sandbox, and risky actions wait for your approval. The Privacy Policy says what is stored and who sees it.',
  },
  {
    question: 'Is there a mobile app?',
    answer:
      'The web app works in a phone browser and has a layout for small screens. A native Android and iOS app is being built, but it is not released yet.',
  },
  {
    question: 'Can I run it myself?',
    answer:
      'Yes. The repository includes a Docker Compose file for running it locally, and a deployment guide for production. Self-hosting needs an OpenRouter API key for the default model provider.',
  },
];
