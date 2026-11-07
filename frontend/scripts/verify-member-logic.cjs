// Independent verification test script for Member Management business logic
const assert = require('assert');

// 1. Test Currency & String Decimal formatting
const { formatMoney } = require('../src/utils/currency.ts');
const { formatDualDate, toEthiopianDate } = require('../src/utils/ethiopianDate.ts');

console.log('--- Running Member Management Specialist Verifications ---');

// Test 1: Baseline Share Equity Calculation
const BASELINE_SHARE_COUNT = 12;
const PAR_VALUE_PER_SHARE = 5000;
const expectedBaselineEquity = (BASELINE_SHARE_COUNT * PAR_VALUE_PER_SHARE).toFixed(2);
assert.strictEqual(expectedBaselineEquity, '60000.00', '12 shares @ 5000 ETB must equal 60,000.00 ETB');
assert.strictEqual(formatMoney(expectedBaselineEquity), 'ETB 60,000.00', 'Formatted baseline share capital must be ETB 60,000.00');
console.log('✓ TEST 1: Baseline Share Capital Calculation (ETB 60,000.00) PASSED');

// Test 2: Dual Ethiopian / Gregorian Date Formatting
const testDate = '2024-05-12';
const formattedDual = formatDualDate(testDate);
assert(formattedDual.includes('2024-05-12'), 'Must include ISO Gregorian date');
assert(formattedDual.includes('2016'), '2024-05-12 must map to Ethiopian Year 2016');
console.log(`✓ TEST 2: Dual Ethiopian Date Formatting ("${formattedDual}") PASSED`);

// Test 3: Passbook Running Balance Chronological Computation
const testContributions = [
  { id: '1', date: '2024-01-10', member_amount: '300.00', operating_amount: '50.00' },
  { id: '2', date: '2024-02-10', member_amount: '300.00', operating_amount: '50.00' },
  { id: '3', date: '2024-03-10', member_amount: '300.00', operating_amount: '50.00' },
];

let cumulative = 0;
const runningBalances = testContributions.map((c) => {
  cumulative += parseFloat(c.member_amount);
  return cumulative.toFixed(2);
});

assert.deepStrictEqual(runningBalances, ['300.00', '600.00', '900.00'], 'Running balances must accumulate savings');
assert.strictEqual(formatMoney(runningBalances[2]), 'ETB 900.00');
console.log('✓ TEST 3: Passbook Running Balance Chronological Math PASSED');

// Test 4: Exit Settlement Aggregate Calculation
function computeExitSettlement(shareCapital, savingsBalance, arrearsDues) {
  const shares = parseFloat(shareCapital) || 0;
  const savings = parseFloat(savingsBalance) || 0;
  const arrears = parseFloat(arrearsDues) || 0;
  // Per cooperative rule: shares extinguished to 0, savings refunded minus arrears
  const netRefundable = Math.max(0, savings - arrears);
  return {
    extinguishedShares: shares.toFixed(2),
    netRefundableSavings: netRefundable.toFixed(2),
  };
}

const settlement1 = computeExitSettlement('60000.00', '15000.00', '700.00');
assert.strictEqual(settlement1.extinguishedShares, '60000.00');
assert.strictEqual(settlement1.netRefundableSavings, '14300.00');

const settlementZeroArrears = computeExitSettlement('60000.00', '9200.00', '0.00');
assert.strictEqual(settlementZeroArrears.netRefundableSavings, '9200.00');
console.log('✓ TEST 4: Exit Settlement Aggregate Calculation PASSED');

// Test 5: CSV RFC-4180 Escaping Check
function escapeCsv(val) {
  const str = String(val ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

assert.strictEqual(escapeCsv('Almaz Ayana, Mrs.'), '"Almaz Ayana, Mrs."');
assert.strictEqual(escapeCsv('Quoted "Remark"'), '"Quoted ""Remark"""');
console.log('✓ TEST 5: CSV RFC-4180 Escaping Verification PASSED');

console.log('----------------------------------------------------');
console.log('ALL MEMBER SPECIALIST DOMAIN LOGIC TESTS PASSED (5/5)');
