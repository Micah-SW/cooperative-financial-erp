import React, { useState, useEffect } from 'react';
import {
  ETHIOPIAN_MONTHS,
  toEthiopianDate,
  toGregorianISO,
  isEthiopianLeapYear,
} from '../../utils/ethiopianDate';
import { cn } from '../../utils/cn';
import { Calendar as CalendarIcon } from 'lucide-react';

export interface DualDatePickerProps extends React.AriaAttributes {
  id?: string;
  value: string; // ISO format: YYYY-MM-DD
  onChange: (isoDate: string) => void;
  className?: string;
  disabled?: boolean;
}

export const DualDatePicker: React.FC<DualDatePickerProps> = ({
  value,
  onChange,
  className,
  disabled, id, ...aria
}) => {
  const [calendarMode, setCalendarMode] = useState<'gregorian' | 'ethiopian'>('gregorian');

  // Parse current value into Ethiopian state
  const eth = toEthiopianDate(value || new Date().toISOString().split('T')[0]);
  const [ethYear, setEthYear] = useState<number>(eth.year);
  const [ethMonth, setEthMonth] = useState<number>(eth.month);
  const [ethDay, setEthDay] = useState<number>(eth.day);

  useEffect(() => {
    if (value) {
      const parsed = toEthiopianDate(value);
      setEthYear(parsed.year);
      setEthMonth(parsed.month);
      setEthDay(parsed.day);
    }
  }, [value]);

  const handleGregorianChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value;
    onChange(val);
  };

  const handleEthChange = (newYear: number, newMonth: number, newDay: number) => {
    setEthYear(newYear);
    setEthMonth(newMonth);
    setEthDay(newDay);
    try {
      const gIso = toGregorianISO(newYear, newMonth, newDay);
      onChange(gIso);
    } catch {
      // In case of invalid combination
    }
  };

  // Generate days based on month (1-12 have 30 days, 13 has 5 or 6 on leap year)
  const maxDays = ethMonth === 13 ? (isEthiopianLeapYear(ethYear) ? 6 : 5) : 30;
  const days = Array.from({ length: maxDays }, (_, i) => i + 1);
  const years = Array.from({ length: 151 }, (_, i) => ethYear - 100 + i);

  return (
    <div className={cn('space-y-1.5', className)}>
      <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 mb-1">
        <span className="flex items-center gap-1 font-medium">
          <CalendarIcon className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
          {calendarMode === 'gregorian' ? 'Gregorian (ዓ.ፈ.)' : 'Ethiopian (ዓ.ም.)'}
        </span>
        <button
          type="button"
          onClick={() => setCalendarMode(calendarMode === 'gregorian' ? 'ethiopian' : 'gregorian')}
          className="text-emerald-600 dark:text-emerald-400 hover:text-emerald-700 dark:hover:text-emerald-300 font-medium underline select-none focus:outline-none focus:ring-1 focus:ring-emerald-500 rounded"
          disabled={disabled}
        >
          Switch to {calendarMode === 'gregorian' ? 'Ethiopian' : 'Gregorian'}
        </button>
      </div>

      {calendarMode === 'gregorian' ? (
        <input
          id={id} {...aria} type="date"
          value={value}
          onChange={handleGregorianChange}
          disabled={disabled}
          className="block w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-slate-50 dark:disabled:bg-slate-800 disabled:text-slate-500"
        />
      ) : (
        <div className="grid grid-cols-3 gap-2">
          {/* Ethiopian Month */}
          <select
            id={id} {...aria} aria-label="Ethiopian month" value={ethMonth}
            onChange={(e) => {
              const newMonth = Number(e.target.value);
              const limit = newMonth === 13 ? (isEthiopianLeapYear(ethYear) ? 6 : 5) : 30;
              handleEthChange(ethYear, newMonth, Math.min(ethDay, limit));
            }}
            disabled={disabled}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2 text-xs text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-slate-50 dark:disabled:bg-slate-800"
          >
            {ETHIOPIAN_MONTHS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.am} ({m.en})
              </option>
            ))}
          </select>

          {/* Ethiopian Day */}
          <select
            aria-label="Ethiopian day" value={ethDay > maxDays ? maxDays : ethDay}
            onChange={(e) => handleEthChange(ethYear, ethMonth, Number(e.target.value))}
            disabled={disabled}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2 text-xs text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-slate-50 dark:disabled:bg-slate-800"
          >
            {days.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          {/* Ethiopian Year */}
          <select
            aria-label="Ethiopian year" value={ethYear}
            onChange={(e) => {
              const newYear = Number(e.target.value);
              const limit = ethMonth === 13 ? (isEthiopianLeapYear(newYear) ? 6 : 5) : 30;
              handleEthChange(newYear, ethMonth, Math.min(ethDay, limit));
            }}
            disabled={disabled}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2 text-xs text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-slate-50 dark:disabled:bg-slate-800"
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {y} ዓ.ም.
              </option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
};
