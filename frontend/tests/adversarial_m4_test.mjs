import {
  gregorianToJDN,
  jdnToEthiopian,
  ethiopianToJDN,
  jdnToGregorian,
  toEthiopianDate,
  toGregorianISO,
  toGeezNumeral,
  formatDualDate,
  ETHIOPIAN_MONTHS,
} from '../src/utils/ethiopianDate.ts';

import { formatMoney, formatETB, parseMoney } from '../src/utils/currency.ts';

console.log('====================================================');
console.log('EMPIRICAL CHALLENGER M4-2 ADVERSARIAL TEST SUITE');
console.log('====================================================\n');

let totalTests = 0;
let passedTests = 0;
let failedTests = 0;

function assert(condition, testName, details = '') {
  totalTests++;
  if (condition) {
    passedTests++;
    console.log(`[PASS] ${testName}`);
  } else {
    failedTests++;
    console.error(`[FAIL] ${testName}: ${details}`);
  }
}

// -----------------------------------------------------------
// SUITE 1: Ethiopian Calendar Conversions & Invariants
// -----------------------------------------------------------
console.log('\n--- SUITE 1: Ethiopian Calendar Conversions ---');

// 1.1 Meskerem 1 (New Year) Conversions
const newYearTests = [
  { greg: '2020-09-11', eth: { year: 2013, month: 1, day: 1 }, desc: 'New Year 2013 (common)' },
  { greg: '2021-09-11', eth: { year: 2014, month: 1, day: 1 }, desc: 'New Year 2014 (common)' },
  { greg: '2022-09-11', eth: { year: 2015, month: 1, day: 1 }, desc: 'New Year 2015 (common)' },
  { greg: '2023-09-12', eth: { year: 2016, month: 1, day: 1 }, desc: 'New Year 2016 (following leap year 2015 with Pagume 6)' },
  { greg: '2024-09-11', eth: { year: 2017, month: 1, day: 1 }, desc: 'New Year 2017 (common)' },
  { greg: '2025-09-11', eth: { year: 2018, month: 1, day: 1 }, desc: 'New Year 2018 (common)' },
  { greg: '2026-09-11', eth: { year: 2019, month: 1, day: 1 }, desc: 'New Year 2019 (common)' },
  { greg: '2027-09-12', eth: { year: 2020, month: 1, day: 1 }, desc: 'New Year 2020 (following leap year 2019 with Pagume 6)' },
];

for (const tc of newYearTests) {
  const actualEth = toEthiopianDate(tc.greg);
  assert(
    actualEth.year === tc.eth.year &&
    actualEth.month === tc.eth.month &&
    actualEth.day === tc.eth.day,
    `New Year forward conversion: ${tc.desc} (${tc.greg})`,
    `Expected ${JSON.stringify(tc.eth)}, got ${JSON.stringify(actualEth)}`
  );

  const actualGreg = toGregorianISO(tc.eth.year, tc.eth.month, tc.eth.day);
  assert(
    actualGreg === tc.greg,
    `New Year reverse conversion: ${tc.desc} (${tc.eth.year}-01-01 -> ${tc.greg})`,
    `Expected ${tc.greg}, got ${actualGreg}`
  );
}

// 1.2 Leap Years: Pagume 5 vs Pagume 6
console.log('\n--- SUITE 1.2: Pagume Leap Year (5 vs 6 Days) ---');

// Ethiopian 2015 was a leap year (2015 % 4 === 3) -> Pagume has 6 days
// Pagume 5, 2015 = 2023-09-10
// Pagume 6, 2015 = 2023-09-11
// Meskerem 1, 2016 = 2023-09-12
const p5_2015 = toEthiopianDate('2023-09-10');
assert(
  p5_2015.year === 2015 && p5_2015.month === 13 && p5_2015.day === 5,
  '2023-09-10 is Pagume 5, 2015',
  JSON.stringify(p5_2015)
);

const p6_2015 = toEthiopianDate('2023-09-11');
assert(
  p6_2015.year === 2015 && p6_2015.month === 13 && p6_2015.day === 6,
  '2023-09-11 is Pagume 6, 2015 (Leap Day)',
  JSON.stringify(p6_2015)
);

assert(
  toGregorianISO(2015, 13, 5) === '2023-09-10',
  'toGregorianISO(2015, 13, 5) returns 2023-09-10',
  toGregorianISO(2015, 13, 5)
);

