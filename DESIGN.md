# MarketSignalNote V2 Design System

## 1. Atmosphere & Identity

MarketSignalNote V2는 초보 운영자도 현재 상태와 다음 조치를 빠르게
판단할 수 있는 조용한 투자 브리핑 관제 화면이다. 정보 밀도는 높지만
마케팅 화면처럼 과장하지 않는다. 시그니처는 청록색 단일 강조선과
단계별 파이프라인 상태다. 색상만으로 의미를 전달하지 않고 상태명,
아이콘, 원인과 다음 조치를 함께 표시한다.

## 2. Color

### Palette

| Role | Token | Light | Dark | Usage |
|---|---|---|---|---|
| Surface/primary | `--surface-primary` | `#ffffff` | `#111315` | 페이지 배경 |
| Surface/secondary | `--surface-secondary` | `#f5f7f8` | `#1a1d20` | 보조 밴드와 패널 |
| Surface/elevated | `--surface-elevated` | `#ffffff` | `#22262a` | 입력과 활성 내비게이션 |
| Text/primary | `--text-primary` | `#171a1c` | `#f4f6f7` | 제목과 본문 |
| Text/secondary | `--text-secondary` | `#5d656b` | `#adb5ba` | 설명과 메타데이터 |
| Text/tertiary | `--text-tertiary` | `#7b858c` | `#889198` | 비활성 정보 |
| Text/on accent | `--text-on-accent` | `#ffffff` | `#111315` | 강조 버튼과 브랜드 마크 전경 |
| Border/default | `--border-default` | `#d7dde1` | `#394047` | 주요 구분선 |
| Border/subtle | `--border-subtle` | `#e9edf0` | `#2b3035` | 보조 구분선 |
| Accent/primary | `--accent-primary` | `#006d77` | `#5bc0c8` | 주요 명령과 현재 위치 |
| Accent/hover | `--accent-hover` | `#005a63` | `#83d3d9` | hover |
| Status/success | `--status-success` | `#18794e` | `#5ccb98` | 정상과 완료 |
| Status/warning | `--status-warning` | `#a15c00` | `#f4b860` | 주의와 검토 |
| Status/error | `--status-error` | `#b42318` | `#ff8a80` | 실패와 차단 |
| Status/info | `--status-info` | `#2457a7` | `#8bb5ff` | 실행 중과 안내 |

### Rules

- 강조색은 조작, 링크, 현재 위치에만 사용한다.
- 상태는 색상과 함께 텍스트 및 형태로 표시한다.
- 배경 장식용 gradient, orb, bokeh를 사용하지 않는다.
- 새 색상이 필요하면 이 표에 의미와 사용 범위를 먼저 추가한다.

## 3. Typography

### Scale

| Level | Size | Weight | Line Height | Tracking | Usage |
|---|---:|---:|---:|---:|---|
| H1 | `28px` | 700 | 1.3 | 0 | 페이지 제목 |
| H2 | `22px` | 700 | 1.4 | 섹션 제목 |
| H3 | `18px` | 700 | 1.45 | 항목 제목 |
| Body | `16px` | 400 | 1.6 | 기본 본문 |
| Body/sm | `14px` | 400 | 1.5 | 보조 설명 |
| Caption | `12px` | 600 | 1.4 | 상태와 메타데이터 |
| Metric | `28px` | 700 | 1.3 | 요약 숫자 |

### Font Stack

- Primary: `system-ui`, `-apple-system`, `"Segoe UI"`, `"Noto Sans KR"`,
  `"Malgun Gothic"`, `sans-serif`
- Mono: `"Cascadia Mono"`, `"SFMono-Regular"`, `Consolas`, `monospace`

### Rules

- letter spacing은 모든 크기에서 `0`으로 유지한다.
- 운영 숫자는 tabular figures를 사용한다.
- 본문은 14px 아래로 내리지 않는다.
- 버튼과 compact panel에서 hero 크기 글자를 사용하지 않는다.

## 4. Spacing & Layout

### Base Unit

모든 간격은 4px 기반이다.

