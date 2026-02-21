# CLAUDE.md — AI Assistant Guide for langflow-test

This file provides context, conventions, and workflows for AI assistants (Claude and others) working on this repository.

---

## Project Overview

이 레포는 **FigJam 인터뷰 순서도 생성기** 프로젝트입니다. 음성 인식으로 인터뷰 내용을 실시간으로 받아 Claude AI가 순서도를 생성하고, FigJam 캔버스에 자동으로 그려주는 시스템입니다.

- **구성**: FastAPI 백엔드 + FigJam 플러그인 (단일 `ui.html` 통합)
- **AI**: Claude API (`claude-sonnet-4-6`) — 전사 텍스트를 분석해 flowchart JSON 추출
- **통신**: WebSocket (세션 기반 브로드캐스트) — 백엔드 ↔ FigJam 플러그인 실시간 동기화

> Langflow 관련 섹션(하단)은 이 프로젝트의 향후 확장을 위해 참고용으로 유지합니다.

---

## 실제 파일 구조

```
.
├── backend/
│   ├── main.py              # FastAPI WebSocket 서버 (세션 관리, 브로드캐스트)
│   ├── claude_service.py    # Claude API 호출 — transcript → flowchart JSON 추출
│   └── requirements.txt     # Python 의존성
├── figjam-plugin/
│   ├── manifest.json        # FigJam 플러그인 메타데이터 (네트워크 허용 도메인 포함)
│   ├── ui.html              # 플러그인 패널 UI (마이크·전사·세션 관리 통합)
│   └── code.js              # 플러그인 메인 스레드 — FigJam 캔버스 드로잉
├── web-app/
│   └── index.html           # 독립 실행 가능한 폴백 웹앱 (브라우저에서 직접 열기용)
└── CLAUDE.md
```

---

## 아키텍처 흐름

```
[브라우저 마이크]
      │  Web Speech API (ui.html)
      ▼
[FigJam 플러그인 ui.html]
      │  WebSocket /ws/{session_id}
      ▼
[FastAPI 백엔드 :8000]
      │  Claude API 호출 (claude_service.py)
      ▼
[Claude claude-sonnet-4-6]
      │  flowchart JSON 반환
      ▼
[백엔드 → 세션 내 모든 클라이언트 broadcast]
      │  ws message: { type: "flowchart_update", data: {...} }
      ▼
[ui.html] → parent.postMessage → [code.js] → FigJam 캔버스 드로잉
```

---

## 백엔드 실행

```bash
cd backend
pip install -r requirements.txt
# 또는
uv pip install -r requirements.txt

# ANTHROPIC_API_KEY 환경변수 필요
export ANTHROPIC_API_KEY=sk-ant-...

uvicorn main:app --reload --port 8000
```

### 주요 API 엔드포인트
| 엔드포인트 | 설명 |
|-----------|------|
| `GET /session` | 새 세션 생성 (8자리 ID 반환) |
| `GET /app` | 녹음 웹앱(`web-app/index.html`) 서빙 — `?session=xxx` 파라미터로 자동 연결 |
| `WS /ws/{session_id}` | WebSocket 연결 — transcript 수신, flowchart 브로드캐스트 |

### WebSocket 메시지 형식
```json
// 클라이언트 → 서버
{ "type": "transcript", "text": "...", "role": "interviewee" }
{ "type": "clear" }

// 서버 → 클라이언트 (broadcast)
{ "type": "flowchart_update", "data": { "nodes": [...], "edges": [...] } }
{ "type": "processing" }
```

### Flowchart JSON 스키마
```json
{
  "nodes": [
    { "id": "n1", "type": "start|end|process|decision", "label": "...", "description": "..." }
  ],
  "edges": [
    { "id": "e1", "from": "n1", "to": "n2", "label": "..." }
  ]
}
```

---

## FigJam 플러그인

### 설치 방법
1. FigJam 열기
2. 플러그인 메뉴 → "개발 중인 플러그인 가져오기"
3. `figjam-plugin/manifest.json` 선택

### manifest.json 네트워크 설정
```json
{
  "networkAccess": {
    "allowedDomains": ["none"],
    "devAllowedDomains": ["http://localhost:8000", "ws://localhost:8000"]
  }
}
```
- 프로덕션 배포 시 `allowedDomains`에 실제 도메인 추가 필요

