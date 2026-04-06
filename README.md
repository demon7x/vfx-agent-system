# VFX Agent System

LLM 기반 AI 에이전트 시스템으로, VFX 스튜디오의 파이프라인 유지보수와 인하우스 툴 개발을 자동화합니다.

자연어로 명령을 내리면 에이전트가 Rez 패키지 관리, Gitea CI/CD, 코드 생성, 테스트 실행 등을 자동으로 수행합니다.

## Features

- **Rez Package Management** - 패키지 생성, 빌드, 릴리즈, 의존성 분석 자동화
- **Gitea Integration** - 저장소 CRUD, PR 관리, 브랜치 생성, 파일 커밋
- **Code Generation** - 요구사항 분석 후 코드 생성/수정/스캐폴딩
- **Test Runner** - pytest 실행 및 결과 파싱/분석
- **Safety Guard** - 위험 명령어 자동 차단, 확인 요청, JSONL 감사 로그
- **Dual LLM Router** - 단순 작업은 Self-hosted LLM, 복잡한 코드 생성은 Claude Code로 자동 라우팅

## Architecture

```
┌─────────────────────────────────────────────────┐
│                   CLI (Typer + Rich)             │
│              chat  |  ask  |  config             │
├─────────────────────────────────────────────────┤
│                   Agent Loop                     │
│           observe → plan → act → verify          │
├──────────────┬──────────────────────────────────┤
│  Model Router │     Tool Registry               │
│  ┌──────────┐ │  ┌─────┐ ┌─────┐ ┌───────┐    │
│  │Self-hosted│ │  │ Rez │ │Gitea│ │CodeGen│    │
│  │   LLM    │ │  └─────┘ └─────┘ └───────┘    │
│  ├──────────┤ │  ┌─────┐ ┌─────┐              │
│  │  Claude  │ │  │Test │ │Shell│              │
│  │   Code   │ │  └─────┘ └──┬──┘              │
│  └──────────┘ │             │                   │
├───────────────┴─────────────┼───────────────────┤
│              Safety Guard   │                    │
│         deny → allow → confirm → default         │
│              Audit Logger (JSONL)                │
└─────────────────────────────────────────────────┘
```

## Requirements

- Python 3.9+
- Rocky Linux 9 (production)
- Self-hosted LLM (vLLM / Ollama) - OpenAI-compatible API
- Claude Code CLI (optional, for complex code generation)

## Installation

```bash
# Clone
git clone https://github.com/demon7x/vfx-agent-system.git
cd vfx-agent-system

# Install
pip install -e ".[dev]"
```

## Quick Start

```bash
# 설정 확인
vfx-agent config

# 대화형 모드
vfx-agent chat

# 단일 명령
vfx-agent ask "openexr 3.2 rez 패키지를 생성해줘"
```

### Chat Mode Examples

```
you> rez에서 현재 설치된 패키지 목록을 보여줘
you> gitea에 새 저장소를 만들어줘: studio/openexr-tools
you> render_utils.py에 EXR 메타데이터 읽는 함수를 추가해줘
you> pytest로 테스트 실행하고 결과를 분석해줘
```

## Configuration

`config/default.yaml`에서 설정을 관리합니다.

```yaml
llm:
  self_hosted:
    base_url: "http://localhost:8000/v1"   # vLLM/Ollama endpoint
    model: "codellama-70b"
  claude_code:
    binary_path: "claude"

routing:
  claude_code_tasks:
    - "complex_code_generation"
    - "code_refactoring"
    - "test_generation"
    - "code_review"
  default_provider: "self_hosted"

rez:
  packages_path: "~/packages"
  release_path: "/studio/rez/packages"

gitea:
  base_url: "https://gitea.studio.local"
  api_token_env: "GITEA_API_TOKEN"       # env var name

safety:
  rules_file: "safety_rules.yaml"
  default_policy: "confirm"
  audit_log_path: "/var/log/vfx_agent/audit.jsonl"
```

환경변수 오버라이드 (`VFX_AGENT_` 접두사, `__`로 중첩 구분):

```bash
export VFX_AGENT_LLM__SELF_HOSTED__BASE_URL="http://gpu-server:8000/v1"
export GITEA_API_TOKEN="your-token-here"
```

## Safety System

모든 셸 명령은 `CommandGuard`를 통과해야 실행됩니다.

`config/safety_rules.yaml`에서 규칙을 관리하며, 평가 순서는 **DENY > ALLOW > CONFIRM > default_policy** 입니다.

