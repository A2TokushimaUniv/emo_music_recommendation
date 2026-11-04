"""
ポスター発表のデモ用に、サーバのいらない軽量版（静的なファイル一式）を書き出す。

    python export_demo.py --db ../new_videos/new_out/rec_db_with_new.csv --out demo
    → demo/index.html をブラウザで開くと動く（ノートPCの予備）。demo/ フォルダをそのまま静的サイトとして公開できる
      （GitHub Pages・Netlify・Cloudflare Pages など。公開手順は README の「デモ版」）

中身:
    index.html     プロトタイプと同じ画面（評価・ログイン・検索なし）。会場のノートPC用
    m.html         スマホ・タブレット用の簡易版（曲から探す・印象で探す。再生は YouTube アプリで開く）
    data.js        動画ごとの表示用の情報、予測分布（選んだ組合せ）、multi_rel のベクトル（正規化済み）、地図の座標、クラスタ
    demo_api.js    サーバの代わりに、ブラウザの中で推薦・理由・クラスタを計算する
    plotly.min.js  地図の描画（pip の plotly パッケージにあれば同梱。なければ CDN から読む）
含めないもの: 歌詞の本文、コメント、コメントの感情分布（正解）、API キー、評価の記録。
"""
import argparse
import json
import os
import shutil

import numpy as np
import pandas as pd

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # 配布版（tools/ から app の部品を読む）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import EMOTIONS, JA, METHOD_JA, Engine
from impression import EMO_DICT, EXAMPLES, INTENS, SURF

