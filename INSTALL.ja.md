# インストールガイド

[English](INSTALL.md) | [日本語](INSTALL.ja.md) | [한국어](INSTALL.ko.md)

macOS でのインストール・設定・削除手順です。機能と画面例は [README.ja.md](README.ja.md) を参照してください。保存場所は自由で、Lua が symlink をたどって Python スクリプトのパスを自動で解決します。

## 前提条件

- macOS、`rex.ui.pick` に対応した Rex 1.0.1 以降、`python3` が必要です。Python パッケージのインストールは不要です。
- Claude の上限使用率は、以下の **statusline tap** または既存の **oh-my-claudecode HUD** キャッシュから取得します。OMC は必須ではなく、どちらもなくても Claude のトークン使用量は表示されます。

```sh
uname -s
rex --version 2>/dev/null || rex version
python3 --version
```

`uname -s` の結果が `Darwin` であることを確認します。Rex 1.0.1 は `--version` ではなく `rex version` を使うため、上のコマンドは両方に対応しています。

## ファイルの取得

次の URL プレースホルダーを実際のリポジトリ URL に置き換えます。すでにフォルダーを取得済みなら、任意の場所へコピーして次に進みます。

```sh
mkdir -p "$HOME/tools"
git clone '실제-저장소-URL' "$HOME/tools/rex-agent-usage"
```

以下では `~/tools/rex-agent-usage` を使います。別の場所に置く場合は、各ブロックの `rex_usage_repo` またはコマンド内のリポジトリパスだけを変更してください。Python パスの定数を編集する必要はありません。

## インストール

ブロック全体を実行します。既存の `init.lua` を保ち、必要な1行だけを追記します。同じモジュールの `pcall(require, ...)` 行があれば重複追加しません。同名のファイルや別の場所を指す symlink がある場合は、上書きせずに停止します。

```sh
(
  set -e
  rex_usage_repo="$HOME/tools/rex-agent-usage"
  rex_usage_link="$HOME/.config/rex/agent_usage.lua"
  rex_usage_init="$HOME/.config/rex/init.lua"
  test -f "$rex_usage_repo/agent_usage.py"
  test -f "$rex_usage_repo/claude_statusline_tap.py"
  test -f "$rex_usage_repo/rex/agent_usage.lua"
  mkdir -p "$HOME/.config/rex"
  if [ -e "$rex_usage_link" ] || [ -L "$rex_usage_link" ]; then
    if [ ! -L "$rex_usage_link" ] || [ "$(readlink "$rex_usage_link")" != "$rex_usage_repo/rex/agent_usage.lua" ]; then
      printf '%s\n' 'agent_usage.lua가 이미 있습니다. 기존 파일 또는 링크를 확인하세요.' >&2
      exit 1
    fi
  fi
  ln -sf "$rex_usage_repo/rex/agent_usage.lua" "$rex_usage_link"
  grep -Eq "^[[:space:]]*pcall[[:space:]]*[(][[:space:]]*require[[:space:]]*,[[:space:]]*['\"]agent_usage['\"][[:space:]]*[)]" "$rex_usage_init" 2>/dev/null ||
    printf '\npcall(require, "agent_usage")\n' >> "$rex_usage_init"
  rex config check
  rex config reload
)
```

## インストールの確認

```sh
rex actions | grep agent_usage
python3 "$HOME/tools/rex-agent-usage/agent_usage.py"
```

別の場所にインストールした場合は Python コマンドのパスも合わせてください。`Shift+Cmd+U` または Rex コマンドパレットの **Agent Usage Monitor** でサマリーを開きます。エージェントを選ぶと詳細を開き、**← Back** でサマリーに戻ります。**Open live monitor (floating)** はフローティングウィンドウ、**Open live monitor (split)** は現在の pane の下に開きます。どちらも30秒ごとに更新し、`q` で終了、`r` で即時更新します。

## Claude の使用上限 (任意)

