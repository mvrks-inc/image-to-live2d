# image-to-live2d
[English](README.en.md) | 日本語

立ち絵 1 枚から Live2D® モデルを作る、AI エージェント（Codex・Claude Code など）向けの非公式のスキルです。

https://github.com/user-attachments/assets/4a1d74bb-ea6e-4d5c-b652-a6da6a1a7920

> [!NOTE]
> 現在はプレビュー版です。立ち絵によって仕上がりにばらつきがあり、表情や動きに不自然な部分が残ることがあります。今後、品質や安定性の改善を進めていきます。

## 特長

立ち絵をパーツに分け、隠れていた所を描き足し、顔の向き・腕と指・髪の揺れ・口パク・瞬きを付けます。使える表情・動作・演技はモデルによって異なります。

| 分類 | 標準設定 | 例 |
| --- | --- | --- |
| 表情 | 最大 12 種 | 笑顔、驚き、考え中、涙目 |
| [動作](skills/image-to-live2d/references/encore.md) | 最大 9 種 | 笑顔で手を振る、ピースする、ウインクしながらサムズアップする |
| [演技](skills/image-to-live2d/references/reactions.md) | 最大 12 種 | 目を輝かせる、二度見する、吹き出して笑う |
| 待機 | 2 種 | 話す時、聞く時 |

上の動画では、表情や動作を追加したモデルを使っています。うなずく、首を横に振る、首をかしげる、肩をすくめるといった動作も頼めます。

モデルは Cubism のランタイム形式で出力します。

## 必要なもの

