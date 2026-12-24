# 설치 가이드

[English](INSTALL.md) | [日本語](INSTALL.ja.md) | [한국어](INSTALL.ko.md)

macOS용 설치·설정·제거 절차입니다. 기능과 화면 예시는 [README.ko.md](README.ko.md)를 참고하세요. [Rex plugin registry](https://rexpluginmarketplace.com/) 구조를 따르므로 [rexpkg](https://github.com/bedirhangull/rexpkg)로도 설치할 수 있습니다.

## 사전 요구사항

- macOS, Rex 1.0.1 이상(`rex.ui.pick` 지원), `python3`가 필요합니다. Python 패키지는 설치하지 않습니다.
- Claude 한도 %는 아래의 **statusline tap** 또는 기존 **oh-my-claudecode HUD** 캐시로 표시합니다. OMC는 필수가 아니며, 둘 다 없어도 Claude 토큰 사용량은 표시됩니다.

```sh
uname -s
rex --version 2>/dev/null || rex version
python3 --version
```

`uname -s`는 `Darwin`이어야 합니다. Rex 1.0.1은 `--version` 대신 `rex version`을 사용하므로 위 명령은 둘 다 처리합니다.

## 설치

[rexpkg](https://github.com/bedirhangull/rexpkg)가 있으면 명령 하나로 끝납니다.

```sh
rexpkg install agent-usage
```

직접 설치하려면 저장소를 `~/.config/rex/plugins/agent-usage`에 clone하고, `~/.config/rex/init.lua`에 한 줄을 추가한 뒤 reload합니다. `key`를 빼면 단축키는 지정되지 않으며, 액션은 항상 명령 팔레트에서 쓸 수 있습니다.

```sh
git clone https://github.com/BertiKarsunke/rex-cc-codex-monitor "$HOME/.config/rex/plugins/agent-usage"
```

```lua
-- ~/.config/rex/init.lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u" }
```

```sh
rex config check
rex config reload
```

## 설치 확인

```sh
rex actions | grep agent_usage
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py"
```

다른 경로에 설치했다면 Python 명령의 경로도 맞춥니다. `Shift+Cmd+U` 또는 Rex 명령 팔레트의 **Agent Usage Monitor**로 요약 목록을 엽니다. 에이전트를 선택하면 상세 목록, **← Back**은 요약으로 돌아갑니다. **Open live monitor (floating)**은 floating 창, **Open live monitor (split)**은 현재 pane 아래로 열립니다. 둘 다 30초마다 갱신하며 `q`로 종료, `r`로 즉시 갱신합니다.

## Claude 한도 % (선택)

OMC HUD를 사용 중이면 기존 로컬 캐시를 자동으로 읽으므로 설정을 바꿀 필요가 없습니다. OMC가 없다면 Claude Code의 [공식 statusline 입력](https://code.claude.com/docs/en/statusline)을 tap으로 받아 사용할 수 있습니다. `rate_limits`가 제공되는 구독 등에서 첫 API 응답 후 동작하며 5시간·주간 창은 각각 없을 수 있습니다.

아래 예시는 `~/.claude/settings.json`에서 **statusLine 키만** 직접 추가·수정하는 방법입니다. 다른 설정은 유지하고, 기존 `statusLine`이 있다면 되돌릴 수 있도록 원래 값을 따로 보관하세요. 설치 명령은 이 파일을 수정하지 않습니다.

기존 `statusLine`이 없을 때:

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/.config/rex/plugins/agent-usage/claude_statusline_tap.py\""
  }
}
```

기존 command가 있을 때는 `python3 <repo>/claude_statusline_tap.py -- <original command>`로 감쌉니다. 다음 예시의 `node ...` 부분을 자신의 원래 command로 바꾸고 JSON·셸 따옴표를 유지합니다.

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/.config/rex/plugins/agent-usage/claude_statusline_tap.py\" -- 'node \"${HOME}/path/to/existing-hud.mjs\"'"
  }
}
```

`--` 뒤 전체가 한 인수이면 `sh -c`로 실행해 `${...}` 같은 셸 확장을 보존합니다. 여러 인수이면 argv 그대로 실행합니다. 원래 stdin·stdout·종료코드를 전달하며, 캐시 쓰기나 JSON 해석이 실패해도 기존 command는 실행합니다. 원래 command가 없으면 간단한 Claude 한도 한 줄을 표시합니다.

캐시 기본 위치는 `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json`이고 `CLAUDE_RATE_CACHE`로 파일 경로를 바꿀 수 있습니다. 캡처 시각과 각 창의 `used_percentage`·`resets_at`만 저장하며 계정·세션·원문 JSON은 저장하지 않습니다. 새 폴더는 0700, 파일은 0600으로 만들고 원자적으로 교체합니다. 기존 부모 폴더가 0700이 아니면 권한을 바꾸지 않고 저장을 건너뛰므로 전용 개인 캐시 폴더를 사용하세요.

OMC와 tap 캐시가 모두 있으면 유효한 것 중 가장 최근 스냅샷을 사용합니다. tap은 Claude Code가 실행 중이며 statusline 명령을 호출할 때만 갱신됩니다. 한도 입력이 없는 동안에는 새 캐시를 쓰지 않습니다.

되돌리려면 기존 `statusLine` 값을 복원합니다. 원래 없었다면 추가한 `statusLine` 키만 삭제합니다. tap 캐시까지 지우려면 선택적으로 다음을 실행합니다. OMC 캐시는 삭제하지 않습니다.

```sh
rm -f "${CLAUDE_RATE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json}"
```

## 설정

### 단축키

`setup`에 `key`를 넘기고 `rex config reload`를 실행합니다. `key`가 없으면 단축키를 지정하지 않습니다.

```lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u" }
```

### 데이터 경로

아래는 기본값입니다. 필요한 항목만 원하는 경로로 바꿔 설정합니다.

```sh
export CLAUDE_DIR="$HOME/.claude/projects"
export CODEX_DIR="$HOME/.codex/sessions"
export GEMINI_DIR="$HOME/.gemini/tmp"
export OPENCODE_DIR="$HOME/.local/share/opencode"
export PI_DIR="$HOME/.pi/agent/sessions"
export CLAUDE_USAGE_CACHE="$HOME/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json"
export CLAUDE_RATE_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json"
```

`CLAUDE_USAGE_CACHE`·`CLAUDE_RATE_CACHE`는 파일 경로이며 나머지는 루트 디렉터리입니다. `OPENCODE_DIR`은 `opencode.db`가 있는 폴더를 지정합니다. 위 `export`는 현재 셸의 CLI에 적용됩니다. 팔레트와 live 모니터는 Rex 서버 프로세스의 환경을 사용하므로 그쪽에도 같은 환경변수가 전달되어야 합니다. `rex config reload`만으로 서버의 환경변수가 바뀌지는 않습니다.

### 모니터 위치

팔레트 어느 단계에서든 **Open live monitor (floating)** 또는 **Open live monitor (split)**을 선택합니다. 파일 설정은 필요 없습니다. 스타일별로 하나씩 열 수 있으며 같은 스타일을 다시 선택하면 label 변경과 관계없이 기존 블록에 포커스합니다. `rex config reload`는 기억한 block ID를 초기화하므로 먼저 `q`로 모니터를 닫으세요.

### live 갱신 주기

`setup`에 `interval`(초)을 넘기고 `rex config reload`를 실행합니다. CLI에서는 파일을 수정하지 않고 주기를 지정할 수 있습니다.

```lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u", interval = 10 }
```


```sh
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py" --watch 10
```

## 업데이트

Git으로 받은 경우 저장소 안에서 업데이트한 뒤 설정을 반영합니다. 복사 설치라면 같은 위치의 프로젝트 파일을 새 버전으로 교체한 뒤 reload합니다.

```sh
(
  set -e
  cd "$HOME/.config/rex/plugins/agent-usage"
  git pull
  rex config reload
)
```

## 제거

`~/.config/rex/init.lua`에서 `require("plugins.agent-usage")` 줄을 지우고, 폴더를 삭제한 뒤 reload합니다.

```sh
rm -rf "$HOME/.config/rex/plugins/agent-usage"
rex config reload
```

tap을 설정했다면 위의 Claude 한도 설정에서 안내한 대로 기존 `statusLine`도 직접 복원하세요. 로그·HUD 캐시·저장소 폴더는 삭제하지 않습니다.

## 문제 해결 (FAQ)

### `Usage unavailable`이 표시됨

팔레트 오류 항목의 보조 설명을 확인하고 CLI로 Python 경로·파일 권한을 확인합니다.

```sh
command -v python3
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py" --help
ls -l "$HOME/.config/rex/plugins/agent-usage/init.lua" "$HOME/.config/rex/plugins/agent-usage/agent_usage.py"
rex config check
rex server logs -n 100
```

`rex server logs`는 `rex server start`로 실행한 로컬 detached 서버의 로그용입니다. 앱 내장 서버나 launchd로 실행했다면 해당 실행 주체의 로그를 확인하세요. macOS Console 앱에서는 `Rex`/`rex` 프로세스를 검색할 수 있습니다. CLI는 되는데 팔레트만 실패하면 Rex 서버에서도 `python3`를 찾을 수 있는지, 플러그인 폴더가 `~/.config/rex/plugins/agent-usage`에 있는지 확인하세요.

### 단축키가 반응하지 않거나 충돌함

```sh
rex actions | grep agent_usage
rex config check
rex keymap | grep -E 'agent_usage|shift\+cmd\+u'
```

명령 팔레트에서 **Agent Usage Monitor**가 열리면 키 바인딩을 확인합니다. `setup`의 `key`를 바꾸고 reload하세요. Rex 앱 자체 단축키 설정도 확인합니다.

### 에이전트가 목록에 없음

최근 7일 사용 기록이나 유효한 한도가 없는 에이전트는 숨깁니다. 데이터 루트와 해당 프로세스의 환경변수를 확인하세요. JSON의 `status`는 파일이 없는 `no local data`와 최근 기록이 없는 `no usage in last 7d`를 구분합니다. JSON/JSONL은 최근 8일에 수정된 파일만 스캔합니다.

### Claude 한도 %가 없음

OMC 사용 중이면 `CLAUDE_USAGE_CACHE`와 HUD 갱신 상태를, tap 사용 중이면 `statusLine` 설정·첫 API 응답·`CLAUDE_RATE_CACHE`와 부모 폴더 권한을 확인하세요. 캐시 오류나 초기화 시각이 지난 창은 생략하고, 30분 넘게 오래되었지만 유효한 창은 `snapshot Nm old`를 표시합니다. tap은 Claude Code 실행 중에만 갱신됩니다. 두 방식 모두 네트워크·키체인에 직접 접근하지 않습니다.

### 팔레트 글자가 잘림

1단계는 숫자 요약만 표시하고 막대는 상세 목록과 터미널에 표시합니다. 팔레트는 비고정폭 폰트여서 열 정렬을 보장하지 않습니다. 더 많은 정보가 필요하면 에이전트 상세나 **Open live monitor (floating)**·**Open live monitor (split)**을 사용하거나 Rex 창을 넓히세요.

라이선스: MIT
