# Agent Usage for Rex

[English](README.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

Rex 터미널에서 Claude Code·Codex·Gemini CLI·opencode·Pi의 로컬 사용량과 한도를 보여줍니다. 명령 팔레트(`rex.ui.pick`)와 터미널 live 모니터를 지원합니다. 수집기는 로컬 로그를 읽기 전용으로 열며 외부 네트워크 요청을 보내지 않습니다.

## 요구사항

- macOS
- Rex 1.0.1 이상: Custom UI `rex.ui.pick` 지원
- `python3`: 표준 라이브러리만 사용, 패키지 설치 불필요

## 빠른 시작 (Install)

1. `rexpkg install agent-usage`를 실행하거나, 저장소를 `~/.config/rex/plugins/agent-usage`에 clone합니다.
2. `~/.config/rex/init.lua`에 `require("plugins.agent-usage").setup{ key = "shift+cmd+u" }`를 추가합니다(rexpkg는 자동으로 추가합니다. 단축키는 `key`로 지정).
3. `rex config reload` 후 `Shift+Cmd+U`를 누르거나 명령 팔레트에서 **Agent Usage Monitor**를 실행합니다.

Install guide: [INSTALL.md](INSTALL.ko.md)

## 화면 예시

아래 수치·시각·모델명은 모두 예시이며 실제 계정 값이 아닙니다.

1단계 명령 팔레트:

```text
Claude  5h 34% · 7d 8%
  today 33.8K · resets 16:12
Codex  5h 17% · 7d 5%
  today 4.6M · resets 16:12
Refresh
Open live monitor (floating)
Open live monitor (split)
```

2단계 Claude 상세 목록:

```text
← Back
- 5h limit  ██░░░ 34% used
  resets 16:12 (in 4h12m) · 66% left · snapshot 0m old
- 7d limit  █░░░░ 8% used
- 5h  ██░░░ out 33.8K
  in 120 · out 33.8K · cache write 150.0K · cache read 5.0M
- today  ██░░░ out 33.8K
- 7d  █████ out 75.9K
- model example-model  █████ 75.9K
Open live monitor (floating)
Open live monitor (split)
```

좁은 터미널의 compact 출력:

```text
Usage 12:00
Claude
  snapshot 12:00 (0m old)
  - 5h lim ██░░░ 34% used/66% left
  - 7d lim █░░░░ 8% used/92% left
  - 5h     ████░░░░░░ out 33.8K
  - today  ████░░░░░░ out 33.8K
  - 7d     ██████████ out 75.9K

q close · r refresh · auto 30s
```

## 기능과 사용법

- Claude Code·Codex·Gemini CLI·opencode·Pi의 토큰 사용량을 지원합니다.
- Claude는 statusline tap 또는 기존 OMC HUD 캐시, Codex는 로컬 로그로 한도 %를 표시합니다. OMC는 필수가 아닙니다.
- 에이전트당 한 줄 요약에서 2단계 상세·모델별 7일 상위 5개로 이동합니다.
- 데이터가 없는 에이전트와 알 수 없는 한도 항목은 숨깁니다.
- CLI는 `--json`, `--watch N`, `--rex-items`, `--rex-items --agent ID`를 지원합니다.

팔레트는 1단계 요약 목록과 2단계 에이전트 상세 목록으로 구성됩니다. 요약에는 데이터가 있는 에이전트마다 한 줄을 표시합니다.

- 한도가 있으면 5시간·주간 **사용률**을 숫자로 표시합니다. 예: `Codex  5h 34% · 7d 8%`.
- 한도가 없으면 최근 5시간(`5h`)·7일(`7d`) 사용량을 표시합니다. 예: `Claude  5h 33.8K · 7d 75.9K`. 기준은 Claude의 output, 나머지는 total이며 total이 없으면 output입니다.
- 보조 줄은 `today` 사용량을 표시합니다. 한도가 있으면 초기화 시각과 30분 넘게 오래된 스냅샷의 경과 시간, opencode·Pi는 오늘 비용도 덧붙입니다.
- 에이전트를 선택하면 상세 목록으로 들어갑니다. 한도·창별 전체 필드·최근 7일 모델별 상위 5개와 막대를 표시하며, 모델 정보가 없는 로그는 모델 목록에서 제외합니다. 한도 막대의 `█`는 사용, `░`는 잔여입니다. 상세 행을 선택하면 같은 목록을 다시 표시합니다.
- **← Back**은 다시 수집해 1단계로 돌아갑니다. 1단계의 **Refresh**도 다시 수집하며, 어느 단계에서든 취소하면 종료합니다.
- 두 단계에 **Open live monitor (floating)**과 **Open live monitor (split)**이 있습니다. 각각 floating 창과 현재 pane 아래 분할로 열립니다. 스타일별로 하나씩 유지하며 다시 선택하면 기존 모니터로 포커스합니다. 30초마다 자동 갱신하고 `q`로 종료, `r`로 즉시 갱신하며 `Ctrl+C`로도 종료합니다. pane label에는 각 에이전트의 5시간 요약(한도가 있으면 %, 없으면 토큰)을 표시합니다.

프로젝트 루트에서 CLI로도 사용할 수 있습니다.

```sh
python3 agent_usage.py
python3 agent_usage.py --json
python3 agent_usage.py --watch 30
python3 agent_usage.py --rex-items
python3 agent_usage.py --rex-items --agent codex
```

터미널 폭에 따라 넓은 표와 좁은 compact 출력을 자동으로 전환합니다. CLI의 토큰 막대는 각 창의 사용량을 같은 에이전트의 `7d`와 비교합니다. compact의 `5h lim`·`7d lim`은 한도 행이며, `used`와 `left`는 사용률과 잔여율입니다.

## 데이터 소스

| 에이전트 | 기본 경로 | 집계 항목 | 한도 | 환경변수 |
| --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/projects/**/*.jsonl` | input, output, cache 생성·읽기 | statusline tap / OMC HUD 캐시 중 최신 유효 스냅샷 | `CLAUDE_DIR`, `CLAUDE_USAGE_CACHE`, `CLAUDE_RATE_CACHE` |
| Codex | `~/.codex/sessions/**/*.jsonl` | input, output, cached input, reasoning, total | 로컬 `rate_limits` 스냅샷 | `CODEX_DIR` |
| Gemini CLI | `~/.gemini/tmp/**/session-*.json` | input, output, cached, thoughts, total | 없음 | `GEMINI_DIR` |
| opencode | `~/.local/share/opencode/opencode.db` | input, output, reasoning, cache 읽기·쓰기, 비용 | 없음 | `OPENCODE_DIR` |
| Pi | `~/.pi/agent/sessions/**/*.jsonl` | input, output, cache 읽기·쓰기, total, 비용 | 없음 | `PI_DIR` |

환경변수는 각 로그의 루트 디렉터리를 지정합니다. `OPENCODE_DIR`은 `opencode.db`가 있는 디렉터리입니다. opencode의 레거시 JSON 로그는 읽지 않으며 SQLite DB를 `mode=ro`로 엽니다.

`CLAUDE_USAGE_CACHE`는 OMC 캐시 파일 경로이며 기본값은 `~/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json`입니다. tap 캐시는 `CLAUDE_RATE_CACHE`로 지정하며 기본값은 `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json`입니다. 네트워크·키체인 접근 없이 두 캐시 중 가장 최근 유효 스냅샷을 읽습니다. OMC 없이 설정하는 방법은 [Claude 한도 설치 안내](INSTALL.ko.md#claude-한도--선택)를 참고하세요.

## 집계와 한계

- `5h`: 최근 5시간, `today`: 로컬 자정 이후, `7d`: 최근 7일입니다.
- 데이터가 없거나 최근 7일 사용 기록이 없는 에이전트는 화면에서 숨깁니다. JSON의 `status`에는 `no local data`와 `no usage in last 7d`를 구분해 남깁니다.
- JSON/JSONL은 수정 시각이 최근 8일인 파일만 읽습니다. 깨진 줄이나 읽을 수 없는 DB는 건너뜁니다.
- Codex 한도는 마지막 `rate_limits` 이벤트의 스냅샷이며 실시간 서버 조회가 아닙니다.
- Claude 한도는 tap 또는 OMC 캐시의 갱신 주기에 의존합니다. tap은 Claude Code 실행 중 statusline에 한도 데이터가 전달될 때만 갱신됩니다. 오류가 있는 캐시나 초기화 시각이 지난 창은 생략합니다. Gemini 세션 파일 리더는 best-effort이며 이 머신의 실제 로그로는 검증하지 못했습니다.
- opencode 비용은 로그 값을 그대로 합산합니다. 가격표로 다시 계산하지 않습니다.
- 팔레트에는 자동 갱신이 없습니다. **Refresh**를 선택해야 합니다. 팔레트는 비고정폭 폰트여서 막대가 표처럼 정렬되지는 않습니다.

## 제거 (Uninstall)

`init.lua`에서 `require("plugins.agent-usage")` 줄을 지우고 `~/.config/rex/plugins/agent-usage`를 삭제한 뒤 reload합니다.
기존 설정을 보존하는 명령은 [INSTALL.md의 제거 절차](INSTALL.ko.md#제거)를 참고하세요.

## 테스트

```sh
python3 test_agent_usage.py
```

## 파일 구조

```text
init.lua                 # Rex plugin: action, palette, live monitor (setup{ key, interval })
agent_usage.py           # collector, CLI, palette items
claude_statusline_tap.py # Claude statusline passthrough, captures limit fields only
test_agent_usage.py      # tests with temporary logs and read-only SQLite fixtures
README*.md               # overview and usage (en, ja, ko)
INSTALL*.md              # install, configure, update, uninstall, troubleshooting
LICENSE
```

라이선스: MIT