OMC HUD を使用中なら、既存のローカルキャッシュを自動で読み込むため設定変更は不要です。OMC がなければ、Claude Code の[公式 statusline 入力](https://code.claude.com/docs/en/statusline)を tap で取得できます。`rate_limits` が提供されるサブスクリプションなどの環境で、最初の API 応答後に動作します。5時間・週間の各期間は、それぞれ存在しない場合があります。

以下は `~/.claude/settings.json` の **statusLine キーだけ**を手動で追加・変更する例です。ほかの設定は維持してください。既存の `statusLine` がある場合は、元に戻せるよう元の値を控えてください。インストールコマンドはこのファイルを変更しません。

既存の `statusLine` がない場合：

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/tools/rex-agent-usage/claude_statusline_tap.py\""
  }
}
```

既存の command がある場合は、`python3 <repo>/claude_statusline_tap.py -- <기존 command>` で包みます。次の例の `node ...` 部分を元の command に置き換え、JSON とシェルの引用符を維持してください。

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/tools/rex-agent-usage/claude_statusline_tap.py\" -- 'node \"${HOME}/path/to/existing-hud.mjs\"'"
  }
}
```

`--` の後ろ全体が1つの引数なら、`sh -c` で実行して `${...}` などのシェル展開を維持します。複数の引数なら argv のまま実行します。元の stdin・stdout・終了コードを引き継ぎ、キャッシュの書き込みや JSON の解析が失敗しても既存の command を実行します。元の command がない場合は、Claude の上限を短い1行で表示します。

キャッシュの既定の場所は `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json` で、`CLAUDE_RATE_CACHE` でファイルパスを変更できます。保存するのは取得時刻と各期間の `used_percentage`・`resets_at` のみで、アカウント・セッション・元の JSON は保存しません。新規フォルダーは 0700、ファイルは 0600 とし、アトミックに置き換えます。既存の親フォルダーが 0700 でない場合は権限を変更せずに保存をスキップするため、専用のプライベートキャッシュフォルダーを使ってください。

OMC と tap の両方にキャッシュがある場合は、有効なもののうち最新のスナップショットを使います。tap は Claude Code の実行中に statusline コマンドが呼ばれたときだけ更新されます。上限入力がない間は新しいキャッシュを書き込みません。

元に戻すには、以前の `statusLine` の値を復元します。元々なかった場合は、追加した `statusLine` キーだけを削除します。tap キャッシュも削除する場合は、任意で次を実行します。OMC キャッシュは削除しません。

```sh
rm -f "${CLAUDE_RATE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json}"
```

## 設定

### ショートカット

`rex/agent_usage.lua` の最終行にある第1引数を変更し、`rex config reload` を実行します。

```lua
rex.bind("shift+cmd+u", "agent_usage")
```

### データパス

以下は既定値です。必要な項目だけ、使いたいパスに変更して設定してください。

```sh
export CLAUDE_DIR="$HOME/.claude/projects"
export CODEX_DIR="$HOME/.codex/sessions"
export GEMINI_DIR="$HOME/.gemini/tmp"
export OPENCODE_DIR="$HOME/.local/share/opencode"
export PI_DIR="$HOME/.pi/agent/sessions"
export CLAUDE_USAGE_CACHE="$HOME/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json"
export CLAUDE_RATE_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json"
```

`CLAUDE_USAGE_CACHE`・`CLAUDE_RATE_CACHE` はファイルパス、それ以外はルートディレクトリです。`OPENCODE_DIR` は `opencode.db` のあるフォルダーを指定します。上の `export` は現在のシェルで実行する CLI に適用されます。パレットと live モニターは Rex サーバープロセスの環境を使うため、そちらにも同じ環境変数が渡る必要があります。`rex config reload` だけではサーバーの環境変数は変わりません。

### モニターの配置

パレットのどちらの階層でも **Open live monitor (floating)** または **Open live monitor (split)** を選べます。ファイルでの設定は不要です。各形式につき1つまで開き、同じ形式を再度選ぶとラベルの変更に関係なく既存のブロックへフォーカスします。`rex config reload` で記憶したブロック ID がリセットされるため、先に `q` でモニターを閉じてください。

### live の更新間隔

`rex/agent_usage.lua` の `options.command` にある `"--watch", "30"` の `30` を任意の秒数に変更し、`rex config reload` を実行します。CLI ではファイルを編集せずに間隔を指定できます。