### ui.html — 통합 패널
`ui.html` 하나에 다음이 모두 통합되어 있습니다:
- **세션 관리**: 백엔드 URL + 세션 ID 입력, 새 세션 생성, WebSocket 연결/해제
- **음성 녹음**: Web Speech API (`SpeechRecognition`), 연속 인식, 자동 재시작
- **역할 전환**: 인터뷰어 / 인터뷰이 토글
- **언어 선택**: 한국어, English, 日本語, 中文
- **전사 표시**: 실시간 중간 결과(이탤릭) + 확정 발화 목록
- **캔버스 제어**: FigJam 캔버스 초기화, 플러그인 닫기

> **중요**: `web-app/index.html`은 별도 브라우저 창으로 여는 폴백용입니다.
> FigJam 플러그인을 쓸 때는 `ui.html`만 사용하면 됩니다.

### code.js — 캔버스 드로잉
- `ui.html`로부터 `parent.postMessage`를 통해 `UPDATE_FLOWCHART` 메시지를 수신
- `computeLayout()` — Kahn's BFS 알고리즘으로 노드 레벨 계산 후 좌표 배치
- `updateFlowchart()` — `ShapeWithText` (노드) + `Connector` (엣지) 생성/업데이트/삭제
- `applyNodeStyle()` — 노드 타입별 색상/도형 적용

#### 노드 타입 → 도형/색상
| 타입 | 도형 | 색상 |
|------|------|------|
| `start` | ROUNDED_RECTANGLE | 초록 |
| `end` | ROUNDED_RECTANGLE | 빨강 |
| `process` | SQUARE | 파랑 |
| `decision` | DIAMOND | 주황 |

#### 레이아웃 상수 (`code.js`)
```js
const NODE_W   = 220;   // 노드 너비 (px)
const NODE_H   = 80;    // 노드 높이 (px)
const DEC_SIZE = 110;   // decision 다이아몬드 크기
const V_GAP    = 70;    // 수직 간격
const H_GAP    = 80;    // 수평 간격
```

---

### 3. FigJam 플러그인 — 마이크 미지원 (SpeechRecognition)
- **증상**: FigJam 플러그인 패널에서 마이크 버튼을 눌러도 음성 인식이 동작하지 않음
- **원인**: FigJam 플러그인 UI는 샌드박스 iframe으로 실행되며, `window.SpeechRecognition` / `window.webkitSpeechRecognition`이 노출되지 않음. `getUserMedia` (저수준 마이크 접근)는 동작하지만 고수준 음성 인식 API는 차단됨.
- **해결**: 마이크 버튼 클릭 시 `figma.openExternal()`로 시스템 브라우저에서 녹음 앱을 열도록 변경 (commit: 아래)
  - `backend/main.py`에 `GET /app` 엔드포인트 추가 → `web-app/index.html` 서빙
  - `web-app/index.html`에 URL 파라미터 `?session=xxx` 자동 읽기 추가 (세션 자동 연결)
  - `code.js`에 `OPEN_EXTERNAL` 메시지 핸들러 추가 → `figma.openExternal(url)` 호출
  - `ui.html` 로드 시 `SpeechRecognition` 유무 감지 → 미지원 시 안내 문구 + 버튼 색상 변경

**현재 사용 흐름 (FigJam 플러그인)**:
1. FigJam 플러그인에서 세션 생성 또는 ID 입력 후 연결
2. 🎙 버튼 클릭 → 브라우저에서 `http://localhost:8000/app?session=xxx` 자동 열림
3. 브라우저에서 녹음 진행 → 전사 → 백엔드로 전송
4. 백엔드가 Claude로 순서도 생성 → FigJam 플러그인에 broadcast → 캔버스 드로잉

---

## 알려진 버그 및 수정 이력

### 1. FigJam 플러그인 JS 엔진 — `??` 연산자 미지원
- **증상**: `Syntax error: Unexpected token ?` 로그
- **원인**: FigJam 플러그인 샌드박스가 구버전 JS 엔진 사용 → nullish coalescing(`??`) 미지원
- **수정**: `a ?? b` → `a !== undefined ? a : b` 로 전부 교체 (commit: `27bc851`)

### 2. BFS 레이아웃 버그 — 순서도가 캔버스에 안 그려짐
- **증상**: 플러그인 연결되고 메시지는 수신되지만 FigJam에 도형이 나타나지 않음
- **원인**: `code.js`의 `computeLayout()` BFS에서 `!(next in level)` 가드 버그
  ```js
  // 버그: level[next]를 바로 윗줄에서 이미 세팅하므로 조건이 항상 false
  level[next] = Math.max(...);           // ← 여기서 세팅
  if (inDeg[next] <= 0 && !(next in level)) {  // ← 항상 false!
    queue.push(next);                    // ← 절대 실행 안 됨
  }
  ```
  결과: 루트 노드 외 모든 노드가 레벨 0으로 겹쳐서 그려짐
