/**
 * The bug reporter for a flows run: writes `BUGS.md` at the repo root of the
 * frontend (`better-n8n-frontend/BUGS.md`, gitignored — it is a run artifact,
 * uploaded by CI, never committed).
 *
 * One section per problem, newest run last? No: the file is rewritten each
 * run, so it always describes the run that produced it. Each entry carries
 * what a person needs to act without opening Playwright: the flow, its
 * viewport project, the steps (test annotations / steps when present, else
 * the test's own title path), expected vs actual (the error message), the
 * video file name when one was recorded, and a link to the OPEN_WORK line
 * for a `test.fail()` (the annotation the spec added, when it did).
 *
 * `test.fail()` tests that fail as expected are the ordinary case — a known
 * bug recorded without breaking the build — so they are listed under
 * "Known bugs" with their OPEN_WORK reference; unexpected failures get
 * their own section with the error.
 */
import fs from 'node:fs'
import path from 'node:path'
import type { Reporter, TestCase, TestResult } from '@playwright/test/reporter'

interface BugEntry {
  title: string
  project: string
  kind: 'known' | 'failed'
  expected: string
  actual: string
  steps: string[]
  video: string | null
  openWork: string | null
}

function attachmentsOf(result: TestResult): { name: string; path?: string }[] {
  return result.attachments.map((a) => ({ name: a.name, path: a.path }))
}

function videoName(result: TestResult): string | null {
  const video = attachmentsOf(result).find((a) => a.name === 'video' && a.path)
  return video?.path ? path.basename(video.path) : null
}

function openWorkRef(test: TestCase): string | null {
  const hit = test.annotations.find((a) => a.type === 'open-work' || /OPEN_WORK/i.test(a.type))
  return hit?.description ?? null
}

function stepsOf(test: TestCase, result: TestResult): string[] {
  const steps: string[] = []
  const walk = (items: readonly { title: string; steps?: readonly unknown[] }[], depth: number) => {
    for (const item of items) {
      steps.push(`${'  '.repeat(depth)}- ${item.title}`)
      if (Array.isArray(item.steps)) {
        walk(item.steps as typeof items, depth + 1)
      }
    }
  }
  walk(result.steps as never, 0)
  if (steps.length === 0) steps.push(`- ${test.titlePath().slice(1).join(' › ')}`)
  return steps
}

export default class BugsReporter implements Reporter {
  private entries: BugEntry[] = []
  private readonly outFile: string

  constructor(options: { outFile?: string } = {}) {
    this.outFile = options.outFile ?? path.join(process.cwd(), 'BUGS.md')
  }

  onTestEnd(test: TestCase, result: TestResult): void {
    const isExpectedFailure = test.expectedStatus === 'failed'
    const failed =
      result.status === 'failed' ||
      result.status === 'timedOut' ||
      result.status === 'interrupted'
    if (!failed) return

    const error = result.error
    this.entries.push({
      title: test.titlePath().slice(1).join(' › '),
      project: test.projectName ?? '',
      kind: isExpectedFailure ? 'known' : 'failed',
      expected: isExpectedFailure
        ? 'The flow works (marked test.fail until the linked bug is fixed).'
        : 'The flow works as written.',
      actual: error?.message?.split('\n')[0] ?? `status: ${result.status}`,
      steps: stepsOf(test, result),
      video: videoName(result),
      openWork: openWorkRef(test),
    })
    // A test.fail() that PASSES is news too (the bug may be fixed): handled
    // in onEnd via the project's unexpected results is overkill; the
    // summary line counts only recorded entries, and Playwright's own
    // output flags an unexpected pass loudly.
  }

  onEnd(): void {
    const known = this.entries.filter((e) => e.kind === 'known')
    const failed = this.entries.filter((e) => e.kind === 'failed')
    const lines: string[] = [
      '# Flow test bugs',
      '',
      `Run of ${new Date().toISOString()}: ${known.length} known bug(s) ` +
        `recorded as test.fail(), ${failed.length} unexpected failure(s).`,
      '',
    ]
    const section = (heading: string, list: BugEntry[]) => {
      if (list.length === 0) return
      lines.push(`## ${heading}`, '')
      for (const e of list) {
        lines.push(`### ${e.title} (${e.project})`, '')
        if (e.openWork) lines.push(`- OPEN_WORK: ${e.openWork}`)
        lines.push('- Steps:', ...e.steps)
        lines.push(`- Expected: ${e.expected}`)
        lines.push(`- Actual: ${e.actual}`)
        if (e.video) lines.push(`- Video: \`test-results/${e.video}\``)
        lines.push('')
      }
    }
    section('Known bugs (test.fail)', known)
    section('Unexpected failures', failed)
    if (this.entries.length === 0) lines.push('No bugs recorded. Every flow behaved as written.', '')
    fs.writeFileSync(this.outFile, lines.join('\n'))
  }
}
