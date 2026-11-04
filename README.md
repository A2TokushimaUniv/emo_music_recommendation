[README.md](https://github.com/user-attachments/files/34351597/README.md)
# プロトタイプ（評価実験・ポスターのデモ）

| ファイル | 役割 |
|---|---|
| `app.py` | Web サーバ（分析モード／ユーザ評価モード、ログイン、記録、その場の検索と解析） |
| `core.py` | 推薦の中身（multi_rel、似ている理由、クラスタ、地図の座標）。`app.py` と `export_demo.py` で共通 |
| `store.py` | 記録のデータベース（SQLite）：参加者・操作の記録・評価・解析の依頼・検索結果 |
| `live.py` | その場の検索（YouTube Data API）と解析の依頼の処理（`new_videos/run_new.sh` を呼ぶ） |
| `index.html`, `admin.html` | 実験画面と管理画面 |
| `export_demo.py`, `demo_api.js` | ポスター用のデモ版（サーバのいらない静的なファイル一式）を書き出す |
| `mobile.html` | デモ版のスマホ・タブレット用の簡易画面（書き出すと `m.html`）。QR コードからはこちらを開く |
| `analyze_ratings.py` | 評価の集計（手法ごと・条件ごと、検定つき） |

```bash
pip install flask pandas numpy scipy scikit-learn requests plotly
```

---

## 1. 評価実験（研究室）

### 準備：未知動画のプールを事前に解析する
```bash
cd experiments/new_videos
bash run_new.sh collect     # 条件に合う動画を集める → review_sheet.csv を見て new_videos.csv の keep を直す
bash run_new.sh comments    # （任意）コメントの感情ラベル。プールの予測の当たり具合を確かめたいとき
bash run_new.sh features    # 特徴抽出（歌詞・音響・Gemini・フレーム・CLIP/SigLIP・VLM・WRIME・段落の埋め込み）
bash run_new.sh predict     # 予測 → new_out/rec_db_with_new.csv（DB ＋ 未知動画のプール）
```
`run_new.sh` の冒頭の場所（`BASE`, `LYRICS_DIR` など）は環境変数で指定できます。VLM は DB と同じ `gemma4:e4b` が既定です。

### 起動
```bash
cd experiments
ADMIN_PIN=8642 python prototype/app.py --db new_videos/new_out/rec_db_with_new.csv \
    --study --method multi_rel --compare best_adm,random
```
- 推薦は、提案手法（`multi_rel`）と比較手法（`best_adm`＝これまでの予測分布、`random`）の上位5件ずつを混ぜて、手法名を伏せて表示します。起点は既存曲、推薦の対象は画面で選んだグループ（下記）です。
- 記録は `prototype/logs/study.sqlite` です。実験の前後にコピーしてバックアップしてください。
- 同じネットワークの別のPCから `http://<このPCのIP>:5000/` で開けます。学外には公開しないでください。

### 起点と推薦の対象（`--seed`, `--targets`）
- `--seed known`（評価モードの既定）: 起点に選べるのは既存曲（DB の動画）。推薦の対象は、画面右の「推薦する曲」のチェックボックスで選ぶ
  （既定: シティポップ・ボーカロイド。ほかに「その他の新曲」「既存曲」）。「既存曲」を入れると候補の大半が DB の動画になる
- グループは `--targets "シティポップ=citypop*;ボーカロイド=vocaloid*;平成ヒット=heisei_*;洋楽=western_*;その他の新曲=*;既存曲=db"`（既定）で変えられる
  （db＝既存曲、*＝ほかのグループにない未知動画のカテゴリ）。最初のチェックは `--targets-default`
- 選んだ対象は events（present・rate・targets）に記録し、present の各推薦には category（db または未知動画のカテゴリ）も残す
- `--seed new`（旧 `--seed-new-only`）: 未知動画を起点にして DB の動画を推薦する、従来の評価

### 必須の特徴量（`--require`）
- 左の一覧の下の「必須の特徴量」でチェックしたモダリティ（映像（Gemini）・映像（画像）・歌詞・音響）の特徴がない動画を、起点の一覧・地図・推薦のすべてから外す
- 特徴の有無は rec_db の has_<モダリティ> 列（predict_new.py が作る）。予測は特徴がなくても平均で埋まるため、別に記録している
- 最初からチェックを入れるには `--require lyrics,audio`。選んだ内容は events（present・rate・require）に記録する

### 印象で探す・履歴と好み
- 左の「印象で探す」タブ: 感情語やフレーズ（例: 切なくて懐かしい、元気が出る）から、その印象に近いと予測された曲を探す。
  語は impression.py の辞書（約250語。形容詞の活用・打ち消し・「とても」なども扱う）で10感情の重みにし、multi_rel の空間
  （モダリティ×感情、信頼度で重み付け）で近い曲を並べる。「当てはまった印象」に根拠のモダリティを表示。推薦の対象・必須の特徴量にも従う
- 辞書にない語も使う場合は `--impression-embed intfloat/multilingual-e5-large`（意味の近い辞書の語に置き換える。初回にモデルを読み込む）
- 「履歴・好み」タブ: 印象の検索の履歴（押すと検索し直す）、再生した曲、好みを評価した曲。再生画面の下でも 1〜5 で好みを評価できる
- 好みの評価が `--pref-min`（既定 3）曲以上になると、提案手法（multi_rel）の推薦と印象の検索に好みを反映する
  （起点との近さ ＋ `--pref-weight`（既定 0.3）× 好みのベクトルとの近さ。好みのベクトルは評価 3 を中立に、高い曲へ寄せ低い曲から離す）。
  比較手法（best_adm・random）には反映しない。`--personalize off` で記録だけにする
- 記録: queries（検索の語・読み取った語・結果）、prefs（参加者×動画の好み）、events（impression・pref・play。推薦の present には personalized と n_prefs）
- デモ版でも印象で探すは使える（辞書だけ、ブラウザの中で計算）。履歴と好みはデモ版にはない

### クラスタの分析・推薦の根拠・YouTube で開く
- 画面右上の「クラスタの分析」（分析モード・デモ版。評価モードでは `--cluster-view on` で表示）: クラスタごとに
  予測した感情とコメントの感情、メタデータの特徴（ほかのクラスタより有意に高い／低い）、歌詞の言葉のワードクラウド
  （特徴的な言葉／よく出る言葉）、変数を選んだ箱ひげ図と検定の表（Kruskal–Wallis の ε²、Mann–Whitney の Cliff の δ と Holm 補正、
  割合はカイ二乗と Cramér の V）
- 使うデータ: video_meta.csv と lyrics_words.csv（new_videos/make_extras.py が作る。run_new.sh predict の最後で自動）。
  ないときは、その部分だけ表示しない
- 推薦の「なぜこの曲？（詳しく）」: 近さの段階と順位（候補の中で何番目か）、文章での説明、共通して強い「モダリティ×感情」を
  選んだ曲とこの曲で並べた棒（平均からの強さ z）、違う点（片方だけ強い感情）、共通する歌詞の言葉、投稿年・リリース年の目安・
  テンポなどの比較、映像の説明（Gemini の要約）。評価モードでは「理由あり」の条件の参加者だけに表示
- 再生: 右上の「再生」で「この画面で／YouTube で開く」を選べる。埋め込みが許可されていない動画は、その場で案内を出し、
  次からは自動で YouTube で開く。各推薦にも「YouTube ↗」のリンク。記録には play・play_external・embed_error が残る
- デモ版: クラスタの統計と根拠は入る。歌詞の言葉は `export_demo.py --with-words` を付けたときだけ（クラスタ単位の集計のみ）

### 参加者の準備
1. `http://<このPCのIP>:5000/admin` を開き、ID `admin`・PIN（`ADMIN_PIN`）でログインします。
2. 「参加者を作る」で人数を入れて作成すると、ID（P01…）と4桁の PIN が表示されます。**PIN はこの時にしか表示されない**ので、印刷するかコピーして保管してください。
3. 条件（`explain`＝似ている理由あり、`noexplain`＝なし）は作成順に交互に割り付けます。全員に理由を出す場合は `--explain`、条件を変える場合は `--conditions` で指定します。

### 参加者の操作
1. `http://<このPCのIP>:5000/` を開き、ID と PIN でログインします。
2. 左の一覧から曲を1つ選ぶと、推薦が表示されます。サムネイルをクリックすると再生できます。
3. 各推薦について「感情の近さ」「見てみたい」（1〜5）と「知っている」に答えて送信します。回答済みの曲には ✓ が付きます。

### 集計
管理画面の「書き出し」から `ratings.csv` を保存して、次を実行します。
```bash
python prototype/analyze_ratings.py ratings.csv                    # 手法ごと・条件ごとの平均と検定
python prototype/analyze_ratings.py ratings.csv --exclude-known    # 知っている曲を除く
```
`events.csv` には、ログイン・選んだ曲・表示した推薦（どの手法の何位か）・再生・検索・解析の依頼が時刻つきで残ります。

### その場の検索と解析（オプション、`--live`）
```bash
export YOUTUBE_API_KEY=... GEMINI_API_KEY=... SPOTIFY_CLIENT_ID=... SPOTIFY_CLIENT_SECRET=...
# vLLM（歌詞の感情）と Ollama（ローカル VLM）を起動しておく
ADMIN_PIN=8642 python prototype/app.py --db new_videos/new_out/rec_db_with_new.csv \
    --study --seed-new-only --method multi_rel --compare best_adm,random --live
```
- 左の「YouTube で探す」タブで検索し、「解析する」を押すと依頼されます。解析が終わると「選ぶ」ボタンが出ます。
- 解析は別スレッドで `new_videos/run_new.sh` の features と predict を、作業フォルダ `new_videos/live_work/` で実行します。
  - 1回あたり数分かかります。特徴量の表の作り直しとモデルの学習があるためです。依頼はまとめて処理します。
  - 初回は、プールの歌詞・音響の結果を作業フォルダに写してから始めます。
  - 待っている間も、参加者は候補の曲で評価を続けられます。
- 解析が終わった曲は、依頼した参加者の候補に加わります。結果は保存されるので、再起動しても残ります。
- 失敗した場合の詳細は `new_videos/live_work/logs/` にあります。インディーズの曲は、歌詞や音響が取れないことが多いです。
- 検索は1回で約102単位を使います。1日の上限は `--search-cap`（既定 3,000 単位≒30回）です。検索結果は3日間保存して再利用します。

---

## 2. ポスター発表のデモ

解析済みのデータだけを使う軽量版です。サーバ・GPU・API キーはいりません。推薦・似ている理由・クラスタ・地図は、ブラウザの中で計算します。

### 書き出す
```bash
python prototype/export_demo.py --db new_videos/new_out/rec_db_with_new.csv --out demo
```
`demo/` に `index.html`, `data.js`, `demo_api.js`, `plotly.min.js` ができます（合わせて6 MB 程度）。
- 含まれるもの：動画の ID・タイトル・アーティスト名、予測分布、multi_rel のベクトル、地図の座標、クラスタ
- 含まれないもの：歌詞の本文、コメント、コメントの感情分布（正解）、API キー、評価の記録

### 確かめる（ノートPCの予備も同じ）
`demo/index.html` をブラウザで開きます。サムネイルと動画の再生にはインターネット接続が必要ですが、推薦と地図は接続がなくても動きます。会場の回線が不安定なときは、ノートPCでこのファイルを開いて見せます。

### 外部に公開する（おすすめ：GitHub Pages）
1. GitHub で新しいリポジトリを作ります（公開リポジトリ。例：`music-emotion-demo`）。
2. `demo/` の4つのファイルを、リポジトリの一番上にアップロードします（Web 画面の「Add file → Upload files」でドラッグ＆ドロップできます）。
3. Settings → Pages で、Source を「Deploy from a branch」、Branch を `main` と `/ (root)` にして保存します。
4. 数分後に `https://<ユーザ名>.github.io/music-emotion-demo/` で開けるようになります。
5. この URL の QR コードをポスターに載せます。
   ```bash
   pip install qrcode[pil] && python -c "import qrcode; qrcode.make('https://<ユーザ名>.github.io/music-emotion-demo/').save('qr.png')"
   ```

公開リポジトリの中身は誰でも見られます。予測結果を公開してよいか、共著者と確認してから公開してください。ほかに Cloudflare Pages や Netlify でも、`demo/` フォルダをそのまま置けば動きます。

### デモで見せられること
- 「新しい動画（未知動画）」から曲を選ぶ → コメントの少ない曲でも推薦できる（コールドスタート）
- 似ている理由（例：映像（Gemini）の懐かしさ、歌詞の切なさ）と、根拠のモダリティの内訳
- 推薦手法の切り替え（モダリティ×感情／これまでの予測分布／ランダム）
- 地図の点の色をクラスタに切り替えて、曲の傾向のまとまりを見る

---

## 3. 別の環境に移す（配布版を作る）
```bash
python prototype/make_package.py --out ../emomap_app                  # データなし
python prototype/make_package.py --out ../emomap_app --data new_videos/new_out --name 20261102   # データを入れた状態で
```
`emomap_app/`（と `emomap_app.zip`）に、動作に必要なものだけをまとめる（サーバ・画面・plotly.min.js・データの差し替えツール・
デモ版の書き出し・評価の集計・run.sh・README）。使い方は emomap_app/README.md。開発はこのフォルダで続け、配布するときに作り直す
（作り直しても emomap_app の data/・logs/・.env は残る）。

## ポスター発表のデモ（PC版・スマホ版）
```bash
# 公開用（QR コードの先）: demo/m.html がスマホ版、demo/index.html が PC 版
python export_demo.py --db <rec_db_with_new.csv> --out demo --include-new --mobile-note '<p>予稿: HCGシンポジウム2026</p>'
# 会場のノートPC用: 再生と YouTube へのリンクを出さない
python export_demo.py --db <rec_db_with_new.csv> --out demo_pc --include-new --no-play
```
- スマホ版: 曲から探す（種類で絞り込み、別のアーティストだけ、なぜこの曲？）・印象で探す・説明。再生は「YouTubeで開く」で YouTube アプリへ
- `--include-new` を付けると、PC版でもシティポップ・ボカロ・平成・洋楽などの新しく解析した曲を推薦の対象にする
- 静的なファイルだけなので、GitHub Pages などに demo/ を置き、Google サイトからはリンク（またはボタン）で m.html を開く
- 公開する前に共著者と確認する（歌詞・コメント・正解の分布は入らないが、曲名・予測は入る）