HERE = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(HERE) if os.path.basename(HERE) == "tools" else HERE
WEB = os.path.join(_root, "web") if os.path.isdir(os.path.join(_root, "web")) else _root


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=None, help="省略すると data/CURRENT のデータ（配布版）")
    ap.add_argument("--out", default="demo")
    ap.add_argument("--methods", default="multi_rel,best_adm", help="デモで選べる手法（random は常に追加）")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--clusters", type=int, default=0)
    ap.add_argument("--title", default="感情マップ推薦（デモ）")
    ap.add_argument("--with-words", action="store_true",
                    help="クラスタごとに集計した歌詞の言葉（ワードクラウド）も入れる（既定は入れない。公開してよいか確認してから）")
    ap.add_argument("--no-desc", action="store_true", help="映像の説明（Gemini の要約）を入れない")
    ap.add_argument("--note", default="", help="画面の右側に最初に表示する説明（HTML 可）")
    ap.add_argument("--include-new", action="store_true",
                    help="新しく解析した曲（シティポップ・ボカロ・平成・洋楽など）も推薦の対象にする（PC版。スマホ版は種類を選べる）")
    ap.add_argument("--no-play", action="store_true",
                    help="PC版で再生とYouTubeへのリンクを出さない（会場のノートPCなど、ネットにつながない展示用）")
    ap.add_argument("--mobile-note", default="", help="スマホ版の「このデモ」に足す説明（HTML 可。予稿へのリンクなど）")
    a = ap.parse_args()
    if not a.db:
        cur = os.path.join(_root, "data", "CURRENT")
        if os.path.exists(cur):
            a.db = os.path.join(_root, "data", "bundles", open(cur, encoding="utf-8").read().strip(), "rec_db_with_new.csv")
    if not a.db or not os.path.exists(a.db):
        raise SystemExit("--db を指定してください")
    os.makedirs(a.out, exist_ok=True)

    d = os.path.dirname(os.path.abspath(a.db))
    coords = pd.read_csv(os.path.join(d, "emotion_coords.csv")) if os.path.exists(os.path.join(d, "emotion_coords.csv")) else None
    load = pd.read_csv(os.path.join(d, "pca_loadings.csv"), index_col=0) if os.path.exists(os.path.join(d, "pca_loadings.csv")) else None
    E = Engine(a.db, clusters=a.clusters, exclude="same_song", no_new_candidates=True, coords=coords, loadings=load)
    from insights import Insights
    INS = Insights(E, d)
    if not E.HAS_MULTI:
        raise SystemExit("multi_rel を作れません（rec_db にモダリティ別の予測が必要です）")
    methods = [m for m in a.methods.split(",") if m in E.methods] + ["random"]
    dist_methods = [m for m in methods if m not in ("multi_rel", "random")]
    ok = E.VALID["multi_rel"]
    idx = np.where(ok)[0]
    vids = []
    for j in idx:
        it = E.item(j)
        v = {k: it[k] for k in ("videoId", "title", "artist", "x_va", "y_va", "x_pca", "y_pca", "x_multi", "y_multi",
                                "is_new", "category", "cluster")}
        v["dominant"] = E.dominant(j)
        v["song"] = str(E.SONG[j])
        v["x"] = [round(float(x), 3) for x in E.XN[j]]
        v["p"] = {m: ([round(float(x), 3) for x in E.P[m][j]] if E.VALID[m][j] else None) for m in [E.DIST] + dist_methods}
        # 推薦の根拠（詳しく）用: 次元ごとの z（平均からの強さ）、メタデータ、映像の説明
        z = np.where(E.DIMW > 0, E.XM[j] / np.where(E.DIMW > 0, E.DIMW, 1), 0.0)
        v["z"] = [round(float(x), 1) for x in z]
        v["m"] = {k: (None if np.isnan(INS.M.at[j, k]) else round(float(INS.M.at[j, k]), 2))
                  for k in ("upload_year", "release_year", "tempo", "energy", "valence")}
        if not a.no_desc and INS.desc[j]:
            v["desc"] = INS.desc[j][:100]
        vids.append(v)
    C, L = E.map_marks()
    cfg = {"study": False, "demo": True, "methods": methods, "main": "multi_rel", "k": a.k, "emotions": EMOTIONS, "ja": JA,
           "has_true": False, "coords": C, "loadings": L, "has_multi": True, "show_why": True, "clusters": E.CL_NAMES,
           "weights": E.WEIGHTS, "method_ja": METHOD_JA, "live": False, "user": None, "dist": E.DIST,
           "new_categories": sorted({v["category"] for v in vids if v["is_new"]}),
           "dims": [[E.mod_ja(m), e] for m, e in E.DIMS], "dims_raw": [[m, e] for m, e in E.DIMS], "title": a.title, "note": a.note,
           # 印象で探す（辞書だけで、ブラウザの中で計算する）
           "impression": True, "impression_examples": EXAMPLES,
           "imp_dict": EMO_DICT, "imp_surf": SURF, "imp_intens": INTENS,
           "dimw": [round(float(x), 3) for x in E.DIMW], "cluster_view": True,
           "new_candidates": a.include_new, "no_play": a.no_play, "mobile_note": a.mobile_note}
    cl = INS.clusters()
    if not a.with_words:   # 歌詞の言葉は既定で入れない
        cl = {**cl, "has_words": False, "clusters": [{**c, "words": [], "words_freq": []} for c in cl["clusters"]]}
    cfg["clusters_data"] = cl
    with open(os.path.join(a.out, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.DEMO_DATA=" + json.dumps({"config": cfg, "videos": vids}, ensure_ascii=False, separators=(",", ":")) + ";\n")
    shutil.copy(os.path.join(WEB, "demo_api.js"), os.path.join(a.out, "demo_api.js"))
    plotly_src = "https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.35.2/plotly.min.js"
    if os.path.exists(os.path.join(WEB, "plotly.min.js")):
        shutil.copy(os.path.join(WEB, "plotly.min.js"), os.path.join(a.out, "plotly.min.js"))
        plotly_src = "plotly.min.js"
    else:
        try:
            import plotly
            p = os.path.join(os.path.dirname(plotly.__file__), "package_data", "plotly.min.js")
            if os.path.exists(p):
                shutil.copy(p, os.path.join(a.out, "plotly.min.js"))
                plotly_src = "plotly.min.js"
        except ImportError:
            pass
    html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    html = html.replace('<script src="/plotly.min.js"></script>',
                        f'<script src="{plotly_src}"></script>\n<script src="data.js"></script>\n<script src="demo_api.js"></script>')
    html = html.replace("<title>感情マップ推薦</title>", f"<title>{a.title}</title>")
    open(os.path.join(a.out, "index.html"), "w", encoding="utf-8").write(html)
    # スマホ・タブレット用の簡易版（QR コードからはこちらを開く）
    m = open(os.path.join(WEB, "mobile.html"), encoding="utf-8").read()
    open(os.path.join(a.out, "m.html"), "w", encoding="utf-8").write(m.replace("<title>感情マップ推薦（スマホ版）</title>",
                                                                              f"<title>{a.title}</title>"))
    size = sum(os.path.getsize(os.path.join(a.out, f)) for f in os.listdir(a.out)) / 1e6
    print(f"-> {a.out}/（動画 {len(vids)} 本、うち未知動画 {sum(v['is_new'] for v in vids)} 本 / 手法 {methods} / {size:.1f} MB）")
    print(f"   確認: {a.out}/index.html（PC版）、{a.out}/m.html（スマホ・タブレット版。QR コードはこちらへ）")


if __name__ == "__main__":
    main()
