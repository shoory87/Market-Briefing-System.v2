# MarketSignalNote V2 Design System

## 1. Atmosphere & Identity

초보 운영자도 현재 상태와 다음 행동을 즉시 이해하는 조용한 운영 제어실을 지향한다. 화면의 시그니처는 `시간 순서와 상태`다. 장식보다 브리핑 타임라인, 문제의 영향, 추천 조치를 먼저 보이며 PC와 모바일에서 같은 기능을 제공한다.

## 2. Color

### Palette

| Role | Token | Light | Dark | Usage |
|---|---|---:|---:|---|
| Surface/primary | `--surface-primary` | `#FFFFFF` | `#111315` | Page background |
| Surface/secondary | `--surface-secondary` | `#F5F7F8` | `#1A1D20` | Repeated rows and panels |
| Surface/elevated | `--surface-elevated` | `#FFFFFF` | `#22262A` | Dialogs and drawers |
| Text/primary | `--text-primary` | `#171A1C` | `#F4F6F7` | Main copy |
| Text/secondary | `--text-secondary` | `#5D656B` | `#ADB5BA` | Supporting copy |
| Text/tertiary | `--text-tertiary` | `#7B858C` | `#889198` | Metadata and disabled copy |
| Border/default | `--border-default` | `#D7DDE1` | `#394047` | Component boundaries |
| Border/subtle | `--border-subtle` | `#E9EDF0` | `#2B3035` | Row dividers |
| Accent/primary | `--accent-primary` | `#006D77` | `#5BC0C8` | Primary actions and focus |
| Accent/hover | `--accent-hover` | `#005A63` | `#83D3D9` | Interactive hover |
| Status/success | `--status-success` | `#18794E` | `#5CCB98` | Normal and completed |
| Status/warning | `--status-warning` | `#A15C00` | `#F4B860` | Review required |
| Status/error | `--status-error` | `#B42318` | `#FF8A80` | Failed and blocked |
| Status/info | `--status-info` | `#2457A7` | `#8BB5FF` | Running and informational |
| Market/up | `--market-up` | `#C23B3B` | `#FF8E8E` | Market direction only |
| Market/down | `--market-down` | `#2B64B1` | `#8BB5FF` | Market direction only |

### Rules

- Neutral surfaces dominate; semantic colors explain state and are never decorative.
- Status color always appears with an icon and text. Color alone never carries meaning.
- Market direction colors are not reused for operational success or failure.
- New colors must be added here before use.

## 3. Typography

### Scale

| Level | Size | Weight | Line Height | Usage |
|---|---:|---:|---:|---|
| H1 | 28px | 700 | 1.3 | Page title |
| H2 | 22px | 700 | 1.4 | Major section |
| H3 | 18px | 600 | 1.45 | Panel and row title |
| Body/lg | 17px | 500 | 1.6 | Important conclusion |
| Body | 16px | 400 | 1.6 | Default text |
| Body/sm | 14px | 400 | 1.5 | Supporting information |
| Caption | 12px | 500 | 1.45 | Time and metadata |

### Font Stack

- Primary: `system-ui, -apple-system, "Segoe UI", "Noto Sans KR", "Malgun Gothic", sans-serif`
- Mono: `"Cascadia Mono", "SFMono-Regular", Consolas, monospace`

### Rules

- Body text is never smaller than 14px except metadata captions.
- Letter spacing is always `0`.
- Font size never scales with viewport width.
- Long Korean labels wrap without truncating essential status information.

## 4. Spacing & Layout

Base unit is 4px. Tokens: `--space-1: 4px`, `--space-2: 8px`, `--space-3: 12px`, `--space-4: 16px`, `--space-5: 20px`, `--space-6: 24px`, `--space-8: 32px`, `--space-10: 40px`, `--space-12: 48px`.

- Maximum content width: 1440px.
- Desktop: fixed 240px navigation and fluid work area.
- Mobile: one-column work area with bottom navigation and full-width action drawer.
- Breakpoints: 640px, 768px, 1024px, 1280px.
- Fixed controls use stable dimensions; dynamic labels do not shift surrounding layout.
- Cards are used only for repeated briefing/action items and modals. Page sections are unframed.
- Repeated item and dialog radius is 6px; controls use 4px. Pills are reserved for compact status only.

## 5. Components

### App Shell
- Desktop sidebar and mobile bottom navigation expose the same routes.
- Keyboard focus follows visual order and current route is announced.

### Briefing Timeline Row
- Shows scheduled time, briefing name, four pipeline states, final status, and primary safe action.
- Variants: normal, running, review, failed, not-due.
- Mobile changes layout, not available information or actions.

### Status Indicator
- Lucide icon, short Korean label, and semantic color.
- Variants: 정상, 진행 중, 주의, 실패, 미실행.
- Never use an unlabeled colored dot.

### Action Center Item
- Shows problem, operational impact, plain-language cause, and recommended action.
- Dry-run actions require confirmation and expose the exact safe runtime mode.
- Reads labels and approval policy from `configs/incident_action_catalog.example.json`.
- Never renders an executable command supplied by an artifact or LLM output.

### Score Explanation
- Shows total quality score and deducted dimensions without gamified decoration.
- Every deduction links to the relevant issue code and evidence summary.

### Artifact Comparison
- Tabs: 생성문, 보정문, 최종 발송문.
- Differences are readable on mobile without horizontal page scrolling.

### Confirmation Drawer
- Used for dry-run execution on both mobile and desktop.
- States target briefing, LLM mode, call budget, Telegram mode, and audit-log behavior.

## 6. Motion & Interaction

- Micro: 120ms ease-out for button and status feedback.
- Standard: 220ms ease-in-out for drawers and tab transitions.
- Animate only transform and opacity.
- Respect `prefers-reduced-motion`.
- Every action supports pointer, keyboard, and touch with at least 44px targets.
- Auto-refresh never steals focus or moves an open action panel.

## 7. Depth & Surface

Strategy: `borders-only`.

- Default: `1px solid var(--border-default)`.
- Subtle: `1px solid var(--border-subtle)`.
- No decorative shadows, gradients, glass effects, or floating section cards.
- Dialogs use border and backdrop contrast, not shadow-heavy elevation.
