"""
プロトタイプを、別の環境に移せる1つのフォルダ（と zip）にまとめる。

    python prototype/make_package.py --out ../emomap_app [--data new_videos/new_out --name 20261102]
    → emomap_app/ と emomap_app.zip（--data を付けると、そのデータを入れた状態で作る）

動作に必要なものだけを入れる（実験のスクリプト・歌詞・コメント・特徴量・API キーは入れない）。
開発はこれまでどおり experiments/prototype で行い、配布するときにこのスクリプトで作り直す。
"""
import argparse
import os
import shutil
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = ["app.py", "core.py", "store.py", "impression.py", "insights.py", "live.py"]
WEBF = ["index.html", "admin.html", "demo_api.js", "mobile.html"]
TOOLS = ["install_data.py", "export_demo.py", "analyze_ratings.py"]

RUN_SH = r'''#!/usr/bin/env bash
# 感情マップ推薦（プロトタイプ）の起動。使い方は README.md
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }
PY=${PYTHON:-python3}
[ -x .venv/bin/python ] && PY=.venv/bin/python
PORT=${PORT:-5000}
cmd=${1:-help}; shift || true
case "$cmd" in
  setup)     ${PYTHON:-python3} -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -r requirements.txt
             echo "→ 準備できました。データを入れる: ./run.sh install <new_out のフォルダ>" ;;
  install)   $PY tools/install_data.py install "$@" ;;
  data)      $PY tools/install_data.py "${@:-list}" ;;
  study)     exec $PY app.py --study ${STUDY_ARGS:---method multi_rel --compare best_adm,random} --port "$PORT" "$@" ;;
  analysis)  exec $PY app.py --port "$PORT" "$@" ;;
  demo)      $PY tools/export_demo.py --out "${1:-demo}" "${@:2}" ;;
  ratings)   $PY tools/analyze_ratings.py "$@" ;;
  check)     $PY - <<'EOF'
import importlib, os
for m in ["flask", "pandas", "numpy", "scipy", "sklearn", "requests"]:
    try: importlib.import_module(m); print("○", m)
    except ImportError: print("×", m, "（./run.sh setup を実行）")
cur = os.path.join("data", "CURRENT")
print("データ:", open(cur).read().strip() if os.path.exists(cur) else "×（./run.sh install <new_out> で入れる）")
print("ADMIN_PIN:", "設定済み" if os.environ.get("ADMIN_PIN") else "未設定（.env に書く。未設定なら起動時に表示）")
EOF
             ;;
  *) cat <<'EOF'
使い方: ./run.sh <コマンド>
  setup              仮想環境（.venv）を作って必要なパッケージを入れる（最初に1回）
  check              準備ができているか確かめる
  install <フォルダ>  推薦のデータを入れて切り替える（predict_new.py の new_out。--name 名前 --note メモ）
  data [list|use 名前|remove 名前]   入れてあるデータの一覧・切り替え・削除
  study              ユーザ評価モードで起動（参加者ID＋PIN。STUDY_ARGS で手法などを変える）
  analysis           分析モードで起動（ログインなし）
  demo [出力先]       ポスター用のデモ版（静的なファイル一式）を書き出す
  ratings <ratings.csv>  評価の集計
  ※ 起動中にデータを差し替えたら、管理画面（/admin）の「読み込み直す」で反映
EOF
  ;;
esac
'''

ENV_EX = '''# ./run.sh が読み込む設定（.env という名前でコピーして使う。このファイルは共有しない）
ADMIN_PIN=8642
PORT=5000
# ユーザ評価モードの設定（app.py の引数）
STUDY_ARGS="--method multi_rel --compare best_adm,random --targets-default シティポップ,ボーカロイド"
# その場の検索と解析（--live）を使う場合だけ（実験の環境が必要）
# YOUTUBE_API_KEY=
# RUN_NEW=/path/to/experiments/new_videos/run_new.sh
# LIVE_WORK=/path/to/experiments/new_videos/live_work
# POOL_LIST=/path/to/experiments/new_videos/new_videos_kept.csv
'''

REQ = '''flask>=3.0
pandas>=2.0
numpy>=1.24
scipy>=1.10
scikit-learn>=1.3
requests>=2.31
# 任意: 印象で探すで辞書にない語も使う（--impression-embed intfloat/multilingual-e5-large）
# sentence-transformers>=3.0
'''