- macOS、Linux（glibc）、Windows 11（PowerShell または WSL 2）。動作を確かめたのは macOS（Apple シリコン）と Linux（x86_64）です。Windows 11（x64）の PowerShell では、準備と試写までを確かめています。Intel の Mac と Linux（arm64）にも準備は対応していますが、確かめていません。musl の Linux（Alpine など）では動きません。
- Codex。GPT-6.3 Astra またはそれ以上の性能を持つモデルを使用してください。Claude Code など他のエージェントでも利用できますが、品質が下がる可能性があります。
- C++17 に対応したコンパイラ（macOS は Xcode Command Line Tools、Linux は `build-essential` など、Windows の PowerShell では MSYS2 UCRT64）。モデルを作る時と試写の時に、スキルが C++ のプログラムをその場でビルドします。
- Windows の PowerShell では Python 3.12 以上（x64）。macOS・Linux・WSL 2 では、準備が Python を入れます。
- Linux と WSL 2 では curl か wget（準備が Python などをダウンロードする時に使います）
- [Live2D Cubism SDK for Native](https://www.live2d.com/sdk/download/native/)
- （ビューアを使う時だけ）[Live2D Cubism SDK for Web](https://www.live2d.com/sdk/download/web/)。結果をブラウザで動かして見るビューアが、この SDK の Core と Framework を使います。無くても、モデル作りと試写の動画はできます。
- 画像生成 AI（Codex など画像生成を持つエージェントでは不要。ほかでは OpenAI か Gemini の API キー、または手持ちの画像生成 AI で作った見本の絵）

## インストール

### 1. スキルを入れる

**Claude Code**

```
claude plugin install image-to-live2d --marketplace mvrks-inc/image-to-live2d
```

Claude Code の中なら `/plugin marketplace add mvrks-inc/image-to-live2d` と `/plugin install image-to-live2d@image-to-live2d` でも入ります。

**Codex**

```
codex plugin marketplace add mvrks-inc/image-to-live2d
codex plugin add image-to-live2d@image-to-live2d
```

Codex の中の `/plugins` → Add Marketplace でも入ります。入れたら起動し直します（Claude Code は `/reload-plugins` でもかまいません）。

**ほかのエージェント**: このレポを clone して `sh install.sh --dest <スキルのフォルダ>` を動かし、起動し直します。

### 2. Cubism SDK をダウンロードする

[ダウンロードページ](https://www.live2d.com/sdk/download/native/)で使用許諾契約に同意して SDK をダウンロードし、「ダウンロード」フォルダに置きます。zip のままでも、展開したフォルダ（Mac の Safari は自動で展開します）でも構いません。

ビューアを使う時は、[Cubism SDK for Web](https://www.live2d.com/sdk/download/web/) も同じように「ダウンロード」に置きます。準備（`sh scripts/setup.sh --web-only`）が、その中の Core（`live2dcubismcore.min.js`）をツール用フォルダに取り出し、Framework をその場で JavaScript に組み立てます（組み立てに esbuild を入れます。ダウンロード 5 MB、入れた後 約 11 MB）。Core も Framework もスキルやビューアのページには入れず、ページはこの場所から読みます。

### 3. 画像生成 AI をセットアップする

見本の絵（5 枚）と、全身で手を下ろして立つ絵でない時の A ポーズの絵を作るのに、画像生成 AI を使います。

- Codex のように画像生成を持つエージェントでは、準備は要りません。
- ほかのエージェントでは、モデルを作るフォルダに `.env` を作り、`OPENAI_API_KEY` か `GEMINI_API_KEY` を書きます（[.env.example](.env.example)）。画像ごとに各社の料金がかかります。
- API キーを使わずに、手持ちの画像生成 AI（ChatGPT など。OpenAI・Gemini 以外でも構いません）で見本の絵を作り、エージェントに渡すこともできます。

最初にモデル作りを頼んだ時に、エージェントが準備のスクリプトを動かし、Python と必要なライブラリをツール用フォルダに入れます。既定の場所は `~/.image-to-live2d` です。

アンインストールする時は、スキルを外してからツール用フォルダを削除します。スキルのフォルダで `sh scripts/setup.sh --print-home`（Windows の PowerShell では `python .\scripts\setup.py --print-home`）を実行すると、使用中の場所を確認できます。

```sh
claude plugin uninstall image-to-live2d@image-to-live2d    # Claude Code
codex plugin remove image-to-live2d@image-to-live2d        # Codex
sh install.sh --uninstall    # install.sh で入れた時（--dest で入れた時は、同じ --dest も付ける）
rm -rf ~/.image-to-live2d    # 既定の場所を使っている場合のみ
```

Windows の WSL 2（Ubuntu）では、手順は Linux と同じです。

### Windows の PowerShell

PowerShell では、エージェントに頼む前に、準備を自分で動かします。

1. Python 3.12 以上（x64）と [MSYS2](https://www.msys2.org/) を入れ、MSYS2 UCRT64 のターミナルで `pacman -S --needed mingw-w64-ucrt-x86_64-{gcc,pkgconf,libpng,cairo}` を動かします。
2. PowerShell で入れたスキルのフォルダに移り、準備を動かします。フォルダは、Codex では `~\.codex\plugins\cache\image-to-live2d\image-to-live2d\<版>\skills\image-to-live2d`、Claude Code では `~\.claude\` の下の同じ場所です（`<版>` の所は、入れた版で変わります）。`C:\msys64` は MSYS2 を入れた場所に合わせます。

   ```powershell
   $env:PYTHONUTF8 = "1"
   $env:Path = "C:\msys64\ucrt64\bin;$env:Path"
   $venv = Join-Path (python .\scripts\setup.py --print-home) "venv"
   python -m venv $venv
   $py = Join-Path $venv "Scripts\python.exe"
   & $py -m pip install --only-binary=:all: --require-hashes -r .\scripts\requirements.txt
   & $py .\scripts\setup.py
   ```

エージェントを動かす PowerShell では、毎回はじめの 2 行（`PYTHONUTF8` と `Path`）を設定します。SDK の場所は、`setup.py` に `--sdk-zip` か `--sdk` で渡せます。

## 使い方

立ち絵を作業フォルダに置き、そこでエージェントを開いて頼みます。

> image-to-live2d のスキルで、`chara.png` を Live2D モデルにして。

エージェントは途中で止まらず、見本の絵・顔の試写・全身のモデルを自分で検査しながら最後まで作り、モデルとビューアと試写を渡します。直したい所は、受け取った後に「手を振る位置を少し下げて」のように伝えます。

向いているのは、正面に近い向きで、全身が入り、両目が開いていて、背景が透明か単色の立ち絵です。全身で手を下ろして立つ絵でない時は、エージェントが先に同じキャラクター・絵柄の A ポーズの絵に直してから作ります。詳しくは [はじめての1体](docs/getting-started.md)。

## 出力

`work/delivery/*-model.zip` に、Cubism のランタイムのファイル（`.moc3`・`.model3.json`・テクスチャ・物理演算・`.exp3.json`・`.motion3.json`）が入ります。試写の動画は `work/review-01/` にできます。

`work/review-01/viewer.html` をダブルクリックすると、ブラウザでビューアが開きます。画面上部の「日本語」「EN」で表示言語を切り替えられます。表情・動作・演技・待機をボタンで選び、スライダーでパラメータを調整できます。選んでいるボタン（とそのキー）をもう一度押すと解除され、表情は「ふつう」、待機は「なし」に戻り、再生中や一時停止中の動作・演技はそこで止まって選んでいる待機に戻ります。終わった動作・演技は、押すともう一度再生します。変更は保存されません。Cubism SDK for Web が要ります。モデルが入っているので、人に配らないでください。

頭・目・口・体・呼吸は Cubism の標準のパラメータ ID を使い、口パクと瞬きは `.model3.json` の `LipSync` と `EyeBlink` のグループに入っています。

### 試作の自動整理

初期設定では、キャラクターごとに目視確認済みの直近 2 版をそのまま残します。古い試作は、整理対象として記録してから 24 時間が過ぎると、同じ作業フォルダで次にそのキャラクターを生成した時や試作を確認済みにした時に、一部の中間ファイルを完全に削除します。原画・PSD・モデルの ZIP・納品用の試写は残ります。

全ての版を残すには、ツール用フォルダの `retention.json` で `"enabled": false` を指定します。ファイルがなければ `{"enabled": false}` と書いて保存してください。[版ごとの保護と整理の詳細](skills/image-to-live2d/references/produce.md#automatic-draft-cleanup)

## NoLang でキャラクター動画を作る

[NoLang](https://no-lang.com/?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d) は、テキストから動画を生成する AI サービスです。このスキルで作った Live2D モデルを登録すると、たとえばこんなクイズ動画が作れます。

https://github.com/user-attachments/assets/f1e55ccb-9efb-4378-977f-defa594ba93c

「問題を出すときは月を指さす」「答えを言うときは笑顔になる」など、セリフごとにキャラクターの表情やしぐさを指定できます。

### エージェントに動画制作まで頼む

[NoLang Skill](https://no-lang.com/plugin?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d) をインストールすると、モデルを作ったエージェントにキャラクターの登録から動画制作まで頼めます。

> このキャラクターを NoLang に登録して、月の満ち欠けをテーマにしたクイズ動画を作って。

### Web版のNoLangで動画を作る

モデルを作ったエージェントに、次のように伝えてください。

> このキャラクターを NoLang で使いたいので、NoLang 用の ZIP を書き出して。

PC で [NoLang のキャラ作成ページ](https://no-lang.com/char?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d)を開き、書き出された `*-nolang.zip` を展開せずにアップロードしてください。キャラクターを登録すると、そのまま動画を作れます。

[キャラクターの登録から動画制作までの詳しい手順](docs/getting-started.md#7-nolang-で動画を作る)

## 制限

- 横向き・後ろ向き・座った姿勢、手が隠れている絵、長く垂れた袖、細かい装飾の多い絵は、仕上がりにばらつきが出ます。

## 文書

- [はじめての1体](docs/getting-started.md)
- [うまくいかない時](docs/troubleshooting.md)

## 貢献

[CONTRIBUTING.md](CONTRIBUTING.md) を見てください。

## AI エージェント向け

ユーザーにこのスキルを入れるよう頼まれたら、[インストール](#インストール)のコマンドで入れます。Cubism SDK の zip（ビューアを使うなら SDK for Web の zip も）は、ユーザー自身にダウンロードしてもらいます。入れた後、新しいセッションを始めるようユーザーに伝えます。

## ライセンス

[Apache License 2.0](LICENSE)
