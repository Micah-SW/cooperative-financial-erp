import { test, expect, type Page } from '@playwright/test';

async function signIn(page: Page, role = 'ADMIN') {
  const user = { role, username: 'fixture', full_name: 'Sample User' };
  const responses: Record<string, unknown> = {
    'auth/login': { access_token: 'fixture', user },
    'auth/me': user,
    members: { items: [], total: 0, pages: 0 },
    'reports/income-statement': {
      total_revenue: '75120.00',
      total_expense: '4300.00',
      net_surplus: '70820.00',
    },
    'reports/trial-balance': { is_balanced: false },
    'bank/suspense': [],
    'approvals/requests': [{ current_status: 'PENDING_L1' }],
    expenses: { items: [] },
    funds: ['Operating fund', 'Member savings', 'Capital projects'].map((name, i) => ({
      id: String(i),
      name,
      is_active: true,
      current_balance: ['25200.00', '118200.00', '75410.00'][i],
    })),
    transactions: [
      {
        id: '1',
        entry_date: '2026-12-22',
        source_type: 'CONTRIBUTION',
        description: 'December deposit',
        total_amount: '350.00',
        lines: [
          { id: 'line', account_name: 'Operating income', debit_amount: '0.00', credit_amount: '50.00' },
        ],
      },
    ],
  };
  await page.route('**/api/v1/**', (route) => {
    const key = new URL(route.request().url()).pathname.slice('/api/v1/'.length);
    return key in responses
      ? route.fulfill({ json: responses[key] })
      : route.fulfill({ status: 503, json: {} });
  });
  await page.goto('/login');
  await expect(page.locator('#password')).toHaveValue('');
  await page.locator('#username').fill('fixture');
  await page.locator('#password').fill('fixture');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
}

test('overview, journal inspection and session cleanup', async ({ page }, info) => {
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  await expect(page.getByText('Active members').locator('strong')).toHaveText('0');
  await expect(page.getByText('December deposit')).toBeVisible();
  await page.screenshot({ path: info.outputPath('overview.png') });
  await page.getByText('December deposit').click();
  await expect(page.getByRole('dialog')).toContainText('Operating income');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Sign Out' }).click();
  await expect(page.locator('#username')).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('coop_token'))).toBeNull();
});

test('sign-in at desktop and mobile sizes', async ({ page }, info) => {
  await page.goto('/login');
  await expect(page.getByText('Welcome back')).toBeVisible();
  await page.screenshot({ path: info.outputPath('login.png') });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: info.outputPath('mobile.png') });
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390);
  await page.getByRole('button', { name: 'አማርኛ' }).click();
  await expect(page.getByText('እንኳን ደህና መጡ')).toBeVisible();
});

test('member profile outage never renders sample holdings', async ({ page }) => {
  const directory: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/api/v1/members')) directory.push(r.url());
  });
  await signIn(page, 'MEMBER');
  await expect(page.getByText(/Member profile unavailable/)).toBeVisible();
  await expect(page.getByText(/60,000/)).toHaveCount(0);
  expect(directory).toHaveLength(0);
});

test('mobile navigation and account settings', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  await page.getByRole('button', { name: 'Account security' }).click();
  await expect(page.getByRole('dialog')).toContainText('Set up authenticator');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /toggle sidebar/i }).click();
  await expect(page.getByRole('link', { name: 'Members', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('aside')).not.toBeVisible();
});

test('two-step challenge preserves username and accepts a code', async ({ page }) => {
  await page.route('**/api/v1/auth/login', (route) =>
    route.fulfill({ status: 401, json: { detail: { error_code: 'MFA_REQUIRED' } } }),
  );
  await page.goto('/login');
  await page.locator('#username').fill('fixture');
  await page.locator('#password').fill('fixture');
  await page.locator('.enter').click();
  await expect(page.locator('#factor')).toBeFocused();
  await expect(page.locator('#username')).toHaveValue('fixture');
  await page.locator('#factor').fill('123456');
  await page.locator('.enter').click();
  await expect(page.getByRole('alert')).toContainText('Check your code');
});

test('directory export collects all pages and quotes text', async ({ page }) => {
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  const records = Array.from({ length: 101 }, (_, i) => ({
    id: String(i),
    member_number: 'MEM-' + i,
    full_name: 'Test Member ' + i,
    phone: '+251900000001',
    date_joined: '2024-02-01',
    current_share_count: 0,
    current_share_value: '0.00',
    status: 'ACTIVE',
  }));
  const pages: number[] = [];
  await page.route('**/api/v1/members?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const size = Number(params.get('per_page'));
    const number = Number(params.get('page') || 1);
    if (size === 100) pages.push(number);
    return route.fulfill({
      json: {
        items: records.slice((number - 1) * size, number * size),
        page: number,
        pages: Math.ceil(101 / size),
        total: 101,
        per_page: size,
      },
    });
  });
  await page.getByRole('link', { name: 'Members', exact: true }).click();
  await expect(page.getByText('Test Member 0', { exact: true })).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export member directory to CSV' }).click();
  const { readFile } = await import('node:fs/promises');
  const csv = await readFile(await (await download).path(), 'utf8');
  expect(csv).toContain('Test Member 100');
  expect(csv).toContain("'+251900000001");
  expect(pages).toEqual([1, 2]);
});
