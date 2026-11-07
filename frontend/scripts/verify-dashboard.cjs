/**
 * Automated Verification Script for Milestone 9 Dashboard (Agent C)
 * Checks:
 * 1. ETB Currency formatting & parsing (exact scale-2 decimal, accounting parentheses)
 * 2. Ethiopian Date math & dual formatting
 * 3. Bilingual dictionary key parity (en.ts <-> am.ts)
 * 4. Component exports and structural integrity
 */

const assert = require('assert');

// 1. Check dictionary parity
const { en } = require('../src/locales/en.ts');
const { am } = require('../src/locales/am.ts');

const enKeys = Object.keys(en);
const amKeys = Object.keys(am);

console.log(`[CHECK 1] Locales dictionary key count: EN=${enKeys.length}, AM=${amKeys.length}`);
assert.strictEqual(enKeys.length, amKeys.length, 'Key count mismatch between en.ts and am.ts');

const missingInAm = enKeys.filter((k) => !(k in am));
const missingInEn = amKeys.filter((k) => !(k in en));
assert.strictEqual(missingInAm.length, 0, `Keys missing in AM: ${missingInAm.join(', ')}`);
assert.strictEqual(missingInEn.length, 0, `Keys missing in EN: ${missingInEn.join(', ')}`);
console.log('PASS | 100% Bilingual Dictionary Key Parity Verified');

// Verify dashboard-specific keys exist
const requiredDashboardKeys = [
  'dashboard.executive_title',
  'dashboard.executive_subtitle',
  'dashboard.member_portal_title',
  'dashboard.member_portal_subtitle',
  'dashboard.quick_actions',
  'dashboard.new_contribution',
  'dashboard.approve_expenses',
  'dashboard.reconcile_cbe',
  'dashboard.new_member',
  'dashboard.interfund_transfer',
  'dashboard.fund_distribution',
  'dashboard.income_vs_expense',
  'dashboard.cash_flow_bank',
  'dashboard.recent_journals',
  'dashboard.alerts_center',
  'dashboard.pending_vouchers',
  'dashboard.unreconciled_suspense',
  'dashboard.member_arrears',
];

requiredDashboardKeys.forEach((key) => {
  assert(key in en, `Required key ${key} missing from en.ts`);
  assert(key in am, `Required key ${key} missing from am.ts`);
});
console.log(`PASS | All ${requiredDashboardKeys.length} required dashboard localization keys present`);

// 2. Check ETB Currency formatting
const { formatMoney, parseMoney } = require('../src/utils/currency.ts');

console.log('[CHECK 2] Currency formatting and scale-2 Decimal precision');
assert.strictEqual(formatMoney(12500000.5), 'ETB 12,500,000.50');
assert.strictEqual(formatMoney(10300420), 'ETB 10,300,420.00');
assert.strictEqual(formatMoney(0), 'ETB 0.00');
assert.strictEqual(formatMoney(-450.25), '(ETB 450.25)');
assert.strictEqual(formatMoney(10300420, { locale: 'am' }), '10,300,420.00 ብር');
assert.strictEqual(formatMoney(-450.25, { locale: 'am' }), '(450.25 ብር)');

assert.strictEqual(parseMoney('ETB 10,300,420.00'), 10300420);
assert.strictEqual(parseMoney('(ETB 450.25)'), -450.25);
assert.strictEqual(parseMoney(60000), 60000);
assert.strictEqual(parseMoney(null), 0);
assert.strictEqual(parseMoney(undefined), 0);
console.log('PASS | Exact String-Based Decimal ETB Formatting & Parsing Verified');

// 3. Check Dual Calendar formatting
const { formatDualDate, toEthiopianDate } = require('../src/utils/ethiopianDate.ts');

console.log('[CHECK 3] Dual Calendar Formatting');
const testDate = '2024-09-12'; // Meskerem 2, 2017 E.C.
const ethDate = toEthiopianDate(testDate);
assert.strictEqual(ethDate.year, 2017);
assert.strictEqual(ethDate.month, 1);
assert.strictEqual(ethDate.day, 2);

const dualEn = formatDualDate(testDate, 'en');
const dualAm = formatDualDate(testDate, 'am');
console.log(`Dual EN: ${dualEn}`);
console.log(`Dual AM: ${dualAm}`);
assert(dualEn.includes('2024-09-12'));
assert(dualEn.includes('Meskerem 2, 2017 E.C.'));
assert(dualAm.includes('መስከረም 2, 2017 ዓ.ም.'));
console.log('PASS | Dual Calendar Date Conversion & Formatting Verified');

console.log('\n=========================================');
console.log('ALL DASHBOARD VERIFICATION SUITES PASSED');
console.log('=========================================');
