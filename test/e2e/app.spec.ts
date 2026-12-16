import { expect, test, type Page } from '@playwright/test';

// These tests assume a fresh database (the test compose file starts a new container).
// Tests run in file order and share state: the fresh-start test must run first.

async function waitForPrices(page: Page) {
  // The dot turns green once the EventSource opens; AAPL's price then replaces the placeholder.
  await expect(page.getByTestId('connection-status')).toHaveAttribute('data-status', 'connected', {
    timeout: 15_000,
  });
  await expect(page.getByTestId('price-AAPL')).not.toHaveText('--', { timeout: 15_000 });
}

test('fresh start shows default watchlist, $10k cash, and streaming prices', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  for (const t of ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'NVDA', 'META', 'JPM', 'V', 'NFLX']) {
    await expect(page.getByTestId(`watchlist-row-${t}`)).toBeVisible();
  }
  await expect(page.getByTestId('cash-balance')).toHaveText('$10,000.00');
  await expect(page.getByText('No positions')).toBeVisible();
});

test('add and remove a watchlist ticker', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  await page.getByLabel('Add ticker to watchlist').fill('pypl');
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByTestId('watchlist-row-PYPL')).toBeVisible();

  await page.getByTestId('watchlist-row-PYPL').hover();
  await page.getByRole('button', { name: 'Remove PYPL' }).click();
  await expect(page.getByTestId('watchlist-row-PYPL')).toHaveCount(0);
});

test('buy shares: cash decreases and position appears', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  await page.getByLabel('Trade ticker').fill('AAPL');
  await page.getByLabel('Trade quantity').fill('5');
  await page.getByRole('button', { name: 'Buy' }).click();

  await expect(page.getByRole('cell', { name: 'AAPL' })).toBeVisible();
  await expect(page.getByTestId('cash-balance')).not.toHaveText('$10,000.00');
});

test('sell shares: position disappears after selling it all', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  await page.getByLabel('Trade ticker').fill('MSFT');
  await page.getByLabel('Trade quantity').fill('2');
  await page.getByRole('button', { name: 'Buy' }).click();
  await expect(page.getByRole('cell', { name: 'MSFT' })).toBeVisible();

  await page.getByLabel('Trade quantity').fill('2');
  await page.getByRole('button', { name: 'Sell' }).click();
  await expect(page.getByRole('cell', { name: 'MSFT' })).toHaveCount(0);
});

test('AI chat (mocked) executes a trade shown inline', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  await page.getByLabel('Chat message').fill('Please buy 10 AAPL for me');
  await page.getByRole('button', { name: 'Send' }).click();

  await expect(page.getByText('I suggest buying 10 AAPL at market.')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/BUY 10 AAPL awaiting your confirmation/)).toBeVisible();
  // A pending trade must not move cash.
  const cashBefore = (await page.getByTestId('cash-balance').textContent()) ?? '';
  await expect(page.getByTestId('cash-balance')).toHaveText(cashBefore);

  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page.getByText(/BUY 10 AAPL @/)).toBeVisible();
  await expect(page.getByTestId('cash-balance')).not.toHaveText(cashBefore);
  await expect(page.getByRole('cell', { name: 'AAPL' })).toBeVisible();
});

test('SSE resilience: status turns yellow when the stream drops, then green again', async ({ page }) => {
  await page.goto('/');
  await waitForPrices(page);
  const status = page.getByTestId('connection-status');

  // Abort every stream request while the route is active; EventSource keeps retrying.
  await page.route('**/api/stream/prices', (route) => route.abort());
  await page.reload();
  await expect(status).toHaveAttribute('data-status', 'reconnecting', { timeout: 15_000 });
  await page.waitForTimeout(5_000);

  await page.unroute('**/api/stream/prices');
  await expect(status).toHaveAttribute('data-status', 'connected', { timeout: 20_000 });
});
