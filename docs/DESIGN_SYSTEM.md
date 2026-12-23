# ARTHA Web Design System

**Stack:** Next.js 16.5.3 · React 19 · Tailwind CSS v4 · Lucide React

---

## 1. Color Tokens (`apps/web/src/app/globals.css`)

| Token | Value | Usage |
| --- | --- | --- |
| `--artha-navy-deep` | `#0B1324` | Primary sidebar background |
| `--artha-navy` | `#0F172A` | Primary headings & high-contrast ink |
| `--artha-blue` | `#1D4ED8` | Primary CTA buttons, active focus rings, chart bars |
| `--artha-bg` | `#F8FAFC` | Application canvas background |
| `--artha-surface` | `#FFFFFF` | Cards, tables, top bar, modals |
| `--artha-border` | `#E2E8F0` | 1px subtle structural borders |

## 2. Typography & Numeric Discipline

- System sans stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, ...`) with `antialiased` rendering.
- All monetary amounts (INR), counts, percentages, and risk scores use `.tabular-nums` for vertical alignment.

## 3. Core Component Inventory (`apps/web/src/components/`)

- `ui/Button.tsx` — `primary`, `secondary`, `ghost`, `danger`
- `ui/Card.tsx` — `Card`, `CardHeader`, `CardBody`
- `ui/Input.tsx` — `TextInput`, `SelectInput`
- `ui/Table.tsx` — `DataTableShell`
- `ui/Dialog.tsx` — `ModalDialog`
- `ui/Chart.tsx` — `HorizontalDistributionChart`, `ActivitySparkBars`
- `MetricCard.tsx` — KPI summary cards with semantic left border accent
- `StatusBadge.tsx` — Consistent severity, lifecycle, consent, and debit/credit badges
- `DataState.tsx` — `LoadingState`, `ErrorState` (with retry), and `EmptyState`
- `TraceGraphSvg.tsx` — Interactive SVG relationship graph with zoom and observed/inferred filtering
