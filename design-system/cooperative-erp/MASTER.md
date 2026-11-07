# Cooperative ERP Design System Specification (MASTER)

**Project**: Ethiopian Women's Cooperative Financial Management ERP (~150 members, ETB currency)  
**Milestone**: Milestone 9 (Workstream A: Premium Institutional Fintech UX & Design System)  
**Authority**: `ui-ux-pro-max` Design Intelligence  
**Version**: 1.0.0 (Institutional Production Standard)  
**Compliance Target**: WCAG 2.2 Level AA Strict Compliance  

---

## 1. Design Vision & Aesthetic Direction

### 1.1 The "Quiet Luxury" Institutional Fintech Philosophy
The Ethiopian Women's Cooperative Financial Management ERP is designed for institutional trust, fiduciary dignity, and effortless operational clarity. Rather than consumer-tech gimmicks (playful gamification, chaotic neon gradients, or decorative clutter), the application embodies **quiet luxury institutional fintech**:
- **Dignified Fiduciary Restraint**: Clean architectural layouts, generous whitespace, sharp tabular metrics, and restrained borders replace noisy drop-shadows and saturated fills.
- **Cultural Resonance & National Pride**: The palette harmonizes Ethiopian heritage colors—deep Ethiopian highland forest green (`#14532d`), rich midnight navy (`#0f172a`), warm ivory (`#faf9f6`), and refined champagne/brass accents (`#ca8a04` / `#d97706`) evoking Ethiopian gold and coffee trade traditions.
- **Bilingual Symmetry**: Seamless operational fluency between English and Amharic (`አማርኛ`), with symmetrical typography, balanced vertical rhythm, and native glyph rendering.
- **Financial Precision**: Every balance, contribution, voucher, and dividend is formatted in Ethiopian Birr (`ETB` / `ብር`) with fixed-point scale-2 precision, tabular glyph alignment, and zero ambiguity.

---

## 2. Color Palette & Semantic Tokens

### 2.1 Foundational Color Palette

| Token Category | Hex Code | HSL Representation | Design Intent |
|---|---|---|---|
| **Deep Forest Green 900** | `#14532d` | `142 61% 20%` | Primary Brand Authority, Executive Headers, Anchor Equity |
| **Deep Forest Green 800** | `#166534` | `142 64% 24%` | Brand Primary Active, High-Contrast Light Mode Buttons |
| **Forest Green 700** | `#15803d` | `142 71% 29%` | Primary Interactive Hover, Navigation Accents |
| **Forest Green 600** | `#16a34a` | `142 76% 36%` | Dark Mode Brand Accent, Success Highlights |
| **Forest Green 50** | `#f0fdf4` | `138 76% 97%` | Subtle Brand Tint, Success Backgrounds |
| **Midnight Navy 950** | `#0b0f17` | `222 47% 7%` | Dark Mode Root Canvas (`--bg-app`) |
| **Midnight Navy 900** | `#0f172a` | `222 47% 11%` | Light Mode Primary Text, Dark Mode Surface Card |
| **Midnight Navy 800** | `#1e293b` | `217 33% 17%` | Dark Mode Elevated Surfaces, Borders |
| **Midnight Navy 700** | `#334155` | `215 25% 27%` | Secondary Slate Text, Subtle Dividers |
| **Warm Ivory** | `#faf9f6` | `43 33% 98%` | Light Mode App Background / Quiet Luxury Surface |
| **Pure Surface White** | `#ffffff` | `0 0% 100%` | Light Mode Surface Cards, Modals, Flyouts |
| **Neutral Slate 50** | `#f8fafc` | `210 40% 98%` | Subdued Table Headers, Striped Rows |
| **Neutral Slate 100** | `#f1f5f9` | `210 40% 96%` | Card Footers, Toolbar Backgrounds |
| **Neutral Slate 200** | `#e2e8f0` | `214 32% 91%` | Default Subtle Borders (`--border-subtle`) |
| **Neutral Slate 300** | `#cbd5e1` | `216 24% 84%` | Input Borders, Strong Separators (`--border-default`) |
| **Neutral Slate 500** | `#64748b` | `215 16% 47%` | Muted Text (4.6:1 contrast on white, WCAG AA compliant) |
| **Champagne Brass 600**| `#ca8a04` | `41 96% 40%` | Premium Financial Highlights, Share Capital Accents |
| **Warm Amber 600** | `#d97706` | `38 92% 50%` | Warning Actions, Pending Verification Badges |
| **Warm Amber 800** | `#92400e` | `28 80% 27%` | Accessible Warning Text (5.8:1 contrast on light amber) |

