import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight, ChartColumn, ChartSpline, TrendingUp, TrendingDown, Wallet } from 'lucide-react';
import type { FundResponse, IncomeStatementReport } from '../types';
import { formatMoney } from '../utils/currency';

type Point = { date: string; revenue: number; expense: number };
type Series = 'revenue' | 'expense';
const series: Series[] = ['revenue', 'expense'];
const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const cents = (value: string) => Math.round(Number(value) * 100);

function timeline(report: IncomeStatementReport) {
  const rows = report.daily ?? [];
  if (!rows.length) return [];
  const start = report.start_date ?? rows[0].date;
  const end = report.end_date ?? rows[rows.length - 1].date;
  const days = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
  const step = Math.max(1, Math.ceil(days / 92));
  const points: Point[] = [];
  for (let offset = 0; offset < days; offset += step) {
    const date = new Date(Date.parse(start) + Math.min(days - 1, offset + step - 1) * 86400000)
      .toISOString()
      .slice(0, 10);
    points.push({ date, revenue: 0, expense: 0 });
  }
  for (const row of rows) {
    const i = Math.floor((Date.parse(row.date) - Date.parse(start)) / (86400000 * step));
    if (points[i]) for (const k of series) points[i][k] += cents(row[k]);
  }
  return points;
}

function Mini({ points, field }: { points: Point[]; field: Series }) {
  const size = Math.ceil(points.length / 16);
  const bars: number[] = [];
  for (let i = 0; i < points.length; i += size)
    bars.push(points.slice(i, i + size).reduce((sum, p) => sum + p[field], 0));
  if (bars.length < 2 || bars.some((v) => v < 0)) return null;
  const max = Math.max(...bars, 1);
  return (
    <svg aria-hidden="true" width="80" height="32" viewBox="0 0 80 32" className={'micro ' + field}>
      {bars.map((v, i) => {
        const h = (v / max) * 31;
        return (
          <rect
            key={i}
            x={80 - (bars.length - i) * 5}
            y={32 - h}
            width="3.5"
            height={h}
            rx="1.5"
            fill="currentColor"
            opacity={0.48 + (0.52 * v) / max}
          />
        );
      })}
    </svg>
  );
}

export function Performance({ income, am }: { income?: IncomeStatementReport | null; am: boolean }) {
  const points = income ? timeline(income) : [];
  const names = { revenue: am ? 'ገቢ' : 'Revenue', expense: am ? 'ወጪ' : 'Expenses' };
  const sums = {
    revenue: income?.total_revenue,
    expense: income?.total_expense ?? income?.total_expenses,
    net: income?.net_surplus ?? income?.net_surplus_deficit,
  };
  const money = (value?: string) =>
    value == null ? '—' : formatMoney(value, { locale: am ? 'am' : 'en' });
  return (
    <dl className="figures">
      {([...series, 'net'] as const).map((key) => {
        const Icon = key === 'net' ? Wallet : key === 'revenue' ? TrendingUp : TrendingDown;
        return (
          <div className={'figure panel ' + key} key={key}>
            <dt>
              <Icon size={16} />
              {key === 'net' ? (am ? 'የተጣራ ትርፍ / ኪሳራ' : 'Net surplus / deficit') : names[key]}
            </dt>
            <dd>{money(sums[key])}</dd>
            {key !== 'net' && <Mini points={points} field={key} />}
          </div>
        );
      })}
    </dl>
  );
}

