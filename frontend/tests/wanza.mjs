// End-to-end checks for the dedicated loopback fixture only.
import { chromium } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
const origin = 'http://127.0.0.1:47593';
const folder = 'test-results/company';
if (!process.env.WANZA_PASSWORD || process.env.COOP_DISPOSABLE !== 'yes')
  throw Error('Use the Wanza launcher');
await mkdir(folder, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome' });
const failures = [];
try {
  for (const role of ['officer', 'treasurer', 'auditor', 'cashier', 'member']) {
    const page = await browser.newPage({
      viewport: { width: role === 'member' ? 390 : 1440, height: 970 },
    });
    page.setDefaultTimeout(12000);
    page.on('pageerror', (e) => failures.push(role + ' ' + e.message));
    page.on('response', (r) => {
      if (r.status() >= 400) failures.push(role + ' ' + r.status() + ' ' + new URL(r.url()).pathname);
    });
    await page.goto(origin + '/login');
    await page.fill('#username', 'demo' + role);
    await page.fill('#password', process.env.WANZA_PASSWORD);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.waitForURL(/\/(dashboard|member-portal|portal)$/);
    await page.waitForLoadState('networkidle');
    const goto = async (path) => {
      await page.goto(origin + path, { waitUntil: 'networkidle' });
    };
    const shot = async (tag) => {
      const diff = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (diff > 2) failures.push(role + ' overflow ' + tag);
      await page.screenshot({ path: folder + '/' + role + '-' + tag + '.png' });
    };
    if (role === 'member') {
      await goto('/member-portal');
      await page.getByText(/Scheduled shortfall/).waitFor();
      await shot('member');
    }
    await goto('/enterprise');
    const tab = async (name) => {
      await page.locator('nav.book-nav').getByRole('button', { name, exact: true }).click();
      await page.waitForLoadState('networkidle');
    };
    if (['member', 'cashier'].includes(role)) {
      if (await page.locator('nav.book-nav').getByText('Register').count())
        throw Error('Financial screen exposed');
      if (role === 'cashier') await page.getByText('Daily cash count').waitFor();
      await tab('Assignments');
    } else {
      await page.getByText('4,136,832.00', { exact: true }).first().waitFor();
      await shot('outlook');
      await tab('Register');
      await page
        .getByText(/Lighting supplier/)
        .first()
        .waitFor();
      if (role === 'officer') {
        await page.getByText('Read an invoice', { exact: false }).first().click();
        await page.getByLabel('Invoice text').fill('Invoice # ABC123\nTotal ETB 1,234.50');
        await page.getByRole('button', { name: 'Check and fill draft' }).click();
        if ((await page.locator('input[name=amount]').inputValue()) !== '1234.50')
          throw Error('Invoice parsing failed');
        const xml =
          '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"><ID>WZ-11</ID><IssueDate>2026-01-01</IssueDate><DocumentCurrencyCode>ETB</DocumentCurrencyCode><LegalMonetaryTotal><LineExtensionAmount currencyID="ETB">125</LineExtensionAmount><TaxInclusiveAmount currencyID="ETB">125</TaxInclusiveAmount><PayableAmount currencyID="ETB">125</PayableAmount></LegalMonetaryTotal><InvoiceLine><LineExtensionAmount currencyID="ETB">125</LineExtensionAmount></InvoiceLine></Invoice>';
        await page.getByLabel('Invoice text').fill(xml);
        await page.getByRole('button', { name: 'Check and fill draft' }).click();
        if ((await page.locator('input[name=amount]').inputValue()) !== '125')
          throw Error('UBL parsing failed');
        await page.getByLabel('Invoice text').fill(xml.replace('>125<', '>100<'));
        await page.getByRole('button', { name: 'Check and fill draft' }).click();
        await page.getByText('Invoice line totals do not reconcile.').waitFor();
      }
      await tab('Setup');
      await page
        .getByText(/Addis Ababa · ETB/)
        .first()
        .waitFor();
      if (role === 'officer') {
        await tab('Reports');
        await page.getByRole('button', { name: 'Run report' }).click();
        await page.getByText('Export JSON').waitFor();
        await shot('report');
        await tab('Sites');
        await page.locator('.floor-canvas button').first().waitFor();
        await shot('floor');
        await tab('Liquidity');
        await page.locator('.cash-week').first().waitFor();
        if ((await page.locator('.cash-week').count()) !== 13) throw Error('Liquidity horizon');
        await shot('liquidity');
        await tab('Field work');
        await page.locator('select[name=target] option').nth(1).waitFor({ state: 'attached' });
        await page.setViewportSize({ width: 390, height: 890 });
        for (const name of ['Sites', 'Liquidity', 'Outlook', 'Setup', 'Reports']) {
          await tab(name);
          await shot('mobile-' + name);
        }
      }
      if (role === 'auditor') {
        await tab('Operations');
        await page.getByText(/Audit checks/).waitFor();
        await shot('checks');
      }
    }
    console.log(role, 'checked');
    await page.close();
  }
  if (failures.length) throw Error(failures.join(', '));
} finally {
  await browser.close();
}