---

### 2.2 Semantic Token Mapping (CSS Variables)

All tokens are defined in `frontend/src/index.css` as HSL tuples allowing Tailwind `<alpha-value>` opacity interpolation.

#### Light Mode (`:root`)
```css
:root {
  /* Surfaces & Canvas */
  --bg-app: 43 33% 98%;              /* #faf9f6 Warm Ivory */
  --bg-surface: 0 0% 100%;           /* #ffffff Pure White */
  --bg-surface-elevated: 0 0% 100%;  /* #ffffff High Elevation */
  --bg-surface-subtle: 210 40% 96%;  /* #f1f5f9 Slate 100 */

  /* Text & Foreground */
  --text-primary: 222 47% 11%;       /* #0f172a Navy 900 (15.8:1 contrast) */
  --text-secondary: 215 25% 27%;     /* #334155 Slate 700 (7.5:1 contrast) */
  --text-muted: 215 16% 47%;         /* #64748b Slate 500 (4.6:1 contrast - WCAG AA) */

  /* Structural Borders */
  --border-subtle: 214 32% 91%;      /* #e2e8f0 Slate 200 */
  --border-default: 216 24% 84%;     /* #cbd5e1 Slate 300 */

  /* Brand / Authority */
  --brand-primary: 142 64% 24%;      /* #166534 Forest Green 800 */
  --brand-primary-hover: 142 61% 20%;/* #14532d Forest Green 900 */
  --brand-surface: 138 76% 97%;      /* #f0fdf4 Forest Green 50 */
  --brand-accent: 41 96% 40%;        /* #ca8a04 Champagne Brass */

  /* Semantic Status Tokens (Strict WCAG 2.2 AA Contrast) */
  --status-success-bg: 138 76% 97%;   /* #f0fdf4 */
  --status-success-text: 161 94% 20%; /* #065f46 (6.2:1 contrast) */
  --status-warning-bg: 48 100% 96%;   /* #fffbeb */
  --status-warning-text: 28 80% 27%;  /* #92400e (5.8:1 contrast - FIXED WCAG AA DEFECT) */
  --status-danger-bg: 355 100% 97%;   /* #fff1f2 */
  --status-danger-text: 350 89% 36%;  /* #9f1239 (6.1:1 contrast) */
  --status-info-bg: 204 100% 97%;     /* #f0f9ff */
  --status-info-text: 201 96% 28%;    /* #075985 (5.5:1 contrast) */

  /* Focus Indicator */
  --ring-focus: 142 64% 24%;         /* #166534 */
}
```

