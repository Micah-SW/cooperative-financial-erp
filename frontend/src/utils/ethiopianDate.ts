/**
 * Ethiopian Calendar Mathematics and Ge'ez Numeral Utilities.
 * Uses the Julian Day Number (JDN) algorithm for zero-dependency,
 * bidirectional Gregorian <-> Ethiopian conversions.
 */

export interface EthiopianDate {
  year: number;
  month: number;
  day: number;
}

export interface EthiopianMonth {
  id: number;
  en: string;
  am: string;
  name?: string;
  amharic?: string;
}

export const ETHIOPIAN_MONTHS: EthiopianMonth[] = [
  { id: 1, en: 'Meskerem', am: 'መስከረም', name: 'Meskerem', amharic: 'መስከረም' },
  { id: 2, en: 'Tikimt', am: 'ጥቅምት', name: 'Tikimt', amharic: 'ጥቅምት' },
  { id: 3, en: 'Hidar', am: 'ኅዳር', name: 'Hidar', amharic: 'ኅዳር' },
  { id: 4, en: 'Tahsas', am: 'ታኅሣሥ', name: 'Tahsas', amharic: 'ታኅሣሥ' },
  { id: 5, en: 'Tir', am: 'ጥር', name: 'Tir', amharic: 'ጥር' },
  { id: 6, en: 'Yakatit', am: 'የካቲት', name: 'Yakatit', amharic: 'የካቲት' },
  { id: 7, en: 'Magabit', am: 'መጋቢት', name: 'Magabit', amharic: 'መጋቢት' },
  { id: 8, en: 'Miazia', am: 'ሚያዝያ', name: 'Miazia', amharic: 'ሚያዝያ' },
  { id: 9, en: 'Ginbot', am: 'ግንቦት', name: 'Ginbot', amharic: 'ግንቦት' },
  { id: 10, en: 'Sene', am: 'ሰኔ', name: 'Sene', amharic: 'ሰኔ' },
  { id: 11, en: 'Hamle', am: 'ሐምሌ', name: 'Hamle', amharic: 'ሐምሌ' },
  { id: 12, en: 'Nehase', am: 'ነሐሴ', name: 'Nehase', amharic: 'ነሐሴ' },
  { id: 13, en: 'Pagume', am: 'ጳጉሜ', name: 'Pagume', amharic: 'ጳጉሜ' },
];

export function isEthiopianLeapYear(year: number): boolean {
  return (year % 4) === 3;
}

export function gregorianToJDN(year: number, month: number, day: number): number {
  const a = Math.floor((14 - month) / 12);
  const y = year + 4800 - a;
  const m = month + 12 * a - 3;
  return (
    day +
    Math.floor((153 * m + 2) / 5) +
    365 * y +
    Math.floor(y / 4) -
    Math.floor(y / 100) +
    Math.floor(y / 400) -
    32045
  );
}

export function jdnToEthiopian(jdn: number): EthiopianDate {
  const r = (jdn - 1723856) % 1461;
  const n = (r % 365) + 365 * Math.floor(r / 1460);
  const ethYear =
    4 * Math.floor((jdn - 1723856) / 1461) +
    Math.floor(r / 365) -
    Math.floor(r / 1460);
  const ethMonth = Math.floor(n / 30) + 1;
  const ethDay = (n % 30) + 1;
  return { year: ethYear, month: ethMonth, day: ethDay };
}

export function ethiopianToJDN(year: number, month: number, day: number): number {
  return 1723856 + 365 + 365 * (year - 1) + Math.floor(year / 4) + 30 * (month - 1) + day - 1;
}

export function jdnToGregorian(jdn: number): { year: number; month: number; day: number } {
  const a = jdn + 32044;
  const b = Math.floor((4 * a + 3) / 146097);
  const c = a - Math.floor((146097 * b) / 4);
  const d = Math.floor((4 * c + 3) / 1461);
  const e = c - Math.floor((1461 * d) / 4);
  const m = Math.floor((5 * e + 2) / 153);
  const day = e - Math.floor((153 * m + 2) / 5) + 1;
  const month = m + 3 - 12 * Math.floor(m / 10);
  const year = 100 * b + d - 4800 + Math.floor(m / 10);
  return { year, month, day };
}

export function toEthiopianDate(dateInput: string | Date): EthiopianDate {
  let d: Date;
  if (typeof dateInput === 'string') {
    // Handle 'YYYY-MM-DD' cleanly without UTC day shift
    const parts = dateInput.split('T')[0].split('-');
    if (parts.length === 3) {
      d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    } else {
      d = new Date(dateInput);
    }
  } else {
    d = dateInput;
  }

  if (isNaN(d.getTime())) {
    return { year: 2016, month: 1, day: 1 };
  }
  const jdn = gregorianToJDN(d.getFullYear(), d.getMonth() + 1, d.getDate());
  return jdnToEthiopian(jdn);
}

export function toGregorianISO(ethYear: number, ethMonth: number, ethDay: number): string {
  const jdn = ethiopianToJDN(ethYear, ethMonth, ethDay);
  const g = jdnToGregorian(jdn);
  const mm = String(g.month).padStart(2, '0');
  const dd = String(g.day).padStart(2, '0');
  return `${g.year}-${mm}-${dd}`;
}

export function toGeezNumeral(num: number): string {
  if (num <= 0 || !Number.isInteger(num)) return String(num);
  const ones = ['', '፩', '፪', '፫', '፬', '፭', '፮', '፯', '፰', '፱'];
  const tens = ['', '፲', '፳', '፴', '፵', '፶', '፷', '፸', '፹', '፺'];

  function under100(n: number): string {
    return tens[Math.floor(n / 10)] + ones[n % 10];
  }

  if (num < 100) return under100(num);
  if (num < 10000) {
    const h = Math.floor(num / 100);
    const r = num % 100;
    const hStr = h === 1 ? '፻' : under100(h) + '፻';
    const rStr = r > 0 ? under100(r) : '';
    return hStr + rStr;
  }
  return String(num);
}

export function formatDualDate(
  dateInput: string | Date | null | undefined,
  langOrOptions: 'en' | 'am' | { lang?: 'en' | 'am' | string } = 'am'
): string {
  if (!dateInput) return '—';
  const lang =
    typeof langOrOptions === 'object' && langOrOptions !== null
      ? (langOrOptions.lang === 'en' ? 'en' : 'am')
      : (langOrOptions === 'en' ? 'en' : 'am');
  const eth = toEthiopianDate(dateInput);
  const mObj = ETHIOPIAN_MONTHS[eth.month - 1] || { en: `Month ${eth.month}`, am: `ወር ${eth.month}` };
  const monthName = lang === 'en' ? (mObj.en || mObj.name || `Month ${eth.month}`) : mObj.am;
  const era = lang === 'en' ? 'E.C.' : 'ዓ.ም.';
  let gregISO = '';
  if (typeof dateInput === 'string') {
    gregISO = dateInput.split('T')[0];
  } else {
    gregISO = dateInput.toISOString().split('T')[0];
  }
  return `${gregISO} (${monthName} ${eth.day}, ${eth.year} ${era})`;
}

export function formatDateWithEthiopian(dateInput: string | Date | null | undefined): string {
  return formatDualDate(dateInput);
}

export function formatDate(dateInput: string | Date | null | undefined): string {
  if (!dateInput) return '—';
  const d = typeof dateInput === 'string' ? new Date(dateInput) : dateInput;
  if (isNaN(d.getTime())) return String(dateInput);
  return d.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}