export function Trend({
  income,
  am,
  detail = false,
}: {
  income?: IncomeStatementReport | null;
  am: boolean;
  detail?: boolean;
}) {
  const [bars, setBars] = useState(false);
  const params = new URLSearchParams({ view: 'income' });
  if (income?.start_date) params.set('from', income.start_date);
  if (income?.end_date) params.set('to', income.end_date);
  const [active, select] = useState<number>();
  const [tabular, toggle] = useState(false);
  const points = income ? timeline(income) : [];
  let rev = 0,
    exp = 0;
  const data = bars
    ? points
    : points.map((p) => ({ ...p, revenue: (rev += p.revenue), expense: (exp += p.expense) }));
  const values = data.flatMap((p) => [p.revenue, p.expense]);
  const high = Math.max(0, ...values),
    low = Math.min(0, ...values);
  const magnitude = 10 ** Math.floor(Math.log10(Math.max(1, high - low) / 4));
  const step = ([1, 2, 2.5, 5, 10].find((n) => n * magnitude * 4 >= high - low) ?? 10) * magnitude;
  const min = Math.floor(low / step) * step,
    max = Math.max(min + step, Math.ceil(high / step) * step);
  const y = (v: number) => (180 * (max - v)) / (max - min);
  const x = (i: number) => (600 * (i + 0.5)) / data.length;
  const date = (d: string) =>
    new Date(d).toLocaleDateString(am ? 'am-ET' : 'en-GB', {
      timeZone: 'UTC',
      month: 'short',
      day: 'numeric',
      ...(!income?.start_date || income.start_date.slice(0, 4) !== income.end_date?.slice(0, 4)
        ? { year: '2-digit' }
        : {}),
    });
  const money = (v: number) => formatMoney((v / 100).toFixed(2), { locale: am ? 'am' : 'en' });
  const current = active === undefined ? null : data[active];
  const revenue = am ? 'ገቢ' : 'Revenue',
    expense = am ? 'ወጪ' : 'Expenses';
  const lineLabel = am ? 'ድምር' : 'Running totals',
    barLabel = am ? 'በየጊዜው' : 'By period';
  const axis = new Set(
    Array.from({ length: Math.min(5, data.length) }, (_, i) =>
      Math.round((i * (data.length - 1)) / Math.max(1, Math.min(4, data.length - 1))),
    ),
  );
  return (
    <section className="panel trend">
      <div className="panel-top">
        <h2>{am ? 'ገቢ እና ወጪ' : 'Income statement'}</h2>
        <div className="graph-switch">
          {[false, true].map((mode) => (
            <button
              key={String(mode)}
              aria-label={mode ? barLabel : lineLabel}
              title={mode ? barLabel : lineLabel}
              aria-pressed={bars === mode}
              onClick={() => {
                setBars(mode);
                select(undefined);
              }}
            >
              {mode ? <ChartColumn size={16} /> : <ChartSpline size={16} />}
            </button>
          ))}
        </div>
      </div>
      <div className="chart-key">
        <span className="revenue">{revenue}</span>
        <span className="expense">{expense}</span>
        <small>
          {bars ? barLabel : lineLabel} · {am ? 'ብር' : 'ETB'}
        </small>
      </div>
      {!points.length ? (
        <div className="blank-chart">
          {income === undefined
            ? '…'
            : !income?.daily
              ? am
                ? 'መረጃ አልተገኘም'
                : 'Trend unavailable'
              : am
                ? 'ለዚህ ጊዜ ምንም መዝገብ የለም'
                : 'No revenue or expenses recorded in this period'}
        </div>
      ) : tabular ? (
        <div className="period-table">
          <table>
            <thead>
              <tr>
                <th>{am ? 'እስከ' : 'Through'}</th>
                <th>{revenue}</th>
                <th>{expense}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((p) => (
                <tr key={p.date}>
                  <td>{p.date}</td>
                  <td>{money(p.revenue)}</td>
                  <td>{money(p.expense)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          className="plot"
          onPointerLeave={() => select(undefined)}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            select(
              Math.min(
                data.length - 1,
                Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * data.length)),
              ),
            );
          }}
          role="slider"
          aria-label={bars ? barLabel : lineLabel}
          aria-valuemin={0}
          aria-valuemax={data.length - 1}
          aria-valuenow={active ?? 0}
          aria-valuetext={
            current
              ? current.date +
                ' ' +
                revenue +
                ' ' +
                money(current.revenue) +
                ' ' +
                expense +
                ' ' +
                money(current.expense)
              : data[0].date
          }
          tabIndex={0}
          onFocus={() => select((v) => v ?? 0)}
          onBlur={() => select(undefined)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') select(undefined);
            if (e.key === 'Home' || e.key === 'End') {
              e.preventDefault();
              select(e.key === 'Home' ? 0 : data.length - 1);
            }
            if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
              e.preventDefault();
              select(
                Math.max(
                  0,
                  Math.min(data.length - 1, (active ?? 0) + (e.key === 'ArrowRight' ? 1 : -1)),
                ),
              );
            }
          }}
        >
          {Array.from({ length: Math.round((max - min) / step) + 1 }, (_, i) => min + i * step).map(
            (v) => (
              <div className="guide" key={v} style={{ top: y(v) / 1.8 + '%' }}>
                <span>{compact.format(v / 100)}</span>
              </div>
            ),
          )}
          <svg viewBox="0 0 600 180" preserveAspectRatio="none" aria-hidden="true">
            {series.map((k) => {
              const line = data.map((p, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(p[k])).join(' ');
              return (
                <g className={k} key={k}>
                  <defs>
                    <linearGradient id={'wash-' + k} x2="0" y2="1">
                      <stop stopColor="currentColor" stopOpacity=".22" />
                      <stop offset="1" stopColor="currentColor" stopOpacity=".015" />
                    </linearGradient>
                  </defs>
                  {bars ? (
                    data.map((p, i) => (
                      <rect
                        key={i}
                        x={x(i) + (k === 'expense' ? 0.6 : -Math.min(15, 225 / data.length) - 0.6)}
                        y={Math.min(y(0), y(p[k]))}
                        width={Math.min(15, 225 / data.length)}
                        height={Math.abs(y(0) - y(p[k]))}
                        fill="currentColor"
                        rx="1.5"
                      />
                    ))
                  ) : (
                    <>
                      <path
                        d={
                          line + ' L' + x(data.length - 1) + ' ' + y(0) + ' L' + x(0) + ' ' + y(0) + ' Z'
                        }
                        fill={'url(#wash-' + k + ')'}
                      />
                      <path
                        d={line}
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.4"
                        strokeLinejoin="round"
                        strokeLinecap="round"
                        vectorEffect="non-scaling-stroke"
                      />
                    </>
                  )}
                </g>
              );
            })}
          </svg>
          {!bars &&
            series.map((k) => (
              <i
                key={k}
                className={'end-dot ' + k}
                style={{
                  left: x(active ?? data.length - 1) / 6 + '%',
                  top: y((current ?? data[data.length - 1])[k]) / 1.8 + '%',
                }}
              />
            ))}
          {[...axis].map((i, j) => (
            <span
              className="tick"
              key={i}
              style={{
                left: x(i) / 6 + '%',
                transform: 'translateX(' + (j === axis.size - 1 ? -85 : j ? -50 : -20) + '%)',
              }}
            >
              {date(data[i].date)}
            </span>
          ))}
          {current && active !== undefined && (
            <>
              <div className="cursor-line" style={{ left: x(active) / 6 + '%' }} />
              <div
                className="plot-tip"
                style={{ left: 'clamp(84px,' + x(active) / 6 + '%,100% - 84px)' }}
              >
                <b>{current.date}</b>
                <div>
                  {revenue} {money(current.revenue)}
                </div>
                <div>
                  {expense} {money(current.expense)}
                </div>
              </div>
            </>
          )}
        </div>
      )}
      <div className="plot-foot">
        <button disabled={!points.length} onClick={() => toggle(!tabular)}>
          {tabular ? (am ? 'ግራፍ' : 'View chart') : am ? 'ሰንጠረዥ' : 'View data'}
        </button>
        {!detail && (
          <Link to={'/reports?' + params}>
            {am ? 'ሪፖርቶች' : 'Financial reports'} <ArrowUpRight size={14} />
          </Link>
        )}
      </div>
    </section>
  );
}

