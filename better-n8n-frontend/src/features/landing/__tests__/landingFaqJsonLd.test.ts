/**
 * index.html repeats the landing page's words for crawlers, so they must not drift.
 *
 * Two copies exist on purpose: the page renders `content.ts`, and index.html
 * carries (a) the FAQ as FAQPage JSON-LD, which Google compares with what the
 * page shows, and (b) a static block inside #root with the hero and features.
 * This test reads index.html as text and fails when either copy disagrees with
 * `content.ts`, so a change to one place has to be made in the other too.
 */
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

import { LANDING_FAQ, LANDING_FEATURES, LANDING_HERO } from '../content';

const here = dirname(fileURLToPath(import.meta.url));
// src/features/landing/__tests__ -> the frontend root
const html = readFileSync(resolve(here, '../../../../index.html'), 'utf8');

/** Every node of every `application/ld+json` script in index.html. */
function jsonLdNodes(source: string): Record<string, unknown>[] {
  const nodes: Record<string, unknown>[] = [];
  for (const match of source.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)) {
    const doc = JSON.parse(match[1]) as Record<string, unknown>;
    const graph = Array.isArray(doc['@graph']) ? (doc['@graph'] as Record<string, unknown>[]) : [doc];
    nodes.push(...graph);
  }
  return nodes;
}

/** The static block: everything inside `<div id="root">`. */
function staticBlock(source: string): string {
  const start = source.indexOf('<div id="root">');
  const end = source.indexOf('</body>');
  expect(start, 'index.html has a <div id="root">').toBeGreaterThan(-1);
  return source.slice(start, end);
}

describe('index.html FAQPage JSON-LD', () => {
  it('has exactly one FAQPage node', () => {
    const faqs = jsonLdNodes(html).filter((node) => node['@type'] === 'FAQPage');
    expect(faqs).toHaveLength(1);
  });

  it('lists the same questions and answers as the landing page, in the same order', () => {
    const faq = jsonLdNodes(html).find((node) => node['@type'] === 'FAQPage');
    expect(faq?.mainEntity).toEqual(
      LANDING_FAQ.map((item) => ({
        '@type': 'Question',
        name: item.question,
        acceptedAnswer: { '@type': 'Answer', text: item.answer },
      })),
    );
  });
});

describe('index.html static block', () => {
  const block = staticBlock(html);

  it('has the landing page h1, and only one h1', () => {
    expect(block).toContain(`<h1>${LANDING_HERO.title}</h1>`);
    expect(block.match(/<h1[\s>]/g)).toHaveLength(1);
  });

  it('has the landing page sub-line', () => {
    expect(block).toContain(`<p>${LANDING_HERO.subtitle}</p>`);
  });

  it.each(LANDING_FEATURES.map((f) => [f.title, f.body]))('has the feature "%s"', (title, body) => {
    expect(block).toContain(`<h3>${title}</h3>`);
    expect(block).toContain(`<p>${body}</p>`);
  });
});