#### Dark Mode (`.dark`)
```css
.dark {
  /* Surfaces & Canvas */
  --bg-app: 222 47% 7%;              /* #0b0f17 Midnight Navy 950 */
  --bg-surface: 222 47% 11%;         /* #0f172a Midnight Navy 900 */
  --bg-surface-elevated: 217 33% 17%;/* #1e293b Midnight Navy 800 */
  --bg-surface-subtle: 217 33% 13%;  /* Deep Inset Surface */

  /* Text & Foreground */
  --text-primary: 210 40% 98%;       /* #f8fafc Light Slate (16.2:1 contrast) */
  --text-secondary: 215 20% 75%;     /* #cbd5e1 Mid Slate (9.4:1 contrast) */
  --text-muted: 215 16% 62%;         /* #94a3b8 Soft Slate (5.4:1 contrast) */

  /* Structural Borders */
  --border-subtle: 217 33% 18%;      /* #1e293b Subtle Dark Border */
  --border-default: 217 33% 25%;     /* #334155 Strong Dark Border */

  /* Brand / Authority */
  --brand-primary: 142 71% 45%;      /* #22c55e Vibrant Emerald */
  --brand-primary-hover: 142 76% 52%;/* #4ade80 */
  --brand-surface: 142 61% 12%;      /* Inset Deep Green Surface */
  --brand-accent: 41 96% 55%;        /* Luminous Brass */

  /* Semantic Status Tokens (Dark Mode WCAG 2.2 AA Contrast) */
  --status-success-bg: 161 94% 12%;   /* Deep Emerald Surface */
  --status-success-text: 152 76% 80%; /* #a7f3d0 (7.2:1 contrast) */
  --status-warning-bg: 28 80% 14%;    /* Deep Amber Surface */
  --status-warning-text: 48 100% 76%; /* #fde68a (8.1:1 contrast) */
  --status-danger-bg: 350 89% 14%;    /* Deep Rose Surface */
  --status-danger-text: 355 100% 80%; /* #fecdd3 (7.8:1 contrast) */
  --status-info-bg: 201 96% 14%;      /* Deep Sky Surface */
  --status-info-text: 204 100% 80%;   /* #bae6fd (7.5:1 contrast) */

  /* Focus Indicator */
  --ring-focus: 142 71% 45%;         /* #22c55e */
}
```

---

## 3. Typography System & Numerical Glyphs

### 3.1 Numerical Glyph Readability (Tabular Numbers)
Financial figures, bank balances, transaction ledgers, share counts, and member IDs must be rendered with tabular numerical figures to eliminate jitter and guarantee columnar alignment:
```css
.tabular-nums,
.tnum,
.font-tabular {
  font-feature-settings: "tnum" 1, "zero" 1;
  font-variant-numeric: tabular-nums slashed-zero;
}
```
All financial numbers must:
1. Use `font-variant-numeric: tabular-nums` or `font-feature-settings: "tnum"`.
2. Right-align in table cells (`text-right`).
3. Display scale-2 fixed-point Decimals (`ETB 1,250.00` / `1,250.00 ብር`).
4. Display accounting format for negative numbers: `(ETB 450.00)`.

### 3.2 Dual-Script Font Families
- **Primary Latin/Fintech**: `Inter`, `-apple-system`, `BlinkMacSystemFont`, `Segoe UI`, `Roboto`, `sans-serif`.
- **Amharic / Ethiopic**: `Noto Sans Ethiopic`, `Nyala`, `Abyssinica SIL`, `sans-serif`.
- **Monospace / Accounting**: `JetBrains Mono`, `Fira Code`, `Courier New`, `monospace`.

```javascript
// tailwind.config.js font definition
fontFamily: {
  sans: ['Inter', 'Noto Sans Ethiopic', 'system-ui', '-apple-system', 'sans-serif'],
  mono: ['JetBrains Mono', 'Fira Code', 'Courier New', 'monospace'],
  ethiopic: ['Noto Sans Ethiopic', 'Nyala', 'Abyssinica SIL', 'sans-serif'],
}
```

### 3.3 Typographic Scale