export function Allocation({ funds, am }: { funds?: FundResponse[] | null; am: boolean }) {
  const [hover, set] = useState<number>();
  const colors = ['var(--fund-primary, var(--jade))', 'var(--fund-secondary, var(--copper))', 'var(--fund-third, #99aaa0)', '#b9a1ce', '#7e9ec8', '#c5bb73'];
  const rows = [...(funds ?? [])].sort((a, b) => Number(b.current_balance) - Number(a.current_balance));
  const total = rows.reduce((n, f) => n + cents(f.current_balance), 0);
  const valid = total > 0 && rows.every((f) => Number(f.current_balance) >= 0);
  let offset = 0;
  return (
    <section className="panel allocation">
      <Link to="/funds" className="panel-top">
        <h2>{am ? 'የፈንድ ቀሪ ሂሳብ' : 'Fund balances'}</h2>
        <ArrowUpRight size={17} />
      </Link>
      {valid && (
        <div className="fund-ring">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            {rows.map((f, i) => {
              const share = (cents(f.current_balance) / total) * 100;
              const length = share === 100 ? 100 : Math.max(0, share - Math.min(0.8, share * 0.12));
              const start = offset;
              offset += share;
              return (
                <circle
                  key={f.id}
                  onPointerEnter={() => set(i)}
                  onPointerLeave={() => set(undefined)}
                  cx="60"
                  cy="60"
                  r="51"
                  fill="none"
                  stroke={colors[i % colors.length]}
                  strokeWidth={hover === i ? 15 : 12}
                  opacity={hover === undefined || hover === i ? 1 : 0.4}
                  pathLength="100"
                  strokeDasharray={length + ' ' + (100 - length)}
                  strokeDashoffset={-start}
                  transform="rotate(-90 60 60)"
                />
              );
            })}
          </svg>
          <div>
            <strong>
              {hover !== undefined && rows[hover]
                ? ((100 * cents(rows[hover].current_balance)) / total).toFixed(1) + '%'
                : rows.length}
            </strong>
            <span>
              {hover !== undefined ? (am ? 'ድርሻ' : 'of total') : am ? 'ንቁ ፈንዶች' : 'Active funds'}
            </span>
          </div>
        </div>
      )}
      {funds === null ? (
        <p role="alert">{am ? 'መረጃ አልተገኘም' : 'Fund balances unavailable'}</p>
      ) : funds?.length === 0 ? (
        <p>{am ? 'ንቁ ፈንድ የለም' : 'No active funds'}</p>
      ) : null}
      <div className="fund-list">
        {rows.map((f, i) => (
          <Link
            key={f.id}
            to={'/funds/' + f.id}
            onPointerEnter={() => set(i)}
            onPointerLeave={() => set(undefined)}
            onFocus={() => set(i)}
            onBlur={() => set(undefined)}
          >
            <i style={{ background: colors[i % colors.length] }} />
            {f.name}
            <strong>{formatMoney(f.current_balance, { locale: am ? 'am' : 'en' })}</strong>
          </Link>
        ))}
      </div>
    </section>
  );
}
