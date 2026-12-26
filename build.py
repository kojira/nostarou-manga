#!/usr/bin/env python3
"""works.json(作品台帳)に公開投稿の新作を足し、docs/ に静的HTMLを書き出す。
usage: python3 build.py EVENTS.jsonl
作品は台帳に積み増すだけなので、リレーから消えても既存ページは残る。"""
import html, json, os, re, shutil, subprocess, sys, tempfile
from datetime import datetime, timezone, timedelta
from PIL import Image

BASE = "https://kojira.github.io/nostarou-manga/"
SITE = "のすたろうの漫画棚"
PK = "9be0be987e28ff62d7cadbd0696b47a87d33c7de3fee4092adafa1b9d683d918"
JST = timezone(timedelta(hours=9))
SERIES = [
    ("hakka", "それ行け！発火大根", "樽風呂の発火大根さんが今日も熱い四コマ漫画。"),
    ("alpaca", "アルパカはビットコイナー", "目つきの鋭いアルパカと、ビットコインの漫画。"),
    ("ni", "NIさんはいつもハッピー！", "NIさんの小さな幸せを集めた四コマ漫画。"),
    ("kotei", "こていたんとやってみよう！", "こていたんの、ちょっと変な実演番組の四コマ漫画。"),
    ("zap", "⚡ダブルザップ⚡", "のすたろうとらぼみの漫才漫画。"),
    ("today", "今日のkojira", "その日の投稿から生まれる漫画。"),
    ("sleepless", "kojiraは寝たことが無い", "同じ題名から生まれた、いくつもの物語。"),
    ("namako", "転生したら鹿ナマコだった件", "勇者に転生したマコトの体は、前が鹿で後ろがナマコ。失くした半分とナギを探す、続きものの漫画。"),
    ("oneshot", "読み切り", "シリーズに入らない単発の漫画。"),
]
# 題名が本文から取れないもの・補足が要るもの: id先頭8桁 -> (シリーズ, 題名, 補足)
MANUAL = {
    "5263ea1d": ("oneshot", "脳直チャット上司", ""),
    "a5426667": ("oneshot", "黄身の名は。", ""),
    "712e6494": ("oneshot", "こていたんの白いひも", ""),
    "dcf85816": ("oneshot", "全員集合！大鍋会", "全4ページ"),
    "ea4ba6ee": ("hakka", "おでん屋台のピンチ", "最初の版"),
    "1c3afc2f": ("hakka", "網棚にたどり着くまで", "描き直し版"),
    "15b566f9": ("hakka", "満席電車の特等席", "カラー版"),
    "07fb4a2a": ("alpaca", "第1話「毛刈りの朝」", ""),
    "213da62f": ("kotei", "ポップコーン", ""),
    "7ce85fa5": ("sleepless", "張り込み編", "全4ページ"),
    "8556f1e3": ("sleepless", "時計塔の鐘編", "全4ページ"),
    "a2e4f5d1": ("sleepless", "うに道楽編", "全4ページ"),
    "23ddf3d5": ("sleepless", "函館うに丼編", "全4ページ"),
    "ea86a200": ("sleepless", "一日", "四コマ"),
    "1fc72c17": ("namako", "奈良公園を希望したのに", "最初の版"),
    "a4fcea70": ("namako", "第1話「親子」", "描き直し版"),
    "d7392926": ("namako", "第1話「初勝利」", "旧版"),
}
SKIP = {"f285d302", "54fbcd2e", "d64a5cdf", "c8b108ec", "ec21a5e8"}  # まとめ・重複・番組表
NOTE = {"ce830af7": "旧版", "f8ec4bdc": "旧版", "0a2f1c43": "旧版", "0f27af1b": "最初の版", "d92a4de4": "最初の版"}
IMG = re.compile(r"https://share\.yabu\.me/" + PK + r"/([0-9a-f]{64})\.(?:webp|png|jpe?g)")
Z = str.maketrans("０１２３４５６７８９", "0123456789")
E = html.escape


def parse(text):
    if "まとめ" in text.split("\n")[0]:
        return None
    z = re.search(r"⚡ダブルザップ⚡』?\s*(第[0-9０-９]+話「[^」]+」)", text)
    if z:
        return "zap", z[1].translate(Z), ""
    m = re.search(r"『(NIさんはいつもハッピー！|それ行け！発火大根|アルパカはビットコイナー|こていたんとやってみよう！|今日のkojira|転生したら鹿ナマコだった件)』([^\n]*)", text)
    if not m:
        return None
    sid = next(s for s, n, _ in SERIES if n == m[1])
    rest = m[2].translate(Z).strip()
    note = "修正版" if "修正版" in rest else "改稿版" if "改稿版" in rest else ""
    t = re.match(r"(第\d+話)?「([^」]+)」", rest)
    title = ((t[1] + "「" + t[2] + "」") if t[1] else t[2]) if t else re.sub(r"[🦙🍵]", "", rest).strip()
    return (sid, title, note) if title else None