- **수정**: `&& !(next in level)` 제거. `inDeg` 카운터만으로 중복 방지 (commit: `4bdde76`)

---

## 개발 시 주의사항

- **`??` 사용 금지** (`code.js`): FigJam 샌드박스 JS 엔진 미지원. 항상 `!== undefined ? ... : ...` 사용
- **`?.` (optional chaining) 사용 여부 미확인**: 동일한 이유로 피하는 것 권장
- **플러그인 패널 크기**: `figma.showUI(__html__, { width: 400, height: 620 })`으로 고정됨
- **네트워크 접근**: `manifest.json`의 `devAllowedDomains`에 명시된 도메인만 허용
- **세션은 인메모리**: 백엔드 재시작 시 모든 세션 데이터 소멸
- **`clearAll()` 동작**: 플러그인이 생성한 FigJam 노드/엣지만 삭제 (pluginData로 식별)

---

---

## Directory Structure (Typical Langflow Project)

```
.
├── src/
│   ├── backend/            # Python FastAPI backend
│   │   ├── base/           # Core Langflow framework code
│   │   │   └── langflow/
│   │   │       ├── api/            # REST API routes
│   │   │       ├── components/     # Built-in flow components
│   │   │       ├── graph/          # Flow graph execution engine
│   │   │       ├── services/       # Business logic services
│   │   │       ├── schema/         # Pydantic/SQLModel schemas
│   │   │       └── main.py         # FastAPI application entry point
│   │   └── tests/          # Backend tests (pytest)
│   └── frontend/           # React + TypeScript frontend
│       ├── src/
│       │   ├── components/ # Reusable UI components
│       │   ├── pages/      # Page-level components
│       │   ├── hooks/      # Custom React hooks
│       │   ├── stores/     # Zustand state stores
│       │   ├── types/      # TypeScript type definitions
│       │   └── utils/      # Utility functions
│       ├── package.json
│       └── vite.config.ts
├── docker/                 # Docker configuration
├── docs/                   # Project documentation
├── scripts/                # Utility and automation scripts
├── pyproject.toml          # Python project configuration (uv/poetry)
├── docker-compose.yml      # Local development stack
└── CLAUDE.md               # This file
```

---

## Technology Stack

### Backend
| Tool | Purpose |
|------|---------|
| Python 3.10+ | Primary backend language |
| FastAPI | REST API framework |
| SQLModel | ORM (built on SQLAlchemy + Pydantic) |
| Alembic | Database migrations |
| uv | Python package manager (preferred over pip/poetry) |
| pytest | Testing framework |
| ruff | Linting and formatting |
| mypy | Static type checking |

### Frontend
| Tool | Purpose |
|------|---------|
| TypeScript | Primary frontend language |
| React 18 | UI framework |
| Vite | Build tool |
| Tailwind CSS | Styling |
| shadcn/ui | Component library |
| Zustand | State management |
| React Query | Server state and data fetching |
| pnpm | Package manager |

### Infrastructure
| Tool | Purpose |
|------|---------|
| PostgreSQL | Production database |
| SQLite | Default local development database |
| Redis | Optional caching and queuing |
| Docker / Docker Compose | Containerization |

---

## Development Setup

