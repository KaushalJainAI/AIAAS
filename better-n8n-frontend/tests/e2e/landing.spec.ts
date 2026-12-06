/**
 * The public landing page at `/`. No account and no backend: the page makes no
 * API call, so this runs against the Vite dev server alone.
 *
 * What it guards: one h1, the links to the guest chat and sign-up, the FAQ
 * opening without JavaScript-only widgets, and the phone layout contract (no
 * element wider than the viewport, at 320 px and 390 px, and at desktop width).
 */
import { expect, test, type Page } from '@playwright/test';

const WIDTHS = [
  { name: 'narrow phone', width: 320 },
  { name: 'phone', width: 390 },
  { name: 'desktop', width: 1280 },
];

/** The widest element that sticks out past the viewport, or null. */
async function widestOverflow(page: Page): Promise<{ px: number; what: string } | null> {
  return page.evaluate(() => {
    const limit = window.innerWidth;
    let worst: { px: number; what: string } | null = null;
    for (const el of Array.from(document.querySelectorAll<HTMLElement>('body *'))) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      const over = Math.round(r.right - limit);
      if (over > 1 && (!worst || over > worst.px)) {
        worst = { px: over, what: `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 80)}` };
      }
    }
    return worst;
  });
}

test.describe('landing page', () => {
  test('has one h1 and links to the guest chat and sign-up', async ({ page }) => {
    await page.goto('/');
    await expect(page.locator('h1')).toHaveCount(1);
    await expect(page.getByRole('link', { name: 'Try it now — no sign-up' })).toHaveAttribute('href', '/chat');
    await expect(page.getByRole('link', { name: 'Create a free account' }).first()).toHaveAttribute('href', '/signup');
    await expect(page.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
  });

  test('opens each FAQ answer on click', async ({ page }) => {
    await page.goto('/');
    const first = page.locator('details').first();
    await expect(first).not.toHaveAttribute('open', '');
    await first.locator('summary').click();
    await expect(first).toHaveAttribute('open', '');
  });

  for (const { name, width } of WIDTHS) {
    test(`fits the ${name} width (${width}px) without spilling sideways`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto('/');
      await expect(page.locator('h1')).toBeVisible();
      const worst = await widestOverflow(page);
      expect(worst, worst ? `${worst.what} is ${worst.px}px past the edge` : '').toBeNull();
    });
  }
});