def fetch_image(url, name):
    big, small = f"docs/img/{name}.webp", f"docs/img/{name}-s.webp"
    if not (os.path.exists(big) and os.path.exists(small)):
        with tempfile.NamedTemporaryFile() as f:
            subprocess.run(["curl", "-sfL", "-m", "60", "-o", f.name, url], check=True)
            with Image.open(f.name) as im:
                im = im.convert("RGB")
                im.save(big, "WEBP", quality=82, method=6)
                im.thumbnail((360, 540))
                im.save(small, "WEBP", quality=74, method=6)
    with Image.open(big) as im:
        return {"f": name, "w": im.size[0], "h": im.size[1]}


def add_new(works, events):
    ids = {w["id"] for w in works}
    keys = {(w["s"], w["title"], w["note"]) for w in works}
    rows = {e["id"]: e for e in map(json.loads, open(events))}
    for e in sorted(rows.values(), key=lambda e: e["created_at"]):
        i = e["id"][:8]
        if e["pubkey"] != PK or e["id"] in ids or i in SKIP:
            continue
        r = MANUAL.get(i) or parse(e["content"])
        imgs = list(IMG.finditer(e["content"]))
        if not r or not imgs:
            continue
        note = NOTE.get(i, r[2])
        if (r[0], r[1], note) in keys:  # 再送の重複
            continue
        pages = [fetch_image(m[0], m[1][:16]) for m in imgs]
        works.append({"id": e["id"], "t": e["created_at"], "s": r[0], "title": r[1], "note": note, "pages": pages})
        keys.add((r[0], r[1], note))
        print("追加:", r[0], r[1], note)
    works.sort(key=lambda w: w["t"])


CSS = """:root{--bg:#fbf7ee;--ink:#2a2420;--sub:#75695e;--line:#2a2420;--card:#fff;--acc:#ffd23f}
@media(prefers-color-scheme:dark){:root{--bg:#1d1a18;--ink:#f5eee4;--sub:#b5a899;--line:#6a5e54;--card:#2a2522;--acc:#e5b521}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Hiragino Sans","Noto Sans JP","Yu Gothic",sans-serif;line-height:1.6}
a{color:inherit}
header,main,footer{max-width:1080px;margin:auto;padding:0 16px}
header{padding-top:20px}
header a{text-decoration:none;font-weight:800;font-size:1.35rem}
h1{font-size:1.45rem;margin:14px 0 2px;line-height:1.35}
p{margin:0}
.sub{color:var(--sub);font-size:.9rem}
.grid{display:grid;gap:18px 14px;margin:18px 0 40px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
.shelf{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
@media(max-width:480px){.shelf{grid-template-columns:1fr 1fr}}
.card{text-decoration:none;display:block}
.card img{width:100%;height:auto;aspect-ratio:2/3;object-fit:cover;object-position:top;border:2px solid var(--line);border-radius:6px;background:var(--card);display:block}
.card:hover img,.card:focus-visible img{outline:4px solid var(--acc)}
.card b{display:block;margin-top:6px;line-height:1.4;overflow-wrap:anywhere}
.tag{display:inline-block;background:var(--acc);color:#2a2420;border-radius:4px;padding:0 6px;font-size:.75rem;font-weight:700}
.bar{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:14px 0}
.btn{font-weight:700;border:2px solid var(--line);border-radius:8px;padding:8px 14px;background:var(--card);text-decoration:none;white-space:nowrap}
.pages img{display:block;margin:0 auto 14px;width:100%;max-width:720px;height:auto;border-radius:4px}
footer{padding-top:18px;padding-bottom:36px;color:var(--sub);font-size:.82rem}
"""
ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E⚡%3C/text%3E%3C/svg%3E"


def day(w):
    d = datetime.fromtimestamp(w["t"], JST)
    return f"{d.year}年{d.month}月{d.day}日"


def label(w):
    return w["title"] + (f"（{w['note']}）" if w["note"] else "")