### Prerequisites
- Python 3.10 or higher
- Node.js 18+ and pnpm
- uv (`pip install uv` or `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Docker and Docker Compose (optional, for full stack)

### Backend Setup
```bash
# Install Python dependencies
uv sync

# Activate virtual environment
source .venv/bin/activate  # Linux/macOS
# OR
.venv\Scripts\activate     # Windows

# Run database migrations
uv run alembic upgrade head

# Start backend dev server
uv run python -m langflow run --dev
# OR
make backend
```

### Frontend Setup
```bash
cd src/frontend

# Install dependencies
pnpm install

# Start dev server (proxies API to backend)
pnpm dev
# OR from root
make frontend
```

### Full Stack via Docker
```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f langflow
```

---

## Common Development Commands

### Backend
```bash
# Run all tests
uv run pytest src/backend/tests/

# Run a specific test file
uv run pytest src/backend/tests/unit/test_components.py -v

# Run tests with coverage
uv run pytest --cov=langflow --cov-report=html

# Lint and format
uv run ruff check .
uv run ruff format .

# Type check
uv run mypy src/backend/base/langflow

# Generate new migration
uv run alembic revision --autogenerate -m "describe change"

# Apply migrations
uv run alembic upgrade head

# Rollback one migration
uv run alembic downgrade -1
```

### Frontend
```bash
cd src/frontend

# Run tests
pnpm test

# Type check
pnpm typecheck

# Lint
pnpm lint

# Build for production
pnpm build

# Preview production build
pnpm preview
```

---

## Custom Component Development

Langflow components are Python classes that inherit from `Component` (or a specialized subclass). Each component defines typed inputs and outputs that appear in the visual editor.

### Component Structure
```python
from langflow.custom import Component
from langflow.inputs import StrInput, IntInput, HandleInput
from langflow.outputs import MessageOutput
from langflow.schema import Message


class MyCustomComponent(Component):
    display_name = "My Custom Component"
    description = "A short description shown in the UI."
    icon = "custom-icon"  # maps to a Lucide icon name
    name = "MyCustomComponent"

    inputs = [
        StrInput(
            name="system_prompt",
            display_name="System Prompt",
            info="The system prompt for the LLM.",
        ),
        HandleInput(
            name="llm",
            display_name="Language Model",
            input_types=["LanguageModel"],
        ),
    ]

    outputs = [
        MessageOutput(name="response", display_name="Response"),
    ]

    def build_response(self) -> Message:
        # Access inputs via self.<input_name>
        prompt = self.system_prompt
        llm = self.llm
        # ... build and return output
        return Message(text="response text")
```

### Component Conventions
- Each component lives in its own file under `src/backend/base/langflow/components/<category>/`
- `display_name` must be human-readable (shown in UI)
- `name` must be a valid Python identifier, unique across components
- Input/output names must be valid Python identifiers (snake_case)
- Build methods are named `build_<output_name>` matching the output's `name` field
- Use `self.log()` for debug output visible in the UI's log panel
- Raise `ValueError` or `ComponentBuildError` for user-facing errors
- Use `self.update_build_config()` for dynamic input configuration

---

## API Conventions

### REST Endpoints
- All API routes are prefixed with `/api/v1/`
- Route files live in `src/backend/base/langflow/api/v1/`
- Use FastAPI dependency injection for auth, database sessions, and services
- Return Pydantic models, not raw dicts
- Use `HTTPException` for error responses with appropriate status codes

### Example Route Pattern
```python
from fastapi import APIRouter, Depends, HTTPException
from langflow.services.deps import get_session, get_current_active_user

router = APIRouter(prefix="/flows", tags=["Flows"])

@router.get("/{flow_id}", response_model=FlowRead)
async def get_flow(
    flow_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_active_user),
):
    flow = await session.get(Flow, flow_id)
    if not flow:
        raise HTTPException(status_code=404, detail="Flow not found")
    return flow
```

---

## Testing Conventions

### Backend Tests
- Test files are in `src/backend/tests/`
- Unit tests: `tests/unit/` — test individual functions/classes in isolation
- Integration tests: `tests/integration/` — test API endpoints with a real DB
- Use `pytest` fixtures for shared setup (database, client, mock services)
- Use `pytest-asyncio` for async test functions
- Mock external LLM calls in unit tests (never make real API calls in tests)
- Test file naming: `test_<module_name>.py`
- Test function naming: `test_<behaviour_description>`

```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_create_flow_returns_201(client: AsyncClient, logged_in_headers):
    payload = {"name": "Test Flow", "data": {}}
    response = await client.post("/api/v1/flows/", json=payload, headers=logged_in_headers)
    assert response.status_code == 201
    assert response.json()["name"] == "Test Flow"
```

### Frontend Tests
- Use Vitest for unit and component tests
- Use React Testing Library for component tests
- Test files colocated with source: `ComponentName.test.tsx`
- Avoid testing implementation details; test user-visible behaviour

---

## Code Style and Formatting

### Python
- Follow PEP 8; enforced by `ruff`
- Line length: 88 characters (Black-compatible)
- Use type annotations on all function signatures
- Prefer `async`/`await` throughout the backend (FastAPI is async)
- Use f-strings for string formatting
- Imports: stdlib → third-party → local (ruff organizes automatically)

Run before every commit:
```bash
uv run ruff check --fix .
uv run ruff format .
```

### TypeScript / React
- Use functional components with hooks; no class components
- Use TypeScript strict mode (`"strict": true` in tsconfig)
- Props interfaces should be named `<ComponentName>Props`
- Use named exports; avoid default exports except for page components
- Keep components small and focused; extract logic into hooks
- Use `const` for all variable declarations unless reassignment is required

Run before every commit:
```bash
pnpm lint
pnpm typecheck
```

---

## Git Workflow

### Branch Naming
- Feature branches: `feature/<short-description>`
- Bug fixes: `fix/<short-description>`
- Claude Code branches: `claude/<session-id>` (auto-created by Claude)
- Hotfixes: `hotfix/<short-description>`

### Commit Messages
Follow the Conventional Commits specification:
```
<type>(<scope>): <short summary>