| Category | Examples | Action |
|----------|----------|--------|
| **Deny** | `rm -rf /`, `dd if=`, `mkfs`, fork bomb | 무조건 차단 |
| **Allow** | `ls`, `git status`, `rez build`, `mkdir` | 즉시 실행 |
| **Confirm** | `rm`, `pip install`, `rez release`, `git push --force` | 사용자 확인 후 실행 |

모든 명령 실행 기록은 JSONL 형식의 감사 로그에 기록됩니다.

## Scheduler (Cron Jobs)

YAML 설정으로 주기적 작업을 자동화합니다.

```yaml
scheduler:
  jobs:
    - name: "rez-nightly-build"
      cron: "0 2 * * *"
      task: "Check for new rez package versions and build them"
      notifications: ["slack", "log"]

    - name: "disk-space-check"
      cron: "*/30 * * * *"
      task: "Check disk usage on /studio and /render"
      notifications: ["log"]

    - name: "license-server-health"
      cron: "*/15 * * * *"
      task: "Check license server status for Nuke, Houdini, Maya"
      enabled: false
```

```bash
# 데몬 시작 (scheduler + webhook server + watchers)
vfx-agent daemon start

# 상태 확인
vfx-agent daemon status

# 데몬 중지
vfx-agent daemon stop

# 작업 목록 및 히스토리
vfx-agent jobs list
vfx-agent jobs history --last 20
```

## Event Hooks

이벤트 기반으로 에이전트 작업을 트리거합니다.

### Gitea Webhooks

```yaml
hooks:
  webhook_server:
    host: "0.0.0.0"
    port: 9800

  webhooks:
    - name: "auto-build-on-push"
      repo: "studio/*"
      events: ["push"]
      task: "Build rez package for {repo} branch {branch}"
      notifications: ["slack", "log"]

    - name: "auto-review-pr"
      repo: "studio/*"
      events: ["pull_request"]
      task: "Review PR '{title}' on {repo}"
      notifications: ["slack"]
```

### Filesystem Watcher

```yaml
  fs_watches:
    - name: "asset-publish-watcher"
      path: "/studio/published/assets"
      patterns: ["*.usd", "*.abc"]
      events: ["created"]
      debounce_seconds: 10
      task: "Validate new asset: {file_path}"
```

### ShotGrid Events

```yaml
  shotgrid_hooks:
    - name: "shot-final-trigger"
      entity_type: "Shot"
      field: "sg_status_list"
      values: ["fin"]
      poll_interval_seconds: 120
      task: "Shot {entity_name} marked final. Archive and generate delivery."
```

## Notifications

```yaml
notifications:
  enabled_backends: ["slack", "log"]
  slack:
    webhook_url: "${SLACK_WEBHOOK_URL}"
    default_channel: "#vfx-pipeline"
    username: "VFX Agent"
  log_path: "/var/log/vfx_agent/notifications.jsonl"
```

## Project Structure

```
src/vfx_agent/
├── cli/              # Typer CLI (chat, ask, daemon, jobs, hooks)
├── core/             # Agent loop, context, planner, tool registry, factory
├── llm/              # LLM providers (OpenAI-compat, Claude Code), router
├── tools/            # Plugin tools (rez, gitea, codegen, test, shell)
├── safety/           # Command guard, rule engine, audit logger
├── config/           # Pydantic config models, YAML loader
├── scheduler/        # APScheduler cron engine, job executor, history
├── hooks/            # Gitea webhook server, filesystem watcher, ShotGrid poller
├── notifications/    # Slack + JSONL log notification backends
└── daemon/           # Daemon lifecycle manager, PID file
```

## Testing

```bash
# 전체 테스트
python -m pytest tests/ -v

# 단위 테스트만
python -m pytest tests/unit/ -v

# 통합 테스트만
python -m pytest tests/integration/ -v
```

## LLM Routing

| Task Type | Provider | Examples |
|-----------|----------|----------|
| Rez management | Self-hosted | 패키지 빌드, 검색, 환경 설정 |
| Gitea operations | Self-hosted | 저장소 관리, PR, 브랜치 |
| Simple queries | Self-hosted | 정보 조회, 설명 요청 |
| Complex code gen | Claude Code | 모듈 생성, 스캐폴딩 |
| Code refactoring | Claude Code | 리팩토링, 코드 개선 |
| Test generation | Claude Code | 테스트 코드 작성 |
| Code review | Claude Code | 코드 분석, 리뷰 |

라우팅은 키워드 휴리스틱 기반으로 동작하며 (추가 LLM 호출 없음), `config/default.yaml`의 `routing` 섹션에서 조정 가능합니다.

## License

MIT