| Level | Size / Line Height | Weight | Tailwind Utility | Primary Use |
|---|---|---|---|---|
| **Display Metric** | 36px / 44px (2.25rem) | 700 Bold | `text-4xl font-bold tracking-tight tnum` | Executive Dashboard Total Assets |
| **KPI Metric** | 28px / 36px (1.75rem) | 700 Bold | `text-2xl font-bold tracking-tight tnum` | KpiCard Values, Bank Balances |
| **Heading 1** | 24px / 32px (1.5rem) | 700 Bold | `text-2xl font-bold text-gray-900 dark:text-slate-100` | Page Titles, Receipt Header |
| **Heading 2** | 20px / 28px (1.25rem) | 600 SemiBold | `text-xl font-semibold` | Section Titles, Modal Headers |
| **Heading 3** | 16px / 24px (1.0rem) | 600 SemiBold | `text-base font-semibold` | Card Titles, Drawer Section Titles |
| **Body Regular** | 14px / 20px (0.875rem)| 400 Regular | `text-sm font-normal text-gray-700 dark:text-slate-300` | Table Cells, Form Inputs, Paragraphs |
| **Body Medium** | 14px / 20px (0.875rem)| 500 Medium | `text-sm font-medium` | Button Labels, Form Field Labels |
| **Caption / Meta** | 12px / 16px (0.75rem) | 500 Medium | `text-xs text-gray-500 dark:text-slate-400` | Badges, Table Headers, Helper Text |
| **Micro Monospace**| 11px / 14px (0.6875rem)| 600 SemiBold | `text-[11px] font-mono uppercase tracking-wider` | Audit Log Hashes, Bank References |

---

## 4. Spacing, Elevation & Surface Architecture

### 4.1 Spacing Scale (4px Base Grid)
Consistent 4px spatial rhythm eliminates layout fragmentation:
- `4px` (`0.25rem` / `p-1`, `gap-1`): Micro badge padding, inline icon gap.
- `8px` (`0.5rem` / `p-2`, `gap-2`): Input internal padding, compact button padding, table cell vertical gap.
- `12px` (`0.75rem` / `p-3`, `gap-3`): Card header padding compact, toolbar gap.
- `16px` (`1.0rem` / `p-4`, `gap-4`): Standard component padding, table toolbar padding.
- `20px` (`1.25rem` / `p-5`, `gap-5`): Modal body padding, drawer content spacing.
- `24px` (`1.5rem` / `p-6`, `gap-6`): Card container padding, dashboard grid gap.
- `32px` (`2.0rem` / `p-8`, `gap-8`): Page container padding, major section dividers.

### 4.2 Elevation Hierarchy & Restrained Shadows
Fintech institutional surfaces avoid exaggerated drop-shadows in favor of crisp borders and subtle depth:

```css
/* Elevation 0: App Canvas */
.elevation-0 {
  background-color: hsl(var(--bg-app));
}

/* Elevation 1: Fiduciary Card Surface */
.elevation-1 {
  background-color: hsl(var(--bg-surface));
  border: 1px solid hsl(var(--border-subtle));
  box-shadow: 0 1px 2px 0 rgb(0 0 0 / 0.04);
}

/* Elevation 2: Interactive / Elevated Card */
.elevation-2 {
  background-color: hsl(var(--bg-surface-elevated));
  border: 1px solid hsl(var(--border-default));
  box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.06), 0 2px 4px -2px rgb(0 0 0 / 0.04);
}

/* Elevation 3: Modals & Command Palettes */
.elevation-3 {
  background-color: hsl(var(--bg-surface-elevated));
  border: 1px solid hsl(var(--border-subtle));
  box-shadow: 0 20px 25px -5px rgb(0 0 0 / 0.12), 0 8px 10px -6px rgb(0 0 0 / 0.08);
}

/* Elevation 4: Floating Toast Notifications */
.elevation-4 {
  background-color: hsl(var(--bg-surface-elevated));
  border: 1px solid hsl(var(--border-default));
  box-shadow: 0 25px 50px -12px rgb(0 0 0 / 0.20);
}
```

---

## 5. Accessibility Standards (WCAG 2.2 Level AA)

1. **Text Contrast (SC 1.4.3 & 1.4.6)**:
   - Minimum `4.5:1` contrast ratio for normal body text against any background.
   - Minimum `3.0:1` contrast ratio for large text (`>= 18pt` or `>= 14pt bold`) and essential UI graphics/borders.
   - Verified Badge Warning contrast: `#92400e` on `#fffbeb` = `5.8:1` (PASS).
   - Verified Muted Text contrast: `#64748b` on `#ffffff` = `4.6:1` (PASS).