[optional body]

[optional footer]
```

Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `ci`

Examples:
```
feat(components): add OpenAI embedding component
fix(api): return 404 when flow not found instead of 500
test(graph): add unit tests for cycle detection
docs(claude): update CLAUDE.md with testing conventions
```

### Pull Request Process
1. Create a branch from `main` (or `dev` if it exists)
2. Make changes with clear, atomic commits
3. Ensure all tests pass locally
4. Open a PR with a descriptive title and body explaining the change
5. Address review comments before merging

---

## Environment Variables

Key environment variables for configuration:

| Variable | Default | Description |
|----------|---------|-------------|
| `LANGFLOW_DATABASE_URL` | `sqlite:///./langflow.db` | Database connection string |
| `LANGFLOW_SECRET_KEY` | (required in prod) | Secret key for JWT signing |
| `LANGFLOW_SUPERUSER` | `langflow` | Default admin username |
| `LANGFLOW_SUPERUSER_PASSWORD` | (required) | Default admin password |
| `LANGFLOW_HOST` | `0.0.0.0` | Host to bind the server |
| `LANGFLOW_PORT` | `7860` | Port to bind the server |
| `LANGFLOW_WORKERS` | `1` | Number of Uvicorn workers |
| `LANGFLOW_LOG_LEVEL` | `info` | Logging level |
| `LANGFLOW_CACHE_TYPE` | `InMemoryCache` | Cache backend |
| `OPENAI_API_KEY` | — | OpenAI API key (for built-in components) |

Store secrets in a `.env` file (never commit this file):
```bash
cp .env.example .env
# Edit .env with your values
```

---

## AI Assistant Guidelines

### When reading this codebase
- Start with `src/backend/base/langflow/` for backend logic
- Start with `src/frontend/src/` for frontend logic
- Flow execution logic lives in `langflow/graph/`
- Component definitions live in `langflow/components/`
- API route definitions live in `langflow/api/v1/`

### When adding a new component
1. Create file in the appropriate category subfolder under `langflow/components/`
2. Inherit from the correct base class (`Component`, `LLMComponent`, etc.)
3. Define all inputs and outputs with correct types
4. Implement `build_<output_name>()` method(s)
5. Add the component to the category's `__init__.py`
6. Write unit tests in `tests/unit/components/`
7. Test in the UI by running the dev stack

### When modifying the database schema
1. Change the SQLModel model in `langflow/schema/` or `langflow/services/database/models/`
2. Generate a migration: `uv run alembic revision --autogenerate -m "description"`
3. Review the generated migration file before applying
4. Apply: `uv run alembic upgrade head`
5. Never modify existing migration files that have been committed

### When adding API endpoints
1. Add route to the appropriate router in `langflow/api/v1/`
2. Define request/response Pydantic models
3. Add proper auth dependency (`get_current_active_user`)
4. Write integration tests
5. Update OpenAPI docs if needed

### Common Pitfalls
- Do not import heavy ML libraries at module level inside components — import inside the build method to keep startup fast
- Always handle missing optional API keys gracefully with a clear error message
- The frontend proxies API requests to the backend — do not hardcode ports in frontend code
- Flow data is stored as JSON in the database; schema changes require careful migration
- Async database sessions must be properly closed; always use dependency injection

---

## Useful Resources

- Langflow documentation: https://docs.langflow.org
- Langflow GitHub: https://github.com/langflow-ai/langflow
- FastAPI docs: https://fastapi.tiangolo.com
- SQLModel docs: https://sqlmodel.tiangolo.com
- Pydantic docs: https://docs.pydantic.dev
- Ruff docs: https://docs.astral.sh/ruff
- uv docs: https://docs.astral.sh/uv

---

*Last updated: 2026-02-21. Update this file whenever significant architectural changes are made.*