```sh
python3 "$HOME/tools/rex-agent-usage/agent_usage.py" --watch 10
```

## 更新

Git で取得した場合はリポジトリ内で更新し、設定を再読み込みします。コピーでインストールした場合は、同じ場所のプロジェクトファイルを新しい版に置き換えてから reload します。

```sh
(
  set -e
  cd "$HOME/tools/rex-agent-usage"
  git pull
  rex config reload
)
```

## アンインストール

作成した symlink と、`init.lua` の単独の `pcall(require, "agent_usage")` 行だけを削除します。以下の `sed -i ''` は macOS の BSD sed の構文です。ほかのコードと1行にまとめてある場合は、その呼び出しだけを手動で削除してください。

```sh
(
  set -e
  rex_usage_link="$HOME/.config/rex/agent_usage.lua"
  rex_usage_init="$HOME/.config/rex/init.lua"
  if [ -L "$rex_usage_link" ]; then rm "$rex_usage_link"; fi
  if [ -f "$rex_usage_init" ]; then
    sed -i '' -E "/^[[:space:]]*pcall[[:space:]]*[(][[:space:]]*require[[:space:]]*,[[:space:]]*['\"]agent_usage['\"][[:space:]]*[)][[:space:]]*;?[[:space:]]*$/d" "$rex_usage_init"
  fi
  rex config reload
)
```

tap を設定した場合は、上の Claude 使用上限の手順に従い、元の `statusLine` も手動で復元してください。ログ・HUD キャッシュ・リポジトリフォルダーは削除しません。

## トラブルシューティング (FAQ)

### `Usage unavailable` と表示される

パレットのエラー項目の補助説明を確認し、CLI で Python のパスとファイル権限を確認します。

```sh
command -v python3
python3 "$HOME/tools/rex-agent-usage/agent_usage.py" --help
ls -l "$HOME/.config/rex/agent_usage.lua" "$HOME/tools/rex-agent-usage/agent_usage.py"
rex config check
rex server logs -n 100
```

`rex server logs` は、`rex server start` で起動したローカルの detached サーバーのログ用です。アプリ内蔵サーバーや launchd で起動した場合は、その起動元のログを確認してください。macOS のコンソールアプリでは `Rex`/`rex` プロセスを検索できます。CLI は動くのにパレットだけ失敗する場合は、Rex サーバーでも `python3` が見つかるか、symlink が現在のリポジトリを指しているかを確認します。

### ショートカットが反応しない・競合する

```sh
rex actions | grep agent_usage
rex config check
rex keymap | grep -E 'agent_usage|shift\+cmd\+u'
```

コマンドパレットから **Agent Usage Monitor** が開く場合は、キーの割り当てを確認します。Lua の `rex.bind` のキーを変更し、reload してください。Rex アプリ自体のショートカット設定も確認します。

### エージェントが一覧に表示されない

過去7日間の使用記録も有効な上限情報もないエージェントは非表示になります。データのルートと対象プロセスの環境変数を確認してください。JSON の `status` は、ファイルがない `no local data` と最近の記録がない `no usage in last 7d` を区別します。JSON/JSONL は更新日時が過去8日以内のファイルだけをスキャンします。

### Claude の上限使用率が表示されない

OMC では `CLAUDE_USAGE_CACHE` と HUD の更新状態を、tap では `statusLine` の設定・最初の API 応答・`CLAUDE_RATE_CACHE` と親フォルダーの権限を確認してください。エラーのあるキャッシュやリセット時刻を過ぎた期間は除外し、30分を超えて古くても有効な期間には `snapshot Nm old` を表示します。tap は Claude Code 実行中だけ更新されます。どちらの方式もネットワークやキーチェーンには直接アクセスしません。

### パレットの文字が切れる

第1階層は数値のサマリーだけを表示し、バーは詳細一覧とターミナルに表示します。パレットはプロポーショナルフォントのため、列の整列は保証されません。詳しく見るにはエージェント詳細、**Open live monitor (floating)**、**Open live monitor (split)** を使うか、Rex のウィンドウを広げてください。

ライセンス: MIT