2. **Keyboard Focus Visible (SC 2.4.7 & SC 2.4.13 Focus Not Obscured)**:
   - Visible 2px focus ring (`outline-none ring-2 ring-emerald-600 ring-offset-2`) on all interactive buttons, inputs, tabs, table rows, and links.
   - `focus-visible` pseudo-class ensures mouse clicks do not leave jarring rings while keyboard navigation is impeccably clear.
3. **Focus Trapping & Escape Dismissal (SC 2.1.2 No Keyboard Trap)**:
   - All modals, drawers, and confirmation dialogs trap `Tab` / `Shift+Tab` within the dialog element.
   - Pressing `Escape` closes the top-most dialog and restores focus to the invoking trigger.
4. **ARIA Semantics & Live Regions (SC 4.1.2 & SC 4.1.3)**:
   - Modals use `role="dialog"` or `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, and `aria-describedby`.
   - Error messages inside forms bind with `role="alert"` and `aria-invalid="true"`.
   - Toast notifications utilize `aria-live="polite"` regions.
   - Loading tables convey status without triggering cumulative layout shifts.
5. **Reduced Motion (SC 2.3.3 Animation from Interactions)**:
   - All transitions honor `@media (prefers-reduced-motion: reduce)` by reducing durations to `0ms` or disabling transform scales.

---

## 6. Shared Component Specifications

### 6.1 Button (`Button.tsx`)
- **Variants**:
  - `primary`: Forest green institutional CTA (`bg-emerald-700 hover:bg-emerald-800 text-white dark:bg-emerald-600 dark:hover:bg-emerald-500`).
  - `secondary`: Soft slate action (`bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200`).
  - `outline`: Crisp border CTA (`border border-slate-300 dark:border-slate-700 bg-transparent text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60`).
  - `ghost`: Minimal borderless button (`text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800`).
  - `danger`: High-risk irreversible action (`bg-rose-700 hover:bg-rose-800 text-white dark:bg-rose-600 dark:hover:bg-rose-500`).
  - `success`: Approved / verified action (`bg-green-700 hover:bg-green-800 text-white dark:bg-green-600 dark:hover:bg-green-500`).
- **Sizes**: `sm` (px-2.5 py-1.5 text-xs), `md` (px-4 py-2 text-sm), `lg` (px-6 py-3 text-base).
- **Features**: Accessible focus rings, `isLoading` with spinning indicator, disabled state opacity `0.5`, subtle active press scale `active:scale-[0.98]`.

### 6.2 Badge (`Badge.tsx`)
- **WCAG 2.2 AA Contrast Compliance**:
  - `success`: Active members, verified deposits, disbursed vouchers (`bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800/60`).
  - `warning`: Pending approvals, unreferenced suspense, draft vouchers (`bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-800/60`, contrast `5.8:1`).
  - `danger`: Exited members, rejected expenses, arrears alerts (`bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/40 dark:text-rose-200 dark:border-rose-800/60`, contrast `6.1:1`).
  - `info`: Under construction, administrative maintenance (`bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-950/40 dark:text-sky-200 dark:border-sky-800/60`, contrast `5.5:1`).
  - `neutral`: Inactive or draft records (`bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800/60 dark:text-slate-200 dark:border-slate-700`).
  - `primary`: Cooperative core badge (`bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-900/40 dark:text-emerald-200 dark:border-emerald-700`).
- **Auto-Resolution**: Maps domain statuses (`ACTIVE`, `VERIFIED`, `APPROVED`, `SUBMITTED`, `EXITED`, etc.) automatically.

### 6.3 Card (`Card.tsx`)
- **Structure**: `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter`.
- **Variants**: `default` (restrained 1px border), `elevated` (subtle shadow), `subtle` (light gray wash), `outline` (crisp divider), `interactive` (hover border highlight and subtle lift).
- **Dark Mode Support**: Seamless transition from light ivory cards to deep midnight navy containers (`dark:bg-slate-900/90 dark:border-slate-800`).

### 6.4 FormField (`FormField.tsx`)
- **Accessibility Integration**:
  - Automatically correlates label with input via `htmlFor={id}`.
  - Generates accessible IDs for error messages (`role="alert"` with `id={`${id}-error`}`).
  - Generates accessible IDs for helper text (`id={`${id}-helper`}`).
  - Injects `aria-invalid` and `aria-describedby` when errors or helpers are present.
  - Visual required asterisk indicator (`text-rose-500`).

### 6.5 KPI Metric Card (`KpiCard.tsx`)
- **Institutional Metric Presentation**:
  - Prominent numerical value formatted with `font-tabular` and tabular figure settings (`tnum`).
  - Primary title with uppercase tracking.
  - Subtitle clarifying context (e.g., "150 active members" or "100% equilibrium").
  - Trend Indicator with positive/negative badge (`+5.4% vs last quarter`).
  - Dedicated icon badge with restrained background tint.
  - Built-in `isLoading` shimmer state using `<Skeleton>`.
  - ARIA `role="status"` with comprehensive accessible text.

### 6.6 Shimmer Loading Skeletons (`Skeleton.tsx` & `TableSkeleton.tsx`)
- **Cumulative Layout Shift (CLS) Prevention**:
  - `Skeleton`: Pulsing, linear shimmer gradient placeholder (`bg-slate-200 dark:bg-slate-800`).
  - `TableSkeleton`: Configurable row and column counts with randomized width pulses to simulate real ledger text and prevent screen jumping during network fetches.

### 6.7 Empty State (`EmptyState.tsx`)
- **Restrained Guidance**:
  - Prominent Lucide icon enclosed in subtle circular badge.
  - Clear heading explaining the absence of records.
  - Informative descriptive paragraph explaining next steps.
  - Optional primary Call to Action (CTA) button and secondary helper.

### 6.8 Modal Dialog (`Modal.tsx`)
- **Full ARIA & Focus Trap Semantics**:
  - `role="dialog"`, `aria-modal="true"`.
  - `aria-labelledby` linking to modal title; `aria-describedby` linking to modal content.
  - Focus Trap active while open: cycles focus inside dialog on `Tab` / `Shift+Tab`.
  - Focus Restoration: Remembers trigger element and restores focus upon dismissal.
  - Close button with `aria-label="Close dialog"`.
  - Keyboard Escape dismissal and body scroll lock.

### 6.9 Confirmation Modal (`ConfirmationModal.tsx`)
- **Replacement for `window.confirm()` and `alert()`**:
  - Accessible 2-step confirmation modal with `role="alertdialog"`.
  - Variants: `danger` (destructive deletes/deactivations), `warning` (Maker-Checker actions), `primary` (standard confirmations).
  - Explicit confirm and cancel actions with loading state guard to prevent double-submissions.

### 6.10 Accessible Data Table (`DataTable.tsx`)
- **Full Accessibility Overhaul**:
  - Accessible column headers with `scope="col"`.
  - Row keyboard interaction: When `onRowClick` is provided, rows receive `tabIndex={0}`, `role="button"`, and keyboard triggers for Enter and Space keys.
  - Column sorting indicators with visual chevron and `aria-sort="ascending" | "descending" | "none"`.
  - Accessible pagination controls with descriptive `aria-label="Previous page"` and `aria-label="Next page"`.
  - Tabular skeleton loading state preventing layout jumping.
  - Institutional empty state integration via `EmptyState`.

---

## 7. Quality Checklist & Verification Protocol

- [x] All color tokens defined as HSL tuples supporting Tailwind alpha modifiers.
- [x] Warning badge contrast exceeds WCAG 2.2 AA minimum (`5.8:1 >= 4.5:1`).
- [x] Muted text contrast exceeds WCAG 2.2 AA minimum (`4.6:1 >= 4.5:1`).
- [x] Tabular number glyph utility classes (`.tabular-nums`, `.tnum`) active.
- [x] Amharic Ethiopic font family fallbacks configured.
- [x] Dark mode implemented with zero layout regressions.
- [x] Zero TypeScript compilation errors (`npm.cmd run build` exit code 0).
