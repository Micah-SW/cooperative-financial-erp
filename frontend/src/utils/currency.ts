/**
 * Currency Formatting Utilities for Ethiopian Birr (ETB).
 * Enforces strict string-based scale-2 fixed-point Decimal formatting
 * with zero IEEE-754 float precision loss, accounting parentheses for negative values,
 * and bilingual ETB / ብር support.
 */

export interface FormatMoneyOptions {
  currency?: string;
  locale?: 'en' | 'am';
  accounting?: boolean;
}

export function formatMoney(
  amount: string | number | null | undefined,
  options?: FormatMoneyOptions
): string {
  if (amount === null || amount === undefined || amount === '') {
    const symbol = options?.locale === 'am' ? 'ብር' : (options?.currency || 'ETB');
    return options?.locale === 'am' ? `0.00 ${symbol}` : `${symbol} 0.00`;
  }

  // Convert to trimmed string
  let str = String(amount).trim();
  if (str === '') {
    const symbol = options?.locale === 'am' ? 'ብር' : (options?.currency || 'ETB');
    return options?.locale === 'am' ? `0.00 ${symbol}` : `${symbol} 0.00`;
  }

  // Check negative
  const isNegative =
    str.startsWith('-') ||
    str.startsWith('(') ||
    (typeof amount === 'number' && amount < 0);

  // Strip non-digits and decimal point
  str = str.replace(/[()]/g, '');
  if (str.startsWith('-')) {
    str = str.substring(1).trim();
  }
  str = str.replace(/[^0-9.]/g, '');

  if (!str) {
    const symbol = options?.locale === 'am' ? 'ብር' : (options?.currency || 'ETB');
    return options?.locale === 'am' ? `0.00 ${symbol}` : `${symbol} 0.00`;
  }

  const parts = str.split('.');
  const intRaw = parts[0] || '0';
  let decRaw = parts[1] || '';

  // Scale to 2 decimal places with proper half-up rounding if longer than 2 digits
  if (decRaw.length > 2) {
    const extra = decRaw.charAt(2);
    let intVal = BigInt(intRaw || '0');
    let decVal = parseInt(decRaw.substring(0, 2), 10);
    if (parseInt(extra, 10) >= 5) {
      decVal += 1;
      if (decVal === 100) {
        decVal = 0;
        intVal += 1n;
      }
    }
    const decStr = decVal.toString().padStart(2, '0');
    const formattedInt = intVal.toLocaleString('en-US');
    return assemble(formattedInt, decStr, isNegative, options);
  }

  const decStr = (decRaw + '00').substring(0, 2);
  let intVal = 0n;
  try {
    intVal = BigInt(intRaw || '0');
  } catch {
    intVal = 0n;
  }
  const formattedInt = intVal.toLocaleString('en-US');

  return assemble(formattedInt, decStr, isNegative, options);
}

function assemble(
  intPart: string,
  decPart: string,
  isNegative: boolean,
  options?: FormatMoneyOptions
): string {
  const isZero = intPart === '0' && decPart === '00';
  const effectiveNegative = isNegative && !isZero;
  const symbol = options?.locale === 'am' ? 'ብር' : (options?.currency || 'ETB');
  const formattedAmount = `${intPart}.${decPart}`;

  if (effectiveNegative) {
    const useAccounting = options?.accounting !== false;
    if (useAccounting) {
      return options?.locale === 'am'
        ? `(${formattedAmount} ${symbol})`
        : `(${symbol} ${formattedAmount})`;
    }
    return options?.locale === 'am'
      ? `-${formattedAmount} ${symbol}`
      : `-${symbol} ${formattedAmount}`;
  }

  return options?.locale === 'am'
    ? `${formattedAmount} ${symbol}`
    : `${symbol} ${formattedAmount}`;
}

export const formatETB = formatMoney;

export function parseMoney(val: string | number | null | undefined): number {
  if (val === null || val === undefined) return 0;
  if (typeof val === 'number') return val;
  const str = String(val).trim();
  if (!str) return 0;
  const isNegative = str.includes('-') || (str.startsWith('(') && str.endsWith(')'));
  const clean = str.replace(/[^0-9.]/g, '');
  const parsed = parseFloat(clean);
  if (isNaN(parsed)) return 0;
  return isNegative ? -parsed : parsed;
}

