import React, { useState, useEffect } from 'react';
import {
  ETHIOPIAN_MONTHS,
  toEthiopianDate,
  toGregorianISO,
} from '../../utils/ethiopianDate';
import { cn } from '../../utils/cn';
import { Calendar as CalendarIcon } from 'lucide-react';

export interface DualDatePickerProps {
  value: string; // ISO format: YYYY-MM-DD
  onChange: (isoDate: string) => void;
  className?: string;
  disabled?: boolean;
}

export const DualDatePicker: React.FC<DualDatePickerProps> = ({
  value,
  onChange,
  className,
  disabled,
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

  // Generate days based on month (1-12 have 30 days, 13 has 5 or 6)
  const maxDays = ethMonth === 13 ? 6 : 30;
  const days = Array.from({ length: maxDays }, (_, i) => i + 1);
  const years = Array.from({ length: 15 }, (_, i) => 2010 + i);

  return (
    <div className={cn('space-y-1.5', className)}>
      <div className="flex items-center justify-between text-xs text-gray-500 mb-1">
        <span className="flex items-center gap-1 font-medium">
          <CalendarIcon className="h-3.5 w-3.5 text-emerald-600" />
          {calendarMode === 'gregorian' ? 'Gregorian (ዓ.ፈ.)' : 'Ethiopian (ዓ.ም.)'}
        </span>
        <button
          type="button"
          onClick={() => setCalendarMode(calendarMode === 'gregorian' ? 'ethiopian' : 'gregorian')}
          className="text-emerald-600 hover:text-emerald-700 font-medium underline select-none"
          disabled={disabled}
        >
          Switch to {calendarMode === 'gregorian' ? 'Ethiopian' : 'Gregorian'}
        </button>
      </div>

      {calendarMode === 'gregorian' ? (
        <input
          type="date"
          value={value}
          onChange={handleGregorianChange}
          disabled={disabled}
          className="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-gray-50 disabled:text-gray-500"
        />
      ) : (
        <div className="grid grid-cols-3 gap-2">
          {/* Ethiopian Month */}
          <select
            value={ethMonth}
            onChange={(e) => handleEthChange(ethYear, Number(e.target.value), Math.min(ethDay, Number(e.target.value) === 13 ? 6 : 30))}
            disabled={disabled}
            className="rounded-lg border border-gray-300 px-2 py-2 text-xs focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-gray-50"
          >
            {ETHIOPIAN_MONTHS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.am} ({m.en})
              </option>
            ))}
          </select>

          {/* Ethiopian Day */}
          <select
            value={ethDay}
            onChange={(e) => handleEthChange(ethYear, ethMonth, Number(e.target.value))}
            disabled={disabled}
            className="rounded-lg border border-gray-300 px-2 py-2 text-xs focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-gray-50"
          >
            {days.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          {/* Ethiopian Year */}
          <select
            value={ethYear}
            onChange={(e) => handleEthChange(Number(e.target.value), ethMonth, ethDay)}
            disabled={disabled}
            className="rounded-lg border border-gray-300 px-2 py-2 text-xs focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:bg-gray-50"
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
