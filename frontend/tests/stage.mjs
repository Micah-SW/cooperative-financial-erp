// Run only with the disposable PostgreSQL workspace fixture.
import { chromium } from '@playwright/test';
const origin = process.env.DRILL_ORIGIN || 'http://127.0.0.1:47591';
if (!/^http:\/\/127\.0\.0\.1:4759[12]$/.test(origin) || process.env.COOP_DISPOSABLE !== 'yes')
  throw Error('Requires disposable workspace');

const browser = await chromium.launch({ channel: 'chrome' });
const errors = [];
try {
  const page = await browser.newPage();
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + new URL(r.url()).pathname);
  });
  await page.goto(origin + '/login');
  await page.fill('#username', 'admin');
  await page.fill('#password', process.env.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.waitForURL('**/dashboard', { timeout: 8000 });
  const auth = await page.evaluate(() => sessionStorage.getItem('coop_token'));
  const request = async (method, path, params = {}, allowed = [200, 201]) => {
    const result = await page.request.fetch(origin + '/api/v1/' + path, {
      method,
      headers: { Authorization: 'Bearer ' + auth },
      ...params,
    });
    if (!allowed.includes(result.status()))
      throw Error(path + ' ' + result.status() + ' ' + (await result.text()).slice(0, 320));
    return result;
  };
  const post = async (path, data) => (await request('POST', path, { data })).json();
  const id = Date.now().toString();
  const date = '2026-12-17';
  const bank = await post('bank/accounts', {
    account_number: id,
    bank_name: 'Stage Bank',
    account_holder: 'Test Cooperative',
    branch: 'Central',
  });
  const file = {
    name: 'credits.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from('date,reference,amount\n' + date + ',DRILL' + id + ',350.00\n'),
  };
  const batch = await (
    await request('POST', 'bank/batches/upload', { multipart: { bank_account_id: bank.id, file } })
  ).json();
  const suggestions = await post('bank/batches/' + batch.id + '/match');
  if (suggestions.length !== 1) throw Error('Bank review');
  const meeting = await post('governance/meetings', {
    meeting_number: id,
    meeting_date: date,
    meeting_type: 'REGULAR_BOARD',
    location: 'Test hall',
    total_eligible_members: 8,
    members_present_count: 7,
    agenda: 'Invoice review',
    meeting_minutes: 'Reviewed invoice',
    presided_by: 'Test Chair',
  });
  const payload = 'Synthetic minutes ' + id;
  const doc = await (
    await request('POST', 'vault/upload', {
      multipart: {
        entity_type: 'MEETING_MINUTES',
        entity_id: meeting.id,
        file: { name: 'minutes.txt', mimeType: 'text/plain', buffer: Buffer.from(payload) },
      },
    })
  ).json();
  if ((await (await request('GET', 'vault/' + doc.id + '/download')).text()) !== payload)
    throw Error('Vault mismatch');
  const period = 'reviews?period=2026-12';
  const checklist = (await (await request('GET', period)).json()).items.find(
    (t) => t.key === 'close/2026-12/audit',
  );
  const results = await Promise.all(
    [1, 2].map(() =>
      request(
        'PUT',
        period,
        {
          data: {
            key: checklist.key,
            version: checklist.version,
            complete: true,
            evidence: 'vault/' + doc.id,
          },
        },
        [200, 409],
      ),
    ),
  );
  if (results.filter((r) => r.status() === 200).length !== 1) throw Error('Concurrent review conflict');
  const property = await post('properties', { name: 'Stage Centre ' + id, total_units: 1 });
  const unit = await post('properties/' + property.id + '/units', {
    unit_number: '101',
    monthly_rent: '500.00',
  });
  const lease = await post('leases', {
    rental_unit_id: unit.id,
    tenant_name: 'Stage Tenant',
    tenant_phone: '+251900000001',
    monthly_rent: '500.00',
    deposit_amount: '200.00',
    lease_start: date,
  });
  await post('leases/' + lease.id + '/security-deposit', {
    bank_account_id: bank.id,
    payment_date: date,
    bank_reference: 'DEP' + id,
  });
  const invoice = await post(
    'leases/' + lease.id + '/invoices/generate?period_label=2026-12&due_date=' + date,
  );
  const payment = {
    amount: '100.00',
    bank_reference: 'RENT' + id,
    bank_account_id: bank.id,
    payment_date: date,
  };
  const retries = await Promise.all(
    [1, 2].map(() =>
      request('POST', 'leases/invoices/' + invoice.id + '/pay', { data: payment }, [200, 422, 409]),
    ),
  );
  const history = await (await request('GET', 'leases/' + lease.id + '/invoices')).json();
  if (retries.filter((r) => r.status() === 200).length !== 1 || Number(history[0].paid_amount) !== 100)
    throw Error('Duplicate rent payment');
  console.log(
    'Verified bank, vault, review conflict, lease, deposit, invoice and concurrent payment retry',
  );
  const statement = await (await request('GET', 'reports/income-statement')).json();
  if (statement.total_revenue !== '100.00' || statement.daily.length !== 1 ||
      statement.daily[0].date !== date || statement.daily[0].revenue !== '100.00')
    throw Error('Rent receipt must appear once on its posting date');
  await page.getByLabel('Income period').selectOption('7');
  await page.getByLabel('Income period').selectOption('0');
  await page.getByRole('slider', { name: 'Running totals' }).waitFor({ timeout: 10000 });
  await page.getByRole('button', { name: 'View data' }).click();
  await page.locator('.period-table tr').filter({ hasText: date }).filter({ hasText: '100.00' }).waitFor();
  console.log('Verified daily revenue and dashboard data table against rent payment');
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 930 });
    await page.evaluate(
      (theme) => localStorage.setItem('coop_theme', theme),
      width === 390 ? 'dark' : 'light',
    );
    for (const slug of 'dashboard members approvals contributions bank-reconciliation properties leases projects expenses funds reports governance audit-logs settings'.split(
      ' ',
    )) {
      await page.goto(origin + '/' + slug, { waitUntil: 'networkidle' });
      const info = await page.evaluate(() => [
        document.querySelector('main h1')?.innerText,
        document.querySelector('main')?.scrollWidth - document.querySelector('main')?.clientWidth,
        document.documentElement.scrollWidth - innerWidth,
      ]);
      console.log(width, slug, info);
      if (!info[0] || info[1] > 2 || info[2] > 2 || new URL(page.url()).pathname !== '/' + slug)
        errors.push(width + ' ' + slug);
      await page.screenshot({ path: '../frontend/test-results/stage/' + width + '-' + slug + '.png' });
    }
  }
} finally {
  await browser.close();
  console.log(errors);
  if (errors.length) process.exitCode = 1;
}
