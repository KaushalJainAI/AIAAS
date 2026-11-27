/**
 * `/` for a visitor with no account: the public face of AIAAS.
 *
 * Rendered directly (not lazily) because it is the entry page: the first paint
 * and the crawler both need it at once. It makes no API call and imports
 * nothing heavy. The words live in `content.ts`; `index.html` repeats the
 * important ones for crawlers that do not run JavaScript.
 *
 * Colour follows the app's rule: teal is what you did, violet is what an agent
 * did on its own, amber is what waits for you. The chat preview below uses
 * exactly those three.
 */
import type { LucideIcon } from 'lucide-react';
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  FileText,
  FlaskConical,
  MessageSquare,
  Plug,
  Presentation,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import { cn } from '@/lib/utils';

import {
  LANDING_FAQ,
  LANDING_FEATURES,
  LANDING_HERO,
  LANDING_STEPS,
  LANDING_TEMPLATES,
  type FeatureId,
} from './content';

const FOCUS =
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background';

/* Links styled as buttons. `Button` renders a <button>, and these must be real
   links (they navigate). Same height, radius and weight as Button. */
const PRIMARY_LINK = `inline-flex h-11 items-center justify-center gap-2 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90 ${FOCUS}`;
const OUTLINE_LINK = `inline-flex h-11 items-center justify-center gap-2 rounded-md border border-border bg-card px-5 text-sm font-semibold text-foreground transition-colors hover:bg-secondary ${FOCUS}`;
const GHOST_LINK = `inline-flex h-11 items-center rounded-md px-3 text-sm font-semibold text-foreground transition-colors hover:bg-secondary ${FOCUS}`;
const SECTION_LINK = `rounded-sm text-sm text-muted-foreground transition-colors hover:text-foreground ${FOCUS}`;

const FEATURE_ICONS: Record<FeatureId, LucideIcon> = {
  delegate: MessageSquare,
  agents: ShieldCheck,
  files: FileText,
  connectors: Plug,
  schedules: CalendarClock,
  evals: FlaskConical,
  sandbox: Terminal,
  documents: Presentation,
};

function Brand() {
  return (
    <Link
      to="/"
      aria-label="AIAAS home"
      className={cn('inline-flex items-center gap-2 rounded-md text-[15px] font-semibold', FOCUS)}
    >
      <img src="/logo.svg" alt="" width={28} height={28} className="h-7 w-7" />
      AIAAS
    </Link>
  );
}

function Header() {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-1 px-[16px] py-1 md:px-8">
        <div className="flex min-h-11 flex-1 items-center md:flex-none">
          <Brand />
        </div>
        <div className="flex items-center gap-1 md:order-last md:ml-auto">
          <Link to="/login" className={GHOST_LINK}>
            Sign in
          </Link>
          <Link to="/signup" className={cn(PRIMARY_LINK, 'h-11 px-4')}>
            Get started free
          </Link>
        </div>
        <nav aria-label="Page sections" className="order-last w-full pb-1 md:order-none md:w-auto md:pb-0">
          <ul className="flex flex-wrap items-center gap-x-6 gap-y-1">
            <li>
              <a href="#features" className={SECTION_LINK}>
                Features
              </a>
            </li>
            <li>
              <a href="#how-it-works" className={SECTION_LINK}>
                How it works
              </a>
            </li>
            <li>
              <a href="#faq" className={SECTION_LINK}>
                FAQ
              </a>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}

