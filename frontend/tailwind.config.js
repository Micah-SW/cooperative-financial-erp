/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Noto Sans Ethiopic', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Courier New', 'monospace'],
        ethiopic: ['Noto Sans Ethiopic', 'Nyala', 'Abyssinica SIL', 'sans-serif'],
      },
      colors: {
        emerald: { 50:'#eff9f6',100:'#d8f0ea',200:'#b1e4d9',300:'#82d6c6',400:'#54bdad',500:'#219a8b',600:'#11796e',700:'#095952',800:'#114b46',900:'#103e3b',950:'#0b2928' },
        app: 'hsl(var(--bg-app) / <alpha-value>)',
        surface: {
          DEFAULT: 'hsl(var(--bg-surface) / <alpha-value>)',
          elevated: 'hsl(var(--bg-surface-elevated) / <alpha-value>)',
          subtle: 'hsl(var(--bg-surface-subtle) / <alpha-value>)',
        },
        primary: {
          DEFAULT: 'hsl(var(--text-primary) / <alpha-value>)',
          secondary: 'hsl(var(--text-secondary) / <alpha-value>)',
          muted: 'hsl(var(--text-muted) / <alpha-value>)',
        },
        border: {
          subtle: 'hsl(var(--border-subtle) / <alpha-value>)',
          DEFAULT: 'hsl(var(--border-default) / <alpha-value>)',
        },
        brand: {
          DEFAULT: 'hsl(var(--brand-primary) / <alpha-value>)',
          hover: 'hsl(var(--brand-primary-hover) / <alpha-value>)',
          surface: 'hsl(var(--brand-surface) / <alpha-value>)',
          accent: 'hsl(var(--brand-accent) / <alpha-value>)',
          50: '#f0fdf4',
          100: '#dcfce7',
          200: '#bbf7d0',
          300: '#86efac',
          400: '#4ade80',
          500: '#22c55e',
          600: '#16a34a',
          700: '#15803d',
          800: '#166534',
          900: '#14532d',
          950: '#052e16',
        },
        status: {
          success: {
            bg: 'hsl(var(--status-success-bg) / <alpha-value>)',
            text: 'hsl(var(--status-success-text) / <alpha-value>)',
          },
          warning: {
            bg: 'hsl(var(--status-warning-bg) / <alpha-value>)',
            text: 'hsl(var(--status-warning-text) / <alpha-value>)',
          },
          danger: {
            bg: 'hsl(var(--status-danger-bg) / <alpha-value>)',
            text: 'hsl(var(--status-danger-text) / <alpha-value>)',
          },
          info: {
            bg: 'hsl(var(--status-info-bg) / <alpha-value>)',
            text: 'hsl(var(--status-info-text) / <alpha-value>)',
          },
        },
      },
      boxShadow: {
        'subtle': '0 1px 2px 0 rgb(0 0 0 / 0.04)',
        'elevated': '0 4px 6px -1px rgb(0 0 0 / 0.06), 0 2px 4px -2px rgb(0 0 0 / 0.04)',
        'modal': '0 20px 25px -5px rgb(0 0 0 / 0.12), 0 8px 10px -6px rgb(0 0 0 / 0.08)',
      },
    },
  },
  plugins: [],
}