assert(
  toGregorianISO(2015, 13, 6) === '2023-09-11',
  'toGregorianISO(2015, 13, 6) returns 2023-09-11',
  toGregorianISO(2015, 13, 6)
);

// Ethiopian 2016 was a common year (2016 % 4 === 0) -> Pagume has 5 days
// Pagume 5, 2016 = 2024-09-10
// Meskerem 1, 2017 = 2024-09-11
const p5_2016 = toEthiopianDate('2024-09-10');
assert(
  p5_2016.year === 2016 && p5_2016.month === 13 && p5_2016.day === 5,
  '2024-09-10 is Pagume 5, 2016',
  JSON.stringify(p5_2016)
);

const mesk1_2017 = toEthiopianDate('2024-09-11');
assert(
  mesk1_2017.year === 2017 && mesk1_2017.month === 1 && mesk1_2017.day === 1,
  '2024-09-11 is Meskerem 1, 2017 (no Pagume 6 in 2016)',
  JSON.stringify(mesk1_2017)
);

// Ethiopian 2019 will be a leap year (2019 % 4 === 3) -> Pagume has 6 days
// Pagume 5, 2019 = 2027-09-10
// Pagume 6, 2019 = 2027-09-11
// Meskerem 1, 2020 = 2027-09-12
const p5_2019 = toEthiopianDate('2027-09-10');
assert(
  p5_2019.year === 2019 && p5_2019.month === 13 && p5_2019.day === 5,
  '2027-09-10 is Pagume 5, 2019',
  JSON.stringify(p5_2019)
);

const p6_2019 = toEthiopianDate('2027-09-11');
assert(
  p6_2019.year === 2019 && p6_2019.month === 13 && p6_2019.day === 6,
  '2027-09-11 is Pagume 6, 2019 (Leap Day)',
  JSON.stringify(p6_2019)
);

// 1.3 29,585 Day Continuous Round-Trip Verification (1970 - 2050)
console.log('\n--- SUITE 1.3: Continuous Daily Bi-Directional Stress Test (1970 - 2050) ---');
let roundTripErrors = 0;
const start = new Date(1970, 0, 1);
const end = new Date(2050, 11, 31);
let testDaysCount = 0;

for (let d = new Date(start); d <= end; d.setDate(d.getDate() + 1)) {
  testDaysCount++;
  const y = d.getFullYear();
  const m = d.getMonth() + 1;
  const day = d.getDate();
  const iso = `${y}-${String(m).padStart(2, '0')}-${String(day).padStart(2, '0')}`;

  const eth = toEthiopianDate(iso);
  const backIso = toGregorianISO(eth.year, eth.month, eth.day);
  if (backIso !== iso) {
    roundTripErrors++;
  }
}

assert(
  roundTripErrors === 0,
  `Complete 29,585-day round-trip verification (1970-2050): ${testDaysCount} days checked`,
  `${roundTripErrors} errors found`
);

// 1.4 Ge'ez Numerals Formatting across small and large numbers
console.log('\n--- SUITE 1.4: Ge\'ez Numerals Formatting ---');
const geezTestCases = [
  [1, '፩'],
  [2, '፪'],
  [3, '፫'],
  [4, '፬'],
  [5, '፭'],
  [6, '፮'],
  [7, '፯'],
  [8, '፰'],
  [9, '፱'],
  [10, '፲'],
  [11, '፲፩'],
  [12, '፲፪'],
  [18, '፲፰'],
  [20, '፳'],
  [25, '፳፭'],
  [30, '፴'],
  [40, '፵'],
  [50, '፶'],
  [60, '፷'],
  [70, '፸'],
  [80, '፹'],
  [90, '፺'],
  [99, '፺፱'],
  [100, '፻'],
  [101, '፻፩'],
  [110, '፻፲'],
  [118, '፻፲፰'],
  [200, '፪፻'],
  [300, '፫፻'],
  [1000, '፲፻'],
  [1999, '፲፱፻፺፱'],
  [2000, '፳፻'],
  [2016, '፳፻፲፮'],
  [2019, '፳፻፲፱'],
  [2024, '፳፻፳፬'],
  [9999, '፺፱፻፺፱'],
];

for (const [num, expected] of geezTestCases) {
  const actual = toGeezNumeral(num);
  assert(
    actual === expected,
    `toGeezNumeral(${num}) === '${expected}'`,
    `Got '${actual}'`
  );
}