| Token | Value | Usage |
|---|---:|---|
| `--space-1` | `4px` | 아이콘과 라벨 |
| `--space-2` | `8px` | compact group |
| `--space-3` | `12px` | 입력 내부와 행 간격 |
| `--space-4` | `16px` | 기본 패널 간격 |
| `--space-5` | `20px` | 편안한 내부 간격 |
| `--space-6` | `24px` | 섹션 내부 간격 |
| `--space-8` | `32px` | 섹션 간격 |
| `--space-10` | `40px` | 데스크톱 페이지 여백 |

### Grid

- Desktop navigation: 240px sidebar
- Main content: 최대 1440px
- Tablet breakpoint: 1024px 미만에서 bottom navigation
- Mobile breakpoint: 640px 미만
- Mobile page margin: 16px
- 조작 대상 최소 크기: 44px

### Rules

- 고정 형식 컨트롤은 grid track과 최소 높이를 지정해 상태 변화에 흔들리지
  않게 한다.
- 모바일에서 가로 스크롤을 만들지 않는다.
- 카드 안에 카드를 중첩하지 않는다.
- 페이지 섹션은 full-width band 또는 구분선 기반의 unframed layout으로 둔다.

## 5. Components

### Navigation

- **Structure**: desktop sidebar, mobile bottom navigation
- **States**: default, current, hover, focus
- **Accessibility**: 현재 링크에 `aria-current="page"`
- **Spacing**: `--space-2`, `--space-3`, `--space-4`, `--space-6`

### Status Row

- **Structure**: briefing identity, pipeline stages, final outcome
- **Variants**: normal, running, review, failed, pending
- **Accessibility**: 색상 외에 상태 라벨을 항상 표시
- **Mobile**: 한 열 timeline으로 재배치

### Status Badge

- **Structure**: 상태 점, 한국어 라벨
- **Variants**: normal, running, review, failed, pending
- **Dimensions**: 최소 높이 28px, 내용 변화로 행 높이가 변하지 않음

### Action Form

- **Structure**: 대상 선택, 고정 preset 선택, 영향 요약, 명령 버튼
- **States**: enabled, disabled, validating, failed, accepted
- **Accessibility**: label과 fieldset/legend를 사용하고 오류는 inline status로 표시
- **Safety**: 브라우저가 임의 env/args를 제출할 수 없음

### Confirmation Panel

- **Structure**: 작업명, 대상, 현재 상태, 변경 후 상태, 영향, 만료 시각,
  취소와 최종 확인
- **Variants**: standard, elevated-risk, live-send
- **Accessibility**: 별도 페이지 또는 inline section으로 제공하며 키보드 focus
  순서를 보존
- **Safety**: 위험 조작은 한 번 사용 가능한 짧은 수명 확인 토큰 필요

### Operation Control Row

- **Structure**: 브리핑 식별, 현재 LLM/Telegram/Scheduler 상태, 서버 정의 명령
- **Variants**: safe, warning, live-capable
- **Desktop**: 상태와 명령을 한 행에서 비교
- **Mobile**: 식별, 상태, 명령을 세로로 재배치하고 동일 명령을 모두 유지
- **Safety**: 임의 env, args, 모델명, 호출 예산 입력을 제공하지 않음

### Incident Action

- **Structure**: 브리핑, 심각도, 원인, 영향, 권장 복구 순서
- **Source**: 승인된 incident action catalog만 사용
- **Rule**: UI가 복구 문구나 명령을 임의 생성하지 않음

## 6. Motion & Interaction

| Type | Duration | Easing | Usage |
|---|---:|---|---|
| Micro | 120ms | ease-out | hover와 선택 상태 |
| Standard | 240ms | ease-in-out | 확인 패널과 상태 전환 |

- `transform`과 `opacity`만 애니메이션한다.
- hover, active, focus-visible, disabled 상태를 모두 제공한다.
- `prefers-reduced-motion`에서는 비필수 전환을 제거한다.
- 자동 실행 중에도 layout이 움직이지 않도록 고정 높이 상태 영역을 사용한다.

## 7. Depth & Surface

Depth 전략은 `borders-only`다.

- 주요 영역: `1px solid var(--border-default)`
- 보조 영역: `1px solid var(--border-subtle)`
- 상태 강조: 3px 또는 4px 좌측 border
- 카드 반경: 최대 6px
- 그림자는 사용하지 않는다.
- modal보다 inline confirmation page/section을 우선한다.
