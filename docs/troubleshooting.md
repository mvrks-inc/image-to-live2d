# うまくいかない時
[English](troubleshooting.en.md) | 日本語

## 準備

| 症状 | 直し方 |
|---|---|
| エージェントがスキルを見つけない | 入れた後にエージェントを開き直します。Codex は `codex plugin list`、Claude Code は `/plugin` に `image-to-live2d` が出るかを見ます。`install.sh` で入れた時は、`~/.codex/skills/image-to-live2d/SKILL.md`（Claude Code は `~/.claude/skills/image-to-live2d/SKILL.md`）があるかを見ます。 |
| コンパイラが無いと言われる | [コンパイラ](../README.md#必要なもの)を入れて、準備をもう一度動かします。macOS と Linux で入れられない時は、準備に `--compiler zig` を付けます。試写のコマは、CPU の種類やコンパイラ（Zig を含む）が違うと、色が 1 階調ほど違うことがあります。 |
| `No matching distribution found for numpy…` と出る | 準備に使った Python が古い（3.11 以下）です。Python 3.12 以上で仮想環境を作り直し、もう一度動かします（[Windows の PowerShell](../README.md#windows-の-powershell)）。 |
| 準備が `runs under Rosetta` と言って止まる | Apple シリコンの Mac で、Rosetta で動く端末から準備を動かしています。Rosetta を使わない端末で動かすか、`arch -arm64 sh scripts/setup.sh` で動かします。 |
| Windows で g++・pkg-config・DLL が見つからない | エージェントを動かす PowerShell で、MSYS2 UCRT64 の `bin` を PATH の先頭に足します（[Windows の PowerShell](../README.md#windows-の-powershell)）。 |
| 準備のダウンロードが失敗する | プロキシの中では、準備を動かす前に `HTTPS_PROXY` を設定します。 |
| `~/.image-to-live2d` に書き込めない | 書き込める新しいフォルダを `AGENT_LIVE2D_HOME` に設定します。準備を動かす時と、エージェントを動かす時の両方で設定します。 |
| ビューアが「Core か Framework が読み込めない」と出る・`viewer.py` が SDK for Web が無いと言う | [Cubism SDK for Web](https://www.live2d.com/sdk/download/web/) の zip か展開したフォルダを「ダウンロード」に置き、`sh scripts/setup.sh --web-only`（Windows の PowerShell では `& $py .\scripts\setup.py --web-only`）を動かします。別の PC で開いた時や SDK を動かした後は、ページのボタンで `live2dcubismcore.min.js` と `framework.js`（どちらもツール用フォルダの `web/` の下）を一緒に選ぶか、エージェントにページを作り直してもらいます。 |
| `doctor.py` の画像 API の行が `WARN` | Codex では気にしなくて構いません。ほかのエージェントでは、作業フォルダに `.env` を作ります（[.env.example](../.env.example)）。 |

### `doctor.py` で `MISSING` が出る

| 行 | 直し方 |
|---|---|
| `Cubism SDK for Native` | SDK が見つかっていません。zip か展開したフォルダが「ダウンロード」にあるかを確かめるか、`--sdk-zip`（展開したフォルダは `--sdk`）で指定して、準備をもう一度動かします。 |
| `SDK Framework` | `--sdk` で渡したフォルダが、SDK の一番上（`Framework` と `Core` のあるフォルダ）ではありません。 |
| `Core library` | OS に合う Core が見つかりません。環境変数 `CUBISM_CORE` で、macOS は `.dylib`、Linux と WSL 2 は `.so`、Windows は `.dll` を渡します。`.a` は使えません。 |
| `Loading Core`・`Linking with Core` | OS と CPU が SDK の Core と合っているかを確かめます。macOS で「開発元を検証できない」と出たら、システム設定の「プライバシーとセキュリティ」で許可します。 |
| `Building the Framework` | その SDK の Framework がビルドできません。確かめた版（SDK 5-r.5）を使うか、SDK の版を添えて issue で知らせてください。 |

試写の途中で `csmGetParameterRepeats` などが見つからない時は、Framework と Core の版が合っていません。同じ zip に入っていた組み合わせを使います。

## 仕上がり

| 症状 | 頼み方の例 |
|---|---|
| 動かす前から原画と別人に見える | 「動かす前の姿を原画と並べて、目・鼻・口の位置と髪飾りを合わせ直して。ここが直るまで動作は後回しで」 |
| 腕だけが動き、胴が固い | 「腕を上げる時、肩・胸・腰も少し遅れてついてくるようにして」 |
| 手を振る時に腕が伸びたまま | 「手を振る時は肘を曲げて、前腕から振って」 |
| 手の形が一瞬で切り替わる | 「手の形が変わる前後に中間の形を入れて、手首の位置をそろえて」 |
| 指が欠ける・指の数が違う | 「小指が切れている。手の形の一覧を拡大して、全部の手形の指を確かめて直して」 |
| 横を向くと顔が平たく見える | 「角度の見本と実際の顔を並べて、遠い側の目の幅と頬の見え方を合わせて」 |
| 髪が板のように揺れる | 「髪を束ごとに分けて揺らして。頭が止まった後の収まりも見せて」 |
| 口が勝手に開く・笑うと話せない | 「表情と動作に口の開閉が入っていないか確かめて」 |
| お辞儀が崩れる | お辞儀は標準に入れていません。浅い礼にするか、外すことを勧めます。 |

## NoLang で使うとき

| 症状 | 直し方 |
|---|---|
| 表情や動作が出てこない | [変換後の ZIP](getting-started.md#7-nolang-で動画を作る)（`*-nolang.zip`）を登録したか確認します。必要なら「この ZIP が NoLang で使えるか、変更せずに調べて」と頼みます。 |
| 試写と NoLang で見え方が違う | 試写は CPU での簡易な描画です。NoLang で作った動画を見せて、エージェントに原因を調べてもらいます。 |
| アップロードできない | 変換後の ZIP を展開せずに使ってください。ファイルが大きい場合は、どの素材が容量を占めているかエージェントに調べてもらいます。 |
