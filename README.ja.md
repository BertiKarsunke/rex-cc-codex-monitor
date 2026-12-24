# Agent Usage for Rex

[English](README.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

Rex で Claude Code・Codex・Gemini CLI・opencode・Pi のローカル使用量と使用上限を確認できます。コマンドパレット (`rex.ui.pick`) とターミナルの live モニターに対応しています。収集処理はローカルログを読み取り専用で開き、外部へのネットワークリクエストは行いません。

## 前提条件

- macOS
- Custom UI (`rex.ui.pick`) に対応した Rex 1.0.1 以降
- `python3`：標準ライブラリのみを使用し、パッケージのインストールは不要

## クイックスタート (インストール)

1. `rexpkg install agent-usage` を実行するか、リポジトリを `~/.config/rex/plugins/agent-usage` に clone します。
2. `~/.config/rex/init.lua` に `require("plugins.agent-usage").setup{ key = "shift+cmd+u" }` を追加します(rexpkg は自動で追加します。ショートカットには `key` を指定)。
3. `rex config reload` を実行し、`Shift+Cmd+U` を押すか、コマンドパレットから **Agent Usage Monitor** を実行します。

インストールガイド：[INSTALL.ja.md](INSTALL.ja.md)

## 画面例

以下の数値・時刻・モデル名はすべて例であり、実際のアカウントの値ではありません。

第1階層のコマンドパレット：

```text
Claude  5h 34% · 7d 8%
  today 33.8K · resets 16:12
Codex  5h 17% · 7d 5%
  today 4.6M · resets 16:12
Refresh
Open live monitor (floating)
Open live monitor (split)
```

第2階層の Claude 詳細一覧：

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

幅の狭いターミナルでの compact 表示：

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

## 機能と使い方

- Claude Code・Codex・Gemini CLI・opencode・Pi のトークン使用量に対応します。
- Claude の上限使用率は statusline tap または既存の OMC HUD キャッシュ、Codex はローカルログから取得します。OMC は必須ではありません。
- エージェントごとの1行サマリーから、第2階層の詳細と過去7日間のモデル別上位5件を開けます。
- データのないエージェントや取得できない上限項目は表示しません。
- CLI は `--json`、`--watch N`、`--rex-items`、`--rex-items --agent ID` に対応します。

パレットは第1階層のサマリーと第2階層のエージェント詳細で構成されます。サマリーではデータのあるエージェントを1行ずつ表示します。

- 上限情報がある場合、5時間・週間の**使用率**を数値で表示します。例：`Codex  5h 34% · 7d 8%`。
- 上限情報がない場合は、過去5時間 (`5h`) と7日間 (`7d`) の使用量を表示します。例：`Claude  5h 33.8K · 7d 75.9K`。指標は Claude では output、ほかは total を使い、total がなければ output を使います。
- 補助行には `today` の使用量を表示します。上限情報があればリセット時刻と30分を超えたスナップショットの経過時間、opencode・Pi では本日のコストも表示します。
- エージェントを選ぶと、上限・期間別の全フィールド・過去7日間のモデル別上位5件とバーを表示します。モデル情報のないログはモデル一覧から除外します。上限バーの `█` は使用済み、`░` は残りを表します。詳細行を選ぶと同じ一覧を再表示します。
- **← Back** はデータを再収集して第1階層に戻ります。第1階層の **Refresh** も再収集します。どちらの階層でもキャンセルすると終了します。
- 両方の階層に **Open live monitor (floating)** と **Open live monitor (split)** があります。前者はフローティングウィンドウ、後者は現在の pane の下に開きます。各形式につき1つを保持し、再度選ぶと既存のモニターへフォーカスします。30秒ごとに自動更新し、`q` で終了、`r` で即時更新、`Ctrl+C` でも終了できます。pane のラベルには各エージェントの5時間使用量を表示します（上限があれば使用率、なければトークン数）。

プロジェクトのルートから CLI を実行することもできます。

```sh
python3 agent_usage.py
python3 agent_usage.py --json
python3 agent_usage.py --watch 30
python3 agent_usage.py --rex-items
python3 agent_usage.py --rex-items --agent codex
```

ターミナルの幅に応じて、幅広の表と compact 表示を自動で切り替えます。CLI のトークンバーは、各期間の使用量を同じエージェントの `7d` と比較します。compact 表示の `5h lim`・`7d lim` は上限の行で、`used` と `left` は使用率と残りの割合です。

## データソース

| エージェント | 既定のパス | 集計項目 | 上限 | 環境変数 |
| --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/projects/**/*.jsonl` | input、output、キャッシュ作成・読み込み | statusline tap / OMC HUD キャッシュのうち最新の有効なスナップショット | `CLAUDE_DIR`, `CLAUDE_USAGE_CACHE`, `CLAUDE_RATE_CACHE` |
| Codex | `~/.codex/sessions/**/*.jsonl` | input, output, cached input, reasoning, total | ローカルの `rate_limits` スナップショット | `CODEX_DIR` |
| Gemini CLI | `~/.gemini/tmp/**/session-*.json` | input, output, cached, thoughts, total | なし | `GEMINI_DIR` |
| opencode | `~/.local/share/opencode/opencode.db` | input、output、reasoning、キャッシュ読み込み・書き込み、コスト | なし | `OPENCODE_DIR` |
| Pi | `~/.pi/agent/sessions/**/*.jsonl` | input、output、キャッシュ読み込み・書き込み、total、コスト | なし | `PI_DIR` |

環境変数にはログのルートディレクトリを指定します。`OPENCODE_DIR` は `opencode.db` があるディレクトリです。opencode の旧形式の JSON ログは読み込まず、SQLite DB を `mode=ro` で開きます。

`CLAUDE_USAGE_CACHE` は OMC キャッシュファイルのパスで、既定値は `~/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json` です。tap キャッシュは `CLAUDE_RATE_CACHE` で指定し、既定値は `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json` です。ネットワークやキーチェーンにアクセスせず、2つのキャッシュのうち最新の有効なスナップショットを読み込みます。OMC を使わない設定方法は [Claude の使用上限の設定](INSTALL.ja.md#claude-の使用上限-任意)を参照してください。

## 集計と制約

- `5h`：過去5時間、`today`：ローカルの午前0時以降、`7d`：過去7日間です。
- データがないエージェントや過去7日間に使用記録がないエージェントは非表示になります。JSON の `status` では `no local data` と `no usage in last 7d` を区別します。
- 更新日時が過去8日以内の JSON/JSONL ファイルだけを読み込みます。壊れた行や読み込めない DB はスキップします。
- Codex の上限は最後の `rate_limits` イベントのスナップショットであり、サーバーへのリアルタイム問い合わせではありません。
- Claude の上限は tap または OMC キャッシュの更新に依存します。tap は Claude Code の実行中に statusline へ上限データが渡されたときだけ更新されます。エラーのあるキャッシュやリセット時刻を過ぎた期間は除外します。Gemini のセッションリーダーは best-effort 実装で、このマシンの実ログでは未検証です。
- opencode のコストはログの値をそのまま合計し、料金表から再計算しません。
- パレットは自動更新されません。**Refresh** を選んでください。パレットはプロポーショナルフォントのため、バーは表のようには揃いません。

## アンインストール (Uninstall)

`init.lua` から `require("plugins.agent-usage")` の行を削除し、`~/.config/rex/plugins/agent-usage` を消してから reload します。
既存の設定を保つコマンドは [INSTALL.ja.md のアンインストール手順](INSTALL.ja.md#アンインストール)を参照してください。

## テスト

```sh
python3 test_agent_usage.py
```

## ファイル構成

```text
init.lua                 # Rex plugin: action, palette, live monitor (setup{ key, interval })
agent_usage.py           # collector, CLI, palette items
claude_statusline_tap.py # Claude statusline passthrough, captures limit fields only
test_agent_usage.py      # tests with temporary logs and read-only SQLite fixtures
README*.md               # overview and usage (en, ja, ko)
INSTALL*.md              # install, configure, update, uninstall, troubleshooting
LICENSE
```

ライセンス: MIT