/** A decorative picture of one chat turn. Pure markup: no screenshot, no image. */
function ChatPreview() {
  return (
    <div
      aria-hidden="true"
      className="min-w-0 rounded-md border border-border bg-card p-4 shadow-sm md:p-5"
    >
      <div className="flex items-center justify-between border-b border-border pb-3 text-xs text-muted-foreground">
        <span className="font-mono">Chat</span>
        <span>Working</span>
      </div>

      <div className="mt-4 space-y-4 text-sm">
        <p className="ml-auto max-w-[88%] rounded-md border border-primary-line bg-primary-subtle px-3 py-2 text-foreground">
          Every Monday, check which invoices are overdue and chase the late ones.
        </p>

        <div className="max-w-[96%] space-y-3">
          <p className="text-foreground">
            I will read the invoices myself and give the reminders to an agent.
          </p>
          <ol className="space-y-1.5 text-muted-foreground">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
              Read the open invoices in Google Drive
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-[5px] h-3 w-3 shrink-0 rounded-sm border border-border-strong" />
              Draft a reminder for each late invoice
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-[5px] h-3 w-3 shrink-0 rounded-sm border border-border-strong" />
              Run it every Monday
            </li>
          </ol>

          <div className="flex flex-wrap gap-2">
            <span className="inline-flex items-center rounded-md border border-agent-line bg-agent-subtle px-2.5 py-1 text-xs font-semibold text-agent">
              Delegated to Invoice chaser
            </span>
            <span className="inline-flex items-center rounded-md border border-warning/40 bg-warning-subtle px-2.5 py-1 text-xs font-semibold text-warning">
              Waiting for your approval: send the reminders
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

function Hero() {
  return (
    <section
      aria-labelledby="hero-heading"
      className="mx-auto grid w-full max-w-6xl gap-10 px-[16px] pb-16 pt-12 md:grid-cols-[1.05fr_1fr] md:items-center md:gap-12 md:px-8 md:pb-24 md:pt-20"
    >
      <div className="min-w-0">
        <p className="label-mono text-primary">Early access</p>
        <h1
          id="hero-heading"
          className="mt-3 text-[2rem] font-bold leading-[1.15] tracking-tight text-foreground md:text-[2.75rem]"
        >
          {LANDING_HERO.title}
        </h1>
        <p className="mt-5 text-[17px] leading-relaxed text-muted-foreground">{LANDING_HERO.subtitle}</p>

        <div className="mt-8 flex flex-col gap-3 sm:flex-row">
          <Link to="/chat" className={PRIMARY_LINK}>
            Try it now — no sign-up
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link to="/signup" className={OUTLINE_LINK}>
            Create a free account
          </Link>
        </div>
        <p className="mt-4 text-[13px] text-muted-foreground">
          Guest chat has no tools and a rate limit. An account adds your files, agents and connectors.
        </p>
      </div>

      <ChatPreview />
    </section>
  );
}

function Features() {
  return (
    <section id="features" aria-labelledby="features-heading" className="scroll-mt-16 border-t border-border">
      <div className="mx-auto w-full max-w-6xl px-[16px] py-16 md:px-8 md:py-24">
        <h2 id="features-heading" className="text-2xl font-bold tracking-tight md:text-[2rem]">
          Features
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          One assistant, the agents it hands work to, and the records that show what they did.
        </p>
        <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {LANDING_FEATURES.map((feature) => {
            const Icon = FEATURE_ICONS[feature.id];
            return (
              <li key={feature.id} className="min-w-0 rounded-md border border-border bg-card p-5">
                <span className="flex h-9 w-9 items-center justify-center rounded-md border border-border bg-secondary">
                  <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-[15px] font-semibold text-foreground">{feature.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{feature.body}</p>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}

function HowItWorks() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-heading"
      className="scroll-mt-16 border-t border-border bg-secondary/40"
    >
      <div className="mx-auto w-full max-w-6xl px-[16px] py-16 md:px-8 md:py-24">
        <h2 id="how-heading" className="text-2xl font-bold tracking-tight md:text-[2rem]">
          How it works
        </h2>
        <ol className="mt-10 grid gap-8 md:grid-cols-3 md:gap-6">
          {LANDING_STEPS.map((step, index) => (
            <li key={step.title} className="min-w-0">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 items-center justify-center rounded-md border border-primary-line bg-primary-subtle text-sm font-semibold text-primary"
              >
                {index + 1}
              </span>
              <h3 className="mt-4 text-[17px] font-semibold text-foreground">{step.title}</h3>
              <p className="mt-2 leading-relaxed text-muted-foreground">{step.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Templates() {
  return (
    <section aria-labelledby="templates-heading" className="border-t border-border">
      <div className="mx-auto w-full max-w-6xl px-[16px] py-16 md:px-8 md:py-24">
        <h2 id="templates-heading" className="text-2xl font-bold tracking-tight md:text-[2rem]">
          Start from a template
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Templates are ready-made agents with a tested brief, tools and approval settings. Installing one needs a
          free account.
        </p>
        <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {LANDING_TEMPLATES.map((template) => (
            <li key={template.name} className="flex min-w-0 flex-col rounded-md border border-border bg-card p-5">
              <h3 className="text-[15px] font-semibold text-foreground">{template.name}</h3>
              <p className="mt-2 flex-1 text-sm leading-relaxed text-muted-foreground">{template.body}</p>
              <Link
                to="/signup"
                className={cn(
                  'mt-4 inline-flex h-11 w-fit items-center gap-1.5 rounded-sm text-sm font-semibold text-primary hover:underline',
                  FOCUS,
                )}
              >
                Use {template.name}
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Faq() {
  return (
    <section id="faq" aria-labelledby="faq-heading" className="scroll-mt-16 border-t border-border bg-secondary/40">
      <div className="mx-auto w-full max-w-3xl px-[16px] py-16 md:px-8 md:py-24">
        <h2 id="faq-heading" className="text-2xl font-bold tracking-tight md:text-[2rem]">
          Questions
        </h2>
        <div className="mt-8 divide-y divide-border overflow-hidden rounded-md border border-border bg-card">
          {LANDING_FAQ.map((item) => (
            <details key={item.question} className="group px-5 py-4">
              <summary
                className={cn(
                  'flex min-h-11 cursor-pointer list-none items-center justify-between gap-4 rounded-sm text-[15px] font-semibold text-foreground [&::-webkit-details-marker]:hidden',
                  FOCUS,
                )}
              >
                {item.question}
                <ChevronDown
                  className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>
              <p className="mt-2 pb-1 text-sm leading-relaxed text-muted-foreground">{item.answer}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section aria-labelledby="cta-heading" className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-col items-start gap-6 px-[16px] py-16 md:flex-row md:items-center md:justify-between md:px-8 md:py-20">
        <div className="min-w-0">
          <h2 id="cta-heading" className="text-2xl font-bold tracking-tight md:text-[2rem]">
            See it work before you sign up
          </h2>
          <p className="mt-2 max-w-xl text-muted-foreground">
            The guest chat is the same assistant, without tools. An account unlocks agents, files and connectors.
          </p>
        </div>
        <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
          <Link to="/chat" className={OUTLINE_LINK}>
            Try the chat
          </Link>
          <Link to="/signup" className={PRIMARY_LINK}>
            Create a free account
          </Link>
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-[16px] py-8 md:flex-row md:items-center md:justify-between md:px-8">
        <p className="text-sm text-muted-foreground">© {new Date().getFullYear()} AIAAS</p>
        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <Link to="/privacy" className={SECTION_LINK}>
            Privacy
          </Link>
          <Link to="/terms" className={SECTION_LINK}>
            Terms
          </Link>
          <Link to="/chat" className={SECTION_LINK}>
            Try the chat
          </Link>
          <Link to="/login" className={SECTION_LINK}>
            Log in
          </Link>
          <Link to="/signup" className={SECTION_LINK}>
            Sign up
          </Link>
        </nav>
      </div>
    </footer>
  );
}

export default function LandingPage() {
  return (
    <div className="h-viewport overflow-y-auto bg-background text-foreground">
      <Header />
      <main id="main">
        <Hero />
        <Features />
        <HowItWorks />
        <Templates />
        <Faq />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