// Edge cases for toGeezNumeral
assert(toGeezNumeral(0) === '0', "toGeezNumeral(0) returns '0'", toGeezNumeral(0));
assert(toGeezNumeral(-10) === '-10', "toGeezNumeral(-10) returns '-10'", toGeezNumeral(-10));
assert(toGeezNumeral(10000) === '10000', "toGeezNumeral(10000) returns '10000'", toGeezNumeral(10000));
assert(toGeezNumeral(60000) === '60000', "toGeezNumeral(60000) returns '60000'", toGeezNumeral(60000));

// 1.5 Dual Date Formatting
console.log('\n--- SUITE 1.5: Dual Date Display Formatting ---');
const dual1 = formatDualDate('2026-10-28');
assert(
  dual1.includes('2026-10-28') && dual1.includes('ጥቅምት') && dual1.includes('18') && dual1.includes('2019 ዓ.ም.'),
  "formatDualDate('2026-10-28') includes Gregorian and Amharic month/day/year",
  dual1
);
assert(formatDualDate(null) === '—', "formatDualDate(null) returns em-dash '—'");
assert(formatDualDate(undefined) === '—', "formatDualDate(undefined) returns em-dash '—'");

// -----------------------------------------------------------
// SUITE 2: Currency Formatting (Strict 2-Decimal Scale ETB)
// -----------------------------------------------------------
console.log('\n--- SUITE 2: Strict Currency Formatting (ETB) ---');

const currencyTests = [
  { input: 300, expected: 'ETB 300.00', desc: 'Member contribution 300' },
  { input: '300', expected: 'ETB 300.00', desc: 'String "300"' },
  { input: '300.0', expected: 'ETB 300.00', desc: 'String "300.0"' },
  { input: '300.00', expected: 'ETB 300.00', desc: 'String "300.00"' },
  { input: 50, expected: 'ETB 50.00', desc: 'Operating contribution 50' },
  { input: '50.00', expected: 'ETB 50.00', desc: 'String "50.00"' },
  { input: 60000, expected: 'ETB 60,000.00', desc: 'Member share baseline 60,000' },
  { input: '60000.00', expected: 'ETB 60,000.00', desc: 'String "60000.00"' },
  { input: 5000, expected: 'ETB 5,000.00', desc: 'Single share par value 5,000' },
  { input: 0, expected: 'ETB 0.00', desc: 'Zero numeric' },
  { input: '0', expected: 'ETB 0.00', desc: 'Zero string' },
  { input: null, expected: 'ETB 0.00', desc: 'Null amount' },
  { input: undefined, expected: 'ETB 0.00', desc: 'Undefined amount' },
  { input: '', expected: 'ETB 0.00', desc: 'Empty string amount' },
  { input: 'invalid', expected: 'ETB 0.00', desc: 'Non-numeric string' },
  { input: 1234567.89, expected: 'ETB 1,234,567.89', desc: 'Large fractional amount' },
  { input: 15000.5, expected: 'ETB 15,000.50', desc: 'Single decimal point pad' },
  { input: -350.75, expected: 'ETB -350.75', desc: 'Negative monetary value' },
];

for (const tc of currencyTests) {
  const actualMoney = formatMoney(tc.input);
  assert(
    actualMoney === tc.expected,
    `formatMoney: ${tc.desc} (${tc.input}) -> ${tc.expected}`,
    `Got '${actualMoney}'`
  );

  const actualETB = formatETB(tc.input);
  assert(
    actualETB === tc.expected,
    `formatETB alias: ${tc.desc} (${tc.input}) -> ${tc.expected}`,
    `Got '${actualETB}'`
  );
}

// 2.2 parseMoney Tests
console.log('\n--- SUITE 2.2: Currency Parsing (parseMoney) ---');
const parseTests = [
  { input: 'ETB 300.00', expected: 300 },
  { input: '60,000.00', expected: 60000 },
  { input: 'ETB 1,234,567.89', expected: 1234567.89 },
  { input: 'invalid', expected: 0 },
  { input: '-500.25', expected: -500.25 },
];

for (const tc of parseTests) {
  const actual = parseMoney(tc.input);
  assert(
    actual === tc.expected,
    `parseMoney('${tc.input}') === ${tc.expected}`,
    `Got ${actual}`
  );
}

// Summary
console.log('\n====================================================');
console.log(`TOTAL TESTS: ${totalTests}`);
console.log(`PASSED: ${passedTests}`);
console.log(`FAILED: ${failedTests}`);
console.log('====================================================');

if (failedTests > 0) {
  process.exit(1);
}