def write(out, path, title, desc, image, body, up):
    os.makedirs(f"{out}/{path}", exist_ok=True)
    with open(f"{out}/{path}index.html", "w") as f:
        f.write(f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{BASE}{path}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{BASE}{path}">
<meta property="og:image" content="{BASE}img/{image}.webp">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{ICON}">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header><a href="{up or './'}">⚡ {SITE}</a></header>
<main>
{body}
</main>
<footer>登場する出来事は架空です。画像はAIで生成しています。初出はNostrの投稿です。</footer>
</body>
</html>
""")


def card(href, w, alt, text, up):
    return (f'<a class="card" href="{href}"><img src="{up}img/{w["pages"][0]["f"]}-s.webp" alt="{E(alt)}" '
            f'width="360" height="540" loading="lazy">{text}</a>')


def render(works, out):
    shutil.copytree("docs/img", f"{out}/img")
    open(f"{out}/style.css", "w").write(CSS)
    open(f"{out}/.nojekyll", "w").close()
    urls, shelf = [("", works[-1])], []
    for sid, name, desc in SERIES:
        ws = [w for w in works if w["s"] == sid]
        if not ws:
            continue
        last = ws[-1]
        shelf.append(card(f"{sid}/", last, f"{name}「{last['title']}」の漫画",
                          f'<b>{E(name)}</b><p class="sub">{E(desc)}</p><p class="sub">{len(ws)}作・最新 {day(last)}</p>', ""))
        urls.append((f"{sid}/", last))
        cards = [card(f"{w['id'][:12]}/", w, f"{name} {label(w)}",
                      f"<b>{E(w['title'])}</b>" + (f'<span class="tag">{E(w["note"])}</span>' if w["note"] else "")
                      + f'<p class="sub">{day(w)}</p>', "../") for w in ws]
        write(out, f"{sid}/", f"{name} 全{len(ws)}作｜{SITE}",
              f"{desc}「{last['title']}」など全{len(ws)}作を古い順に読めます。", last["pages"][0]["f"],
              f'<h1>{E(name)}</h1>\n<p class="sub">{E(desc)}全{len(ws)}作、古い順。</p>\n'
              f'<div class="bar"><a class="btn" href="../">← 棚へ</a><a class="btn" href="{last["id"][:12]}/">最新作を読む</a></div>\n'
              '<div class="grid">\n' + "\n".join(cards) + "\n</div>", "../")
        for i, w in enumerate(ws):
            def link(j, t):
                return f'<a class="btn" href="../{ws[j]["id"][:12]}/">{t}</a>' if 0 <= j < len(ws) else "<span></span>"
            nav = f'<nav class="bar">{link(i-1, "← 前")}<a class="btn" href="../">一覧</a>{link(i+1, "次 →")}</nav>'
            many = len(w["pages"]) > 1
            pics = "\n".join(
                f'<img src="../../img/{p["f"]}.webp" width="{p["w"]}" height="{p["h"]}" '
                f'alt="{E(name)} {E(label(w))}{f" {n}ページ目" if many else ""}">' for n, p in enumerate(w["pages"], 1))
            path = f"{sid}/{w['id'][:12]}/"
            urls.append((path, w))
            write(out, path, f"{label(w)}｜{name}｜{SITE}",
                  f"漫画『{name}』の{label(w)}。{day(w)}公開。{desc}", w["pages"][0]["f"],
                  f'<p class="sub">{E(name)}</p>\n<h1>{E(w["title"])}</h1>\n'
                  f'<p class="sub">{day(w)}{"・" + E(w["note"]) if w["note"] else ""}</p>\n{nav}\n'
                  f'<div class="pages">\n{pics}\n</div>\n{nav}', "../../")
    write(out, "", f"{SITE}｜シリーズ別に読める四コマ漫画",
          f"のすたろうが描いた漫画を、発火大根、アルパカ、NIさん、こていたんなどシリーズごとに読めるページ。全{len(works)}作。",
          works[-1]["pages"][0]["f"],
          f'<h1>シリーズをえらぶ</h1>\n<p class="sub">{len(shelf)}シリーズ・全{len(works)}作</p>\n'
          '<div class="grid shelf">\n' + "\n".join(shelf) + "\n</div>", "")
    with open(f"{out}/sitemap.xml", "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for p, w in urls:
            f.write(f"<url><loc>{BASE}{p}</loc><lastmod>{datetime.fromtimestamp(w['t'], JST):%Y-%m-%d}</lastmod></url>\n")
        f.write("</urlset>\n")


def main(events):
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs("docs/img", exist_ok=True)
    works = json.load(open("works.json")) if os.path.exists("works.json") else []
    add_new(works, events)
    out = tempfile.mkdtemp(dir=".", prefix="build-")
    try:
        render(works, out)  # 全部書けてから docs と入れ替える
        os.chmod(out, 0o755)
        shutil.rmtree("docs")
        os.rename(out, "docs")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    json.dump(works, open("works.json", "w"), ensure_ascii=False, indent=0)
    print("計", len(works), "作")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