README = '''# 感情マップ推薦（プロトタイプ）

楽曲動画のコメントに集まりそうな感情を、映像・歌詞・音響・投稿情報から予測し、その近さで曲を推薦するシステムの
プロトタイプです。研究室の評価実験（ユーザ評価モード）と分析（分析モード）、ポスター用のデモ版の書き出しができます。

## フォルダ
```
emomap_app/
  run.sh              起動・データの差し替えなど（./run.sh で使い方）
  app.py ほか          サーバ（Flask）と推薦の計算（core.py）・記録（store.py）・印象の辞書（impression.py）
  web/                画面（index.html, admin.html）、描画ライブラリ（plotly.min.js。オフラインでも動く）
  tools/              データの入れ替え（install_data.py）、デモ版の書き出し、評価の集計
  data/CURRENT        今使っているデータの名前
  data/bundles/<名前>/ 推薦のデータ（rec_db_with_new.csv ほか、MANIFEST.json）
  logs/study.sqlite   評価実験の記録（参加者・操作・評価・印象の検索・好み）
  .env.example        設定の例（.env にコピーして使う）
```

## 新しい環境での準備
```bash
unzip emomap_app.zip && cd emomap_app
./run.sh setup                 # Python 3.10 以上。.venv に flask・pandas などを入れる
cp .env.example .env           # ADMIN_PIN などを書き換える
./run.sh check                 # 準備ができているか
./run.sh data list             # 入っているデータ（同梱していれば * が付く）
```

## 起動
```bash
./run.sh study                 # ユーザ評価モード → http://<このPCのIP>:5000/  管理画面 /admin（ID admin・PIN は .env）
./run.sh analysis              # 分析モード（ログインなし）
./run.sh study --explain       # app.py の引数をそのまま足せる（python app.py -h で一覧）
```
学外には公開しないでください（同じネットワークの中だけで使う）。

## データの差し替え（実験の環境で予測し直したとき）
実験の環境で `bash run_new.sh predict` を実行すると `new_videos/new_out/` ができます。そのフォルダをこの環境にコピーして:
```bash
./run.sh install /path/to/new_out --name 20261102 --note "平成・洋楽を追加"
```
- 必要な列がそろっているかを確かめてから `data/bundles/20261102/` に入れ、今のデータに切り替えます（古いデータは5つまで残す）
- サーバが起動中なら、管理画面の「データ」で「読み込み直す」を押すと、止めずに切り替わります
- 前のデータに戻す: `./run.sh data use <名前>`（または管理画面で選んで切り替え）
- 参加者の記録（評価・好み・検索の履歴）は videoId で残るので、データを差し替えても消えません

## 記録の書き出しと集計
管理画面の「書き出し」から ratings・events・queries・prefs などを CSV で保存できます。
```bash
./run.sh ratings ratings.csv
```
`logs/study.sqlite` は実験の前後にコピーしてバックアップしてください。

## デモ版（ポスター発表）
```bash
./run.sh demo demo             # demo/ に index.html ほか（サーバ不要。GitHub Pages などに置ける）
./run.sh demo demo_pc --no-play --include-new   # 会場のノートPC用（再生しない。新しく解析した曲も推薦の対象）
```
- `demo/m.html` はスマホ・タブレット用の簡易版です（曲から探す・印象で探す。再生は YouTube で開く）。ポスターの QR コードはこちらに向けます
- `--mobile-note '<p>予稿: <a href="...">...</a></p>'` で、スマホ版の説明に一文を足せます
デモ版には歌詞・コメント・正解の分布・API キー・記録は入りません。公開する前に共著者と確認してください。

## 入れていないもの
実験のスクリプト（特徴抽出・予測）、歌詞、コメント本文、特徴量、API キー。予測し直すときは実験の環境（experiments/）で行います。
その場の検索と解析（--live）は実験の環境が必要なので、この配布版では既定で使いません（.env の RUN_NEW などを設定すれば使えます）。
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(HERE, "..", "..", "emomap_app"))
    ap.add_argument("--data", help="同梱するデータ（predict_new.py の new_out フォルダ）")
    ap.add_argument("--name", help="同梱するデータの名前")
    ap.add_argument("--no-zip", action="store_true")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    if os.path.exists(out):
        for x in os.listdir(out):   # data/ と logs/ と .env は残して作り直す
            if x not in ("data", "logs", ".env", ".venv"):
                p = os.path.join(out, x)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for d in ("web", "tools", "data/bundles", "logs"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    for f in APP:
        shutil.copy(os.path.join(HERE, f), out)
    for f in WEBF:
        shutil.copy(os.path.join(HERE, f), os.path.join(out, "web"))
    for f in TOOLS:
        shutil.copy(os.path.join(HERE, f), os.path.join(out, "tools"))
    try:
        import plotly
        p = os.path.join(os.path.dirname(plotly.__file__), "package_data", "plotly.min.js")
        shutil.copy(p, os.path.join(out, "web"))
    except (ImportError, FileNotFoundError):
        print("注意: plotly.min.js を同梱できませんでした（pip install plotly してから作り直すと、オフラインでも地図が出ます）")
    for name, text, mode in (("run.sh", RUN_SH, 0o755), (".env.example", ENV_EX, 0o644), ("requirements.txt", REQ, 0o644),
                             ("README.md", README, 0o644)):
        p = os.path.join(out, name)
        open(p, "w", encoding="utf-8").write(text)
        os.chmod(p, mode)
    open(os.path.join(out, "logs", ".keep"), "w").close()
    open(os.path.join(out, ".gitignore"), "w").write(".env\n.venv/\nlogs/*.sqlite*\n__pycache__/\ndemo/\n")
    if a.data:
        args = [sys.executable, os.path.join(out, "tools", "install_data.py"), "install", a.data, "--force"]
        if a.name:
            args += ["--name", a.name]
        subprocess.run(args, check=True)
    if not a.no_zip:
        # .venv・logs の記録・.env は zip に入れない
        import zipfile
        zp = out + ".zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
            for dp, dns, fns in os.walk(out):
                rel = os.path.relpath(dp, os.path.dirname(out))
                dns[:] = [d for d in dns if d not in (".venv", "__pycache__", "demo")]
                for fn in fns:
                    if fn == ".env" or fn.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm")):
                        continue
                    full = os.path.join(dp, fn)
                    info = zipfile.ZipInfo.from_file(full, os.path.join(rel, fn))
                    with open(full, "rb") as fh:
                        zf.writestr(info, fh.read(), zipfile.ZIP_DEFLATED)
        print(f"-> {zp}（{os.path.getsize(zp) / 1e6:.1f} MB）")
    print(f"-> {out}/")


if __name__ == "__main__":
    main()
