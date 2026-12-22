#!/usr/bin/env python3
"""検索エンジン向けの静的ページを作る（毎日の価格取得のあと、secure.py pack の後に実行）。

  python3 tools/gen_pages.py

入力: data/cards.json（カード一覧）, data/pub/*.json（日ごとの中央値）, data/pub/latest.json（最新日のショップ別価格）,
      data/pub/flea_cards.json（フリマの売り切れ）
出力: card/<uid>/index.html, pack/<pack>/index.html, daily/<日付>/index.html, img/daily/<日付>.png,
      sitemap.xml, robots.txt
"""
import json, os, html, datetime, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://mugi-chart.com"
P = lambda *a: os.path.join(ROOT, *a)
E = lambda s: html.escape(str(s or ""), quote=True)


def csv(s):
    out = []
    for x in (s or "").split(","):
        try:
            out.append(float(x) if x != "" else None)
        except ValueError:
            out.append(None)
    return out


try:
    AFF = json.load(open(os.path.join(ROOT, "tools", "aff.json")))
except Exception:
    AFF = {}


def aff(url):
    """tools/aff.json に登録したアフィリエイトを付ける（index.html の AFF と同じ形式）"""
    from urllib.parse import quote, urlparse, urlencode, parse_qsl, urlunparse
    h = urlparse(url).hostname or ""
    if h.endswith("mercari.com") and AFF.get("mercari"):
        u = urlparse(url); q = dict(parse_qsl(u.query)); q[AFF["mercari"]["param"]] = AFF["mercari"]["id"]
        return urlunparse(u._replace(query=urlencode(q)))
    if re.search(r"(auctions|paypayfleamarket)\.yahoo\.co\.jp$", h) and AFF.get("yahoo"):
        return "https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=%s&pid=%s&vc_url=%s" % (AFF["yahoo"]["sid"], AFF["yahoo"]["pid"], quote(url, safe=""))
    if "cardrush" in h and AFF.get("cardrush"):
        return AFF["cardrush"] + quote(url, safe="")
    if h.endswith("snkrdunk.com") and AFF.get("snkrdunk"):
        return AFF["snkrdunk"] + quote(url, safe="")
    return url


def item_url(site, i):
    i = str(i or "")
    if site == "y": return aff("https://paypayfleamarket.yahoo.co.jp/item/" + i)
    if site == "a": return aff("https://page.auctions.yahoo.co.jp/jp/auction/" + i)
    return aff("https://jp.mercari.com/" + i)


def yen(v):
    return "—" if v is None else "¥{:,}".format(int(round(v)))


def load():
    cards = json.load(open(P("data", "cards.json")))["cards"]
    idx = sorted(json.load(open(P("data", "pub", "index.json"))))
    days = []
    for d in idx[-400:]:
        p = P("data", "pub", d + ".json")
        if os.path.exists(p):
            j = json.load(open(p))
            days.append((d, csv(j.get("md"))))
    latest = json.load(open(P("data", "pub", "latest.json"))) if os.path.exists(P("data", "pub", "latest.json")) else {}
    fc = {}
    if os.path.exists(P("data", "flea_cards.json")):  # 毎日のタスクでは復号済みの全件がある
        fc = json.load(open(P("data", "flea_cards.json")))
    elif os.path.isdir(P("data", "pub", "flea")):
        for f in os.listdir(P("data", "pub", "flea")):
            fc.update(json.load(open(P("data", "pub", "flea", f))))
    keys = json.load(open(P("tools", "masterkeys.json")))
    global CHG
    try:
        cg = json.load(open(P("data", "pub", "chg.json")))
        CHG = {"date": cg["date"], 7: csv(cg.get("c7")), 30: csv(cg.get("c30"))}
    except Exception:
        CHG = None
    return cards, days, latest, fc, keys


def series(days, ki):
    return [(d, (v[ki] if ki < len(v) else None)) for d, v in days]


CHG = None


def change(ser, n, ki=None):
    """出どころ別の変化率の中央値（chg.json）があればそれを使う"""
    if CHG and ki is not None and n in CHG and ser and CHG["date"] == ser[-1][0]:
        a = CHG[n]
        return a[ki] if ki < len(a) else None
    pts = [(d, v) for d, v in ser if v is not None]
    if len(pts) < 2:
        return None
    d1, v1 = pts[-1]
    t = (datetime.date.fromisoformat(d1) - datetime.timedelta(days=n)).isoformat()
    old = [v for d, v in pts if d <= t]
    base = old[-1] if old else (pts[0][1] if n <= 7 and len(pts) >= 2 and pts[0][0] < d1 else None)
    if not base:
        return None
    return (v1 - base) / base * 100


def spark(ser, w=640, h=180):
    pts = [(i, v) for i, (d, v) in enumerate(ser) if v is not None]
    if len(pts) < 2:
        return ""
    mn = min(v for _, v in pts); mx = max(v for _, v in pts); r = (mx - mn) or 1
    n = len(ser) - 1 or 1
    xy = [(i / n * w, h - 8 - (v - mn) / r * (h - 16)) for i, v in pts]
    d = "M" + " L".join("%.1f %.1f" % p for p in xy)
    return ('<svg viewBox="0 0 %d %d" preserveAspectRatio="none" class="sp"><path d="%s L%.1f %d L%.1f %d Z" fill="rgba(22,163,74,.14)"/>'
            '<path d="%s" fill="none" stroke="#16a34a" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>') % (w, h, d, xy[-1][0], h, xy[0][0], h, d)


CSS = """ol.steps li{margin:0 0 12px}ul.mem{columns:2;padding-left:18px;font-size:14px}ul.mem small{color:#6b7280}code{background:#f1f3f6;padding:2px 6px;border-radius:6px;font-size:13px;word-break:break-all}.lead{font-size:16px}.price small{font-size:.45em;color:#6b7280;margin-left:4px}h3{font-size:16px;margin:18px 0 4px}*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#1c1f2a;font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans JP","Yu Gothic UI",Meiryo,sans-serif;line-height:1.6}
a{color:#12804c}header{border-top:3px solid #16a34a;display:flex;align-items:center;gap:10px;padding:12px 18px;border-bottom:1px solid #e5e7ee;background:#fff}header a{display:flex;align-items:center;gap:8px;color:#1c1f2a;text-decoration:none;font-weight:900}header img{width:32px;height:32px;border-radius:8px}
main{max-width:920px;margin:0 auto;padding:16px 18px 60px}.crumb{font-size:12px;color:#6b7280}.crumb a{color:#6b7280}
.hero{display:grid;grid-template-columns:200px 1fr;gap:22px;align-items:center;margin:14px 0;padding:20px;border-radius:18px;background:#fff;border:1px solid #e5e7ee;box-shadow:0 1px 3px rgba(20,28,45,.06)}
.hero img{width:200px;height:auto;border-radius:9px}h1{font-size:24px;margin:0 0 6px;color:#12804c;line-height:1.35}.sub{color:#6b7280;font-size:13px}
.price{font-size:34px;font-weight:900;margin:10px 0 2px}.chg{font-size:13px;color:#6b7280}.up{color:#e0353f}.down{color:#1d7fc4}
.cta{display:inline-block;margin-top:12px;background:linear-gradient(135deg,#22c55e,#16a34a);color:#fff;text-decoration:none;font-weight:800;padding:10px 18px;border-radius:10px}
h2{font-size:18px;margin:26px 0 10px;padding-left:10px;border-left:4px solid #16a34a}.sp{width:100%;height:180px;display:block;background:#fff;border:1px solid #e5e7ee;border-radius:10px}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:8px 10px;border-bottom:1px solid #e5e7ee;text-align:left}td.r{text-align:right;font-weight:800;white-space:nowrap}
.rel{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}.rel a{display:flex;gap:8px;align-items:center;padding:8px;border-radius:10px;background:#fff;border:1px solid #e5e7ee;color:#1c1f2a;text-decoration:none;font-size:12px}.rel img{width:44px;border-radius:4px}.rel b{display:block;color:#b7791f}
footer{text-align:center;color:#6b7280;font-size:12px;padding:20px}
@media(max-width:640px){.hero{grid-template-columns:1fr;text-align:center}.hero img{width:180px;margin:0 auto}h1{font-size:20px}}"""


def page(title, desc, path, body, og_img=None, card="summary"):
    og = og_img or SITE + "/img/og.png"
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{SITE}{path}">
<meta property="og:type" content="article"><meta property="og:site_name" content="むぎチャート"><meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{SITE}{path}"><meta property="og:image" content="{og}">
<meta name="twitter:card" content="{card}"><meta name="twitter:site" content="@mugi_chart"><meta name="twitter:image" content="{og}">
<link rel="icon" href="/img/mugi.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/img/app-180.png"><meta name="theme-color" content="#ffffff">
<style>{CSS}</style></head><body><header><a href="/"><img src="/img/app-180.png" alt="">むぎチャート</a></header><main>{body}</main>
<footer><a href="/">むぎチャート｜ワンピースカード相場チャート</a>　<a href="/report/" onclick="this.href='/report/?page='+encodeURIComponent(location.href)">不具合を報告</a><br>当サイトはアフィリエイト広告（メルカリアンバサダー等）を利用しています。</footer></body></html>"""


def main():
    cards, days, latest, fc, keys = load()
    last = days[-1][0] if days else ""
    L = {k: csv(v) for k, v in latest.items() if isinstance(v, str) and "," in v} if latest.get("date") == last else {}
    def lv(f, ki):
        a = L.get(f); return a[ki] if a and ki < len(a) else None
    price = {}
    for c in cards:
        if c["ki"] >= 0 and days:
            v = days[-1][1]; price[c["uid"]] = v[c["ki"]] if c["ki"] < len(v) else None
        else:
            price[c["uid"]] = c.get("ysell")
    bypack = {}
    for c in cards:
        bypack.setdefault(c["pack"], []).append(c)
    urls = [("/", last)]
    os.makedirs(P("card"), exist_ok=True)
    n = 0
    for c in cards:
        ki = c["ki"]; uid = c["uid"]; pr = price.get(uid)
        ser = series(days, ki) if ki >= 0 else []
        c7 = change(ser, 7, ki) if ser else None; c30 = change(ser, 30, ki) if ser else None
        ch = lambda x: '<span class="%s">%+.1f%%</span>' % ("up" if x >= 0 else "down", x) if x is not None else "—"
        img = (SITE + "/" + c["img"].replace("img/", "img/lg/", 1)) if c.get("img") else None
        rows = []
        if ki >= 0:
            for f, lab in [("cm", "カードラッシュ 販売（状態A）"), ("ua", "カードラッシュ 販売（状態A-）"), ("ub", "カードラッシュ 販売（状態B）"),
                           ("cp", "カードラッシュ 販売（PSA10）"), ("mb", "メルカード秋葉原 買取"), ("sa", "スニーカーダンク 取引相場（状態A）"),
                           ("sp", "スニーカーダンク 取引相場（PSA10）"), ("fc", "フリマ・ヤフオク 売り切れの中央値")]:
                v = lv(f, ki)
                if v is not None:
                    rows.append("<tr><td>%s</td><td class=r>%s</td></tr>" % (lab, yen(v)))
        sold = []
        if ki >= 0 and ki < len(keys):
            e = fc.get(keys[ki]) or {}
            cut = (datetime.date.fromisoformat(last) - datetime.timedelta(days=30)).isoformat(); sid = set()
            for s, nm in (("y", "Yahoo!フリマ"), ("a", "ヤフオク（落札）"), ("m", "メルカリ")):
                for it in ((e.get(s) or [None, None, []])[2] or []):
                    d0 = it[3] if len(it) > 3 else ""
                    if it[0] in sid or (d0 and d0 < cut): continue  # 30日より前の売り切れは載せない
                    sid.add(it[0]); s2, nm2 = ("y", "Yahoo!フリマ") if s == "a" and str(it[0]).startswith("z") else (s, nm)
                    sold.append((d0, nm2, it[1], it[2] if len(it) > 2 else "", item_url(s2, it[0])))
        sold.sort(key=lambda x: x[0] or "", reverse=True)
        rel = sorted([x for x in bypack.get(c["pack"], []) if x["uid"] != uid and price.get(x["uid"])], key=lambda x: -(price.get(x["uid"]) or 0))[:8]
        setn = c["set"] or "プロモ"
        desc = "%s（%s・%s）の最新相場は%s。%sカードショップの販売価格・買取価格、スニーカーダンクの取引相場、フリマの売り切れ価格を毎日記録しています。" % (
            c["name"], c["id"], c["rar"], yen(pr), ("7日間で%+.1f%%。" % c7) if c7 is not None else "")
        title = "%s %s 相場・価格推移｜むぎチャート" % (c["name"], c["id"])
        body = f"""<div class="crumb"><a href="/">ホーム</a> &gt; <a href="/pack/{E(c['pack'])}/">{E(setn)}</a> &gt; {E(c['name'])}</div>
<section class="hero">{'<img src="%s" alt="%s" width="200" height="279">' % (E(img), E(c['name'])) if img else '<div></div>'}<div>
<h1>{E(c['name'])}</h1><div class="sub">{E(c['id'])} ・ {E(c['rar'])} ・ {E(setn)}</div>
<div class="price">{yen(pr)}</div><div class="chg">{'相場（全ショップの中央値・%s時点）' % last.replace('-', '/') if ki >= 0 else '参考価格（遊々亭）'}　7日 {ch(c7)}　30日 {ch(c30)}</div>
<a class="cta" href="/#card-{E(uid)}">チャートで詳しく見る</a></div></section>
{('<h2>相場の推移</h2>' + spark(ser)) if ser else ''}
{('<h2>ショップ別の価格（%s）</h2><table>%s</table>' % (last.replace('-', '/'), ''.join(rows))) if rows else ''}
{('<h2>売れた出品（フリマ・ヤフオク）</h2><table>%s</table>' % ''.join('<tr><td><a href="%s" target="_blank" rel="noopener nofollow sponsored">%s</a><br><small style="color:#a9a3c9">%s %s</small></td><td class=r>%s</td></tr>' % (E(u), E(t[:60] or nm), E(d), E(nm), yen(p)) for d, nm, p, t, u in sold)) if sold else ''}
{('<h2>%sの人気カード</h2><div class="rel">%s</div>' % (E(setn), ''.join('<a href="/card/%s/">%s<span>%s<b>%s</b></span></a>' % (E(x['uid']), ('<img src="/%s" alt="" loading="lazy">' % E(x['img'])) if x.get('img') else '', E(x['name']), yen(price.get(x['uid']))) for x in rel))) if rel else ''}"""
        d = P("card", uid); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w").write(page(title, desc, "/card/%s/" % uid, body, img))
        urls.append(("/card/%s/" % uid, last)); n += 1
    # 弾ごとのページ
    for pk, L2 in bypack.items():
        setn = L2[0]["set"] or "プロモ"
        L2 = sorted(L2, key=lambda x: -(price.get(x["uid"]) or 0))
        body = f"""<div class="crumb"><a href="/">ホーム</a> &gt; {E(setn)}</div><h1>{E(setn)} カード相場一覧</h1>
<p class="sub">{len(L2)}種類のカードの最新相場（全ショップの中央値・{last.replace('-', '/')}時点）を高い順に並べています。</p>
<table>{''.join('<tr><td><a href="/card/%s/">%s</a><br><small style="color:#a9a3c9">%s ・ %s</small></td><td class=r>%s</td></tr>' % (E(x['uid']), E(x['name']), E(x['id']), E(x['rar']), yen(price.get(x['uid']))) for x in L2)}</table>"""
        d = P("pack", pk); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w").write(page("%s カード相場一覧｜むぎチャート" % setn, "%sのカード%d種類の最新相場を高い順に。毎日更新。" % (setn, len(L2)), "/pack/%s/" % pk, body))
        urls.append(("/pack/%s/" % pk, last))
    # 今日のワンピカ指数（Xの投稿用）
    import importlib.util
    _sp = importlib.util.spec_from_file_location("index2", P("tools", "index2.py")); index2 = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(index2)
    ixr = index2.compute(ROOT)
    if ixr:
        json.dump(ixr, open(P("data", "pub", "ix.json"), "w"), ensure_ascii=False, separators=(",", ":"))
        ix = (ixr["dates"], ixr["vals"])
    else:
        ix = None
    if ix and len(ix[0]) >= 2:
        D, V = ix; lastv = V[-1]
        def ago(n):
            t = (datetime.date.fromisoformat(D[-1]) - datetime.timedelta(days=n)).isoformat()
            r = None
            for d, v in zip(D, V):
                if d <= t: r = v
                else: break
            return r
        def pc(n):
            o = ago(n); return None if not o else (lastv - o) / o * 100
        p1, p30 = pc(1), pc(30); p365 = pc(365) if pc(365) is not None else pc(99999)
        trend = ""
        if p30 is not None:
            flat = abs(p30) < 2
            if p365 is None: trend = "直近30日は横ばい。" if flat else ("直近30日は上昇。" if p30 > 0 else "直近30日は下落。")
            elif p365 >= 0: trend = "長期では上昇、直近30日は横ばい。" if flat else ("長期・短期ともに上昇トレンド。" if p30 > 0 else "長期では上昇、直近30日は調整局面。")
            else: trend = "長期では下落、直近30日は横ばい。" if flat else ("長期では下落、直近30日は反発の動き。" if p30 > 0 else "長期・短期ともに下落傾向。")
        ogp = make_index_image(D, V, p1, p30, p365, trend)
        fmt = lambda p: "—" if p is None else "%+.1f%%" % p
        body = "<h1>%s のワンピカ指数</h1><div class=price>¥%s</div><p class=chg>前日 %s　30日 %s　1年 %s</p><p><b>%s</b></p><p class=sub>人気・高額カード100枚の美品の相場の値動きを、1枚ずつ同じ重みで平均し、構成カードの平均価格（円）に換算した指数です（%sから毎日記録）。<a href=\"/index/about/\">計算方法と、この方法を選んだ理由</a></p>%s<a class=cta href=\"/#index\">指数チャートを見る</a>" % (
            last.replace("-", "/"), "{:,.0f}".format(lastv), fmt(p1), fmt(p30), fmt(p365), E(trend), D[0].replace("-", "/"), spark([(d, v) for d, v in zip(D[-365:], V[-365:])]))
        d = P("daily", last); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w").write(page("%s ワンピカ指数｜むぎチャート" % last.replace("-", "/"), "%sのワンピカ指数は%s円（前日%s・30日%s）。%s" % (last.replace("-", "/"), "{:,.0f}".format(lastv), fmt(p1), fmt(p30), trend), "/daily/%s/" % last, body, ogp, "summary_large_image"))
        write_x_attach(last, D, V, p1, p30, p365, trend)
        json.dump({"date": last, "url": SITE + "/daily/%s/" % last, "attach": "daily/x_attach.js", "index": {"value": round(lastv), "unit": "yen", "d1y": None if ago(1) is None else round(lastv - ago(1)), "d1p": None if p1 is None else round(p1, 2), "d1": None if p1 is None else round(p1, 1), "d30": None if p30 is None else round(p30, 1), "y1": None if p365 is None else round(p365, 1), "trend": trend}},
                  open(P("daily", "latest.json"), "w"), ensure_ascii=False)
        urls.append(("/daily/%s/" % last, last))
        write_about(ixr, cards, last, D, V)
        urls.append(("/index/about/", last))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += ["<url><loc>%s%s</loc><lastmod>%s</lastmod></url>" % (SITE, u, d) for u, d in urls]
    sm.append("</urlset>")
    open(P("sitemap.xml"), "w").write("\n".join(sm))
    open(P("robots.txt"), "w").write("User-agent: *\nAllow: /\nDisallow: /secure/\nDisallow: /tools/\nDisallow: /admin/\nSitemap: %s/sitemap.xml\n" % SITE)
    print("pages", n, "packs", len(bypack), "urls", len(urls))


def index_series(cards, days):
    """サイトの指数と同じ計算：最新日の相場上位100枚の平均（欠けた日は前の値・最初の値で補う）＋過去分（index_hist.json を換算）"""
    if not days: return None
    last = days[-1][1]; seen = {}
    for c in cards:
        k = c["ki"]
        if k >= 0 and k < len(last) and last[k] is not None and k not in seen: seen[k] = last[k]
    mem = sorted(seen, key=lambda k: -seen[k])[:100]
    if not mem: return None
    sers = []
    for k in mem:
        a = [v[k] if k < len(v) else None for _, v in days]; lv = None
        for i in range(len(a)):
            if a[i] is None: a[i] = lv
            else: lv = a[i]
        f = next((x for x in a if x is not None), 0)
        sers.append([x if x is not None else f for x in a])
    D = [d for d, _ in days]; V = [sum(s[i] or 0 for s in sers) / len(mem) for i in range(len(D))]
    try:
        h = json.load(open(P("data", "index_hist.json"))); hm = dict(zip(h["dates"], h["vals"]))
        rs = sorted(V[i] / hm[d] for i, d in enumerate(D) if hm.get(d) and V[i])
        r = rs[len(rs) // 2] if rs else 1
        old = [(d, v * r) for d, v in zip(h["dates"], h["vals"]) if d < D[0]]
        D = [d for d, _ in old] + D; V = [v for _, v in old] + V
    except Exception:
        pass
    return D, V


X_ATTACH_JS = r"""(async()=>{const P=__DATA__;
const W=1200,H=675,c=document.createElement('canvas');c.width=W;c.height=H;const g=c.getContext('2d');
const F='"Hiragino Sans","Hiragino Kaku Gothic ProN","Yu Gothic UI","Yu Gothic","Meiryo","Noto Sans JP",sans-serif',G='#15803d';
g.fillStyle='#fbfcf8';g.fillRect(0,0,W,H);
const v=P.vals,n=v.length,x0=28,x1=W-104,y0=64,y1=H-54;
// ボリンジャーバンド(20,2)
const N=20,mid=[],up=[],dn=[];for(let i=0;i<n;i++){if(i<N-1){mid.push(null);up.push(null);dn.push(null);continue}let s=0;for(let k=i-N+1;k<=i;k++)s+=v[k];const m=s/N;let q=0;for(let k=i-N+1;k<=i;k++)q+=(v[k]-m)**2;const sd=Math.sqrt(q/N);mid.push(m);up.push(m+2*sd);dn.push(m-2*sd)}
let lo=Math.min(...v,...dn.filter(x=>x!=null)),hi=Math.max(...v,...up.filter(x=>x!=null));const pd=(hi-lo)*.06;lo=Math.max(0,lo-pd);hi+=pd;
const st=(()=>{const r=(hi-lo)/5,p=Math.pow(10,Math.floor(Math.log10(r))),m=r/p;return (m<1.5?1:m<3?2:m<7?5:10)*p})();
const X=i=>x0+(x1-x0)*i/Math.max(1,n-1),Y=a=>y1-(y1-y0)*(a-lo)/(hi-lo);
g.font='16px '+F;g.textBaseline='middle';g.textAlign='left';
for(let t=Math.ceil(lo/st)*st;t<=hi;t+=st){const y=Y(t);g.strokeStyle='#e9ece4';g.lineWidth=1;g.beginPath();g.moveTo(x0,y);g.lineTo(x1,y);g.stroke();g.fillStyle='#7c8577';g.fillText(t.toLocaleString('ja-JP'),x1+12,y)}
g.textAlign='center';g.textBaseline='top';for(const [i,l] of P.ticks){const x=X(i);g.strokeStyle='#eef1ea';g.beginPath();g.moveTo(x,y0);g.lineTo(x,y1);g.stroke();g.fillStyle='#7c8577';g.font=(l.includes('年')?'bold ':'')+'16px '+F;g.fillText(l,x,y1+12)}
g.strokeStyle='#cfd5c8';g.beginPath();g.moveTo(x0,y1);g.lineTo(x1,y1);g.stroke();
const seg=(arr,move)=>{let s=false;arr.forEach((a,i)=>{if(a==null){s=false;return}if(!s){g.moveTo(X(i),Y(a));s=true}else g.lineTo(X(i),Y(a))})};
g.beginPath();let f=up.findIndex(x=>x!=null);if(f>=0){g.moveTo(X(f),Y(up[f]));for(let i=f+1;i<n;i++)g.lineTo(X(i),Y(up[i]));for(let i=n-1;i>=f;i--)g.lineTo(X(i),Y(dn[i]));g.closePath();g.fillStyle='rgba(22,163,74,.10)';g.fill()}
g.lineWidth=1.2;g.strokeStyle='rgba(22,163,74,.45)';g.beginPath();seg(up);g.stroke();g.beginPath();seg(dn);g.stroke();
g.setLineDash([6,5]);g.strokeStyle='rgba(22,163,74,.55)';g.beginPath();seg(mid);g.stroke();g.setLineDash([]);
g.lineWidth=3;g.lineJoin='round';g.strokeStyle=G;g.beginPath();v.forEach((a,i)=>i?g.lineTo(X(i),Y(a)):g.moveTo(X(i),Y(a)));g.stroke();
const ex=X(n-1),ey=Y(v[n-1]);g.beginPath();g.arc(ex,ey,6,0,7);g.fillStyle=G;g.fill();g.lineWidth=2.5;g.strokeStyle='#fff';g.stroke();
// 最新値ラベル
g.font='bold 16px '+F;const lt='¥'+Math.round(v[n-1]).toLocaleString('ja-JP'),lw=g.measureText(lt).width+16;g.fillStyle=G;g.beginPath();g.roundRect?g.roundRect(x1+4,ey-14,Math.max(lw,80),28,6):g.rect(x1+4,ey-14,Math.max(lw,80),28);g.fill();g.fillStyle='#fff';g.textAlign='left';g.textBaseline='middle';g.fillText(lt,x1+12,ey);
// 凡例
const chip=(x,txt,draw)=>{g.font='15px '+F;const w=g.measureText(txt).width+44;g.fillStyle='#fff';g.strokeStyle='#dfe4d9';g.lineWidth=1;g.beginPath();g.roundRect?g.roundRect(x,18,w,30,7):g.rect(x,18,w,30);g.fill();g.stroke();draw(x+10,33);g.fillStyle='#4b5447';g.textAlign='left';g.textBaseline='middle';g.fillText(txt,x+34,33);return x+w+8};
let lx=28;lx=chip(lx,'ワンピカ指数（美品）',(x,y)=>{g.strokeStyle=G;g.lineWidth=3;g.beginPath();g.moveTo(x,y);g.lineTo(x+16,y);g.stroke()});
lx=chip(lx,'ボリンジャー(20,2)',(x,y)=>{g.fillStyle='rgba(22,163,74,.18)';g.fillRect(x,y-7,16,14);g.strokeStyle='rgba(22,163,74,.6)';g.strokeRect(x,y-7,16,14)});
// 透かし
try{const im=new Image();im.src=P.icon;await im.decode();g.globalAlpha=.9;g.drawImage(im,W-250,16,32,32);g.globalAlpha=1}catch(e){}
g.fillStyle='#15803d';g.font='bold 18px '+F;g.textAlign='left';g.textBaseline='middle';g.fillText('むぎチャート',W-210,26);g.fillStyle='#7c8577';g.font='13px '+F;g.fillText('mugi-chart.com',W-210,44);
const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',0.92));
const fl=new File([blob],'onepika-index-'+P.date+'.jpg',{type:'image/jpeg',lastModified:Date.now()});
// ホーム画面の投稿欄に、本文と画像を「貼り付け」で入れる（キー入力やファイル選択より確実）
// 旧UI（data-testid）と 2026/12 の新UI（textarea aria-label="いまどうしてる?"）の両方に対応
const XC=window.__xc={
 ta:()=>document.querySelector('[data-testid=tweetTextarea_0]')||document.querySelector('main textarea[aria-label="いまどうしてる?"]')||document.querySelector('main textarea'),
 txt:()=>{const t=XC.ta();return !t?'':(t.tagName==='TEXTAREA'?t.value:t.innerText)},
 btn:()=>{const o=document.querySelector('[data-testid=tweetButtonInline]');if(o)return o;const t=XC.ta();let r=t;while(r&&r!==document.body){const b=[...r.querySelectorAll('button')].find(b=>b.innerText.trim()==='ポスト');if(b)return b;r=r.parentElement}return null},
 root:()=>{const t=XC.ta(),b=XC.btn();let r=t;while(r&&b&&!r.contains(b))r=r.parentElement;return r||document},
 imgs:()=>{const o=document.querySelectorAll('[data-testid=attachments] img').length;if(o)return o;return [...XC.root().querySelectorAll('img,video')].filter(e=>/^(blob:|data:)/.test(e.src||'')||/ton\.twimg\.com|pbs\.twimg\.com\/media/.test(e.src||'')).length},
 state:()=>({text:XC.txt(),images:XC.imgs(),button:!!XC.btn(),disabled:XC.btn()?(XC.btn().disabled||XC.btn().getAttribute('aria-disabled')==='true'):null}),
 post:()=>{const b=XC.btn();if(!b)return 'NO button';if(b.disabled||b.getAttribute('aria-disabled')==='true')return 'button disabled';b.click();return 'clicked'}};
const ta=XC.ta();if(!ta)return 'NO textarea';ta.focus();
if(P.text&&XC.txt().trim().length<5){
 if(ta.tagName==='TEXTAREA'){let ok=false;try{ok=document.execCommand('insertText',false,P.text)}catch(e){}
  if(!ok||XC.txt().trim().length<5){const s=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;s.call(ta,P.text);ta.dispatchEvent(new Event('input',{bubbles:true}))}}
 else{const d1=new DataTransfer();d1.setData('text/plain',P.text);ta.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d1,bubbles:true,cancelable:true}))}
 await new Promise(r=>setTimeout(r,800))}
const d2=new DataTransfer();d2.items.add(fl);ta.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d2,bubbles:true,cancelable:true}));
for(let i=0;i<10&&!XC.imgs();i++)await new Promise(r=>setTimeout(r,1000));
await new Promise(r=>setTimeout(r,1500));
return 'attached jpg '+blob.size+' bytes / images '+XC.imgs()+' / text '+XC.txt().trim().length+' chars'})()"""


def write_x_attach(last, D, V, p1, p30, p365, trend):
    """Xの投稿にチャート画像（JPG）を添付するためのスクリプト。毎朝の実行でx.comの投稿画面に貼り付けて実行する"""
    import base64, io
    icon = ""
    try:
        from PIL import Image
        im = Image.open(P("img", "app-180.png")).convert("RGBA").resize((64, 64)); b = io.BytesIO(); im.save(b, "PNG", optimize=True)
        icon = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    except Exception:
        pass
    pts = list(zip(D, V))[-365:]
    dt = datetime.date.fromisoformat(last)
    r1 = lambda p: None if p is None else round(p, 1)
    ticks = []
    for i, (d, _) in enumerate(pts):
        if i > 0 and d[8:] == "01" or (i == 0 and False):
            m = int(d[5:7]); ticks.append([i, "%s年%d月" % (d[:4], m) if m == 1 else "%d月" % m])
    d1y = None if len(V) < 2 else V[-1] - V[-2]
    d1p = None if len(V) < 2 or not V[-2] else (V[-1] - V[-2]) / V[-2] * 100
    lines = ["【ワンピカ指数（美品）】", "✅日付　：%s" % last.replace("-", "/"), "✅指数　：{:,.0f}円".format(V[-1])]
    if d1y is not None:
        lines.append("✅前日比：{:+,.0f}円({:+.2f}%)".format(d1y, d1p))
    lines += ["", "➡️%s/daily/%s/" % (SITE, last), "#ワンピカ #ワンピースカード"]
    data = {"date": last, "value": round(V[-1]), "vals": [round(v, 2) for _, v in pts], "ticks": ticks, "icon": icon, "text": "\n".join(lines)}
    open(P("daily", "x_attach.js"), "w").write(X_ATTACH_JS.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))))


def write_about(ixr, cards, last, D, V):
    """ワンピカ指数の計算方法と、この方法を選んだ理由のページ（/index/about/）"""
    byk = {}
    keys = json.load(open(P("tools", "masterkeys.json")))
    for c in cards:
        if c["ki"] >= 0 and c["ki"] < len(keys) and keys[c["ki"]] not in byk: byk[keys[c["ki"]]] = c
    mem = [byk[k] for k in (ixr.get("members") or []) if k in byk]
    start = D[0].replace("-", "/")
    yi = ixr.get("yen") or {}
    yen_avg = "{:,}".format(yi.get("avg", 0)); yen_date = (yi.get("date") or "").replace("-", "/")
    li = "".join('<li><a href="/card/%s/">%s</a> <small>%s</small></li>' % (E(c["uid"]), E(c["name"]), E(c["id"])) for c in mem)
    body = f"""<div class="crumb"><a href="/">ホーム</a> &gt; <a href="/#index">ワンピカ指数</a> &gt; 計算方法</div>
<h1>ワンピカ指数の計算方法</h1>
<p class="lead">ワンピカ指数は、<b>人気・高額カード100枚の「美品の相場」の値動きを、1枚ずつ同じ重みで平均し、構成カードの平均価格（円）に換算した指数</b>です。{start}から毎日更新しています。最新値は <b>{"{:,.0f}".format(V[-1])}円</b>（{last.replace("-", "/")}）です。</p>
{spark([(d, v) for d, v in zip(D[-365:], V[-365:])])}
<h2>計算の手順</h2>
<ol class="steps">
<li><b>カードごとの「美品の相場」を決める</b><br>カードショップの販売価格、スニーカーダンクの取引相場、買取価格に加え、メルカリ・Yahoo!フリマ・ヤフオクで<b>実際に売れた価格</b>を毎日集めます。直近30日に売れた記録が3件以上あるカードは売れた価格の中央値、それ以外はショップなど複数の価格の中央値を、そのカードの相場とします。2026/11/11より前は、スニーカーダンクの状態Aの取引価格を、カードごとに毎日の相場と重なる期間の比率で水準をそろえて使っています。</li>
<li><b>構成カードを選ぶ（毎月1日に見直し）</b><br>直近30日以内に価格の記録があるカードのうち、相場の高い順に100枚を選びます。選んだカードは翌月1日まで入れ替えません。</li>
<li><b>同じ重みで値動きを平均する</b><br>選んだ日の価格を基準に、各カードが「基準日の何倍になったか」を計算し、その平均を指数にします。<br><code>指数(t) ＝ 指数(基準日) × 1/T × Σ［カードの価格(t) ÷ カードの価格(基準日)］</code><br>T はその日に価格があるカードの枚数です。</li>
<li><b>見直しの日は前日の値につなぐ</b><br>構成カードを入れ替えた日も、指数は前日の値から続けます（連鎖方式）。入れ替えによって指数が飛ぶことはありません。</li>
<li><b>欠けた日・異常値の扱い</b><br>取引の無い日は直前の価格を引き継ぎます（60日まで）。1枚の値動きは基準日の0.2倍〜5倍の範囲に収め、誤った1件の価格で指数が大きく動かないようにしています。相場の計算元を切り替えた日（2026/11/11・2026/12/03）は、その日の値動きを0としてつなぎ直しています。</li>
<li><b>円に換算する</b><br>上の方法で出した値動きの指数を、直近の見直し日（毎月1日）に、その日の構成カード100枚の平均価格（{yen_avg}円・{yen_date}）と同じになるように換算し、過去の値にも同じ倍率をかけています。そのため値動きの%は換算前と同じで、今日の値は「人気・高額カード100枚の平均価格」の目安になります。毎月の見直しの日に倍率を更新するため、過去の金額がわずかに変わることがあります。</li>
<li><b>2024/02/24より前（2023/05〜）</b><br>この期間は取引履歴のあるカードが少ないため、取引のあるカードが10枚以上そろう日から同じ方法で計算し、2024/02/24の値につながるように換算しています。構成カードが少ない分、値動きは大きめに出ます。</li>
</ol>
<h2>この計算方法を選んだ理由</h2>
<h3>1. 高額カード1枚に振り回されない</h3>
<p>価格をそのまま平均すると、値段の高いカードほど指数への影響が大きくなります。たとえば100枚のうち99枚が1万円、1枚が100万円なら、単純平均は19,900円。100万円のカードが20%下がるだけで単純平均は約10%下がりますが、残り99枚は1円も動いていません。<br>ワンピカ指数は各カードの<b>値動き（%）</b>を同じ重みで平均するので、この場合の下落は約0.2%です。「人気カード全体が平均でどれだけ動いたか」をそのまま表します。</p>
<h3>2. 「今高いカード」を後から過去に当てはめない</h3>
<p>毎日その時点の上位カードで過去までさかのぼって計算し直すと、今値上がりしているカードの過去の安値が混ざり、過去の上昇が実際より大きく見えます（生存者バイアス）。ワンピカ指数は、その月の初めに選んだカードで計算し、過去の値は書き換えません。</p>
<h3>3. 実際の取引に近い「美品の相場」で計算する</h3>
<p>取引の大半は鑑定していない美品です。出品されているだけの価格ではなく、<b>実際に売れた価格</b>を含む複数の情報源の中央値を使うので、強気な出品価格や1件だけの外れ値に左右されにくくなっています。</p>
<h3>4. 新しい人気カードもきちんと入る</h3>
<p>毎月構成カードを見直すので、新弾の高額カードもその月から指数に入ります。一方で月の途中では入れ替えないので、日々の値動きは同じカード同士で比べられます。</p>
<h3>5. 株価指数と同じ考え方</h3>
<p>基準日比の平均を連鎖でつなぐ方法は、株式の「等ウェイト指数」などで広く使われている考え方です。数字が大きいカードほど重いのではなく、1枚1枚の値動きを公平に扱います。</p>
<h2>ほかの計算方法との違い</h2>
<table><tr><th>方法</th><th>特徴</th><th>弱点</th></tr>
<tr><td>高額上位の単純平均（旧ワンピカ指数）</td><td>計算が分かりやすく、円で表せる</td><td>数枚の高額カードで指数が決まる／毎日構成が変わり過去が書き換わる</td></tr>
<tr><td>全カードの平均価格</td><td>対象が広い</td><td>安いカードが大量に入り、市場の動きが見えにくい</td></tr>
<tr><td><b>等ウェイト・連鎖（現在のワンピカ指数）</b></td><td>1枚ずつの値動きを公平に反映／過去が書き換わらない</td><td>計算の手順が少し複雑</td></tr></table>
<h2>注意</h2>
<p class="sub">指数の金額は構成カードの平均価格の目安で、特定のカードの価格ではありません。各サイトの価格は取得時点のもので、誤りや遅れを含むことがあります。投資・売買の判断はご自身の責任でお願いします。</p>
<h2>現在の構成カード（{len(mem)}枚・{(ixr.get("rebalanced") or "").replace("-", "/")}選定）</h2>
<ul class="mem">{li}</ul>
<h2>更新履歴</h2>
<p class="sub">2026/12/09　計算方法を変更しました（旧：販売価格が高い上位100枚の単純平均・円表示 → 新：美品・等ウェイト・連鎖方式・pt表示）。過去の値も新しい方法で計算し直しています。<br>2026/12/13　表示をptから円に変更しました（構成カード100枚の平均価格に換算。値動きの%は変わりません）。</p>
<a class="cta" href="/#index">指数チャートを見る</a>"""
    d = P("index", "about"); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "index.html"), "w").write(page("ワンピカ指数の計算方法｜むぎチャート",
        "ワンピカ指数（美品・等ウェイト）の計算方法と、この方法を選んだ理由。人気・高額カード100枚の値動きを同じ重みで平均し、毎月構成を見直す連鎖方式の指数です。",
        "/index/about/", body))


def make_index_image(D, V, p1, p30, p365, trend):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    fb = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"; fr = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not (os.path.exists(fb) and os.path.exists(fr)):
        return None
    F = lambda p, s: ImageFont.truetype(p, s, index=0)
    W, H = 1200, 675; G = (22, 163, 74)
    im = Image.new("RGB", (W, H), "#ffffff"); g = ImageDraw.Draw(im)
    g.rectangle([0, 0, W, 8], fill=G)
    try:
        dog = Image.open(P("img", "app-180.png")).convert("RGBA").resize((60, 60)); im.paste(dog, (48, 36), dog)
    except Exception:
        pass
    last = D[-1]; dt = datetime.date.fromisoformat(last)
    g.text((122, 36), "むぎチャート", font=F(fr, 24), fill="#16a34a")
    g.text((122, 62), "%d/%d のワンピカ指数" % (dt.month, dt.day), font=F(fb, 38), fill="#1c1f2a")
    vt = "¥{:,.0f}".format(V[-1]); g.text((48, 128), vt, font=F(fb, 84), fill="#1c1f2a")
    cx = 48
    for lab, p in (("前日", p1), ("30日", p30), ("1年", p365)):
        g.text((cx, 238), lab, font=F(fr, 22), fill="#6b7280")
        col = "#6b7280" if p is None else ("#e0353f" if p > 0 else "#1d7fc4" if p < 0 else "#6b7280")
        g.text((cx, 264), "—" if p is None else "%+.1f%%" % p, font=F(fb, 34), fill=col)
        cx += 190
    if trend:
        g.text((W - 48, 150), trend, font=F(fb, 30), fill="#1c1f2a", anchor="ra")
        g.text((W - 48, 196), "人気・高額100枚の値動き（美品）", font=F(fr, 20), fill="#6b7280", anchor="ra")
    # 直近1年の推移
    pts = list(zip(D, V))[-365:]
    x0, y0, x1, y1 = 48, 330, W - 48, H - 70
    vs = [v for _, v in pts]; lo, hi = min(vs), max(vs)
    if hi == lo: hi = lo + 1
    pad = (hi - lo) * .08; lo -= pad; hi += pad
    n = len(pts)
    xy = [(x0 + (x1 - x0) * i / max(1, n - 1), y1 - (y1 - y0) * (v - lo) / (hi - lo)) for i, (_, v) in enumerate(pts)]
    for k in range(4):
        yy = y0 + (y1 - y0) * k / 3; g.line([(x0, yy), (x1, yy)], fill="#eef0f4", width=1)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); go = ImageDraw.Draw(ov)
    go.polygon(xy + [(x1, y1), (x0, y1)], fill=G + (38,))
    im.paste(ov, (0, 0), ov); g = ImageDraw.Draw(im)
    g.line(xy, fill=G, width=4, joint="curve")
    ex, ey = xy[-1]; g.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], fill=G, outline="#ffffff", width=3)
    g.text((x0, y1 + 12), pts[0][0].replace("-", "/"), font=F(fr, 18), fill="#9ca3af")
    g.text((x1, y1 + 12), pts[-1][0].replace("-", "/"), font=F(fr, 18), fill="#9ca3af", anchor="ra")
    g.text((W // 2, H - 26), "mugi-chart.com", font=F(fr, 22), fill="#16a34a", anchor="mm")
    os.makedirs(P("img", "daily"), exist_ok=True)
    fp = P("img", "daily", "ix-" + last + ".png")
    im.save(fp, optimize=True)
    import hashlib
    return SITE + "/img/daily/ix-%s.png?v=%s" % (last, hashlib.md5(open(fp, "rb").read()).hexdigest()[:8])


def make_rank_image(last, rank, price):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    fb = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"; fr = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not (os.path.exists(fb) and os.path.exists(fr)):
        return None
    F = lambda p, s: ImageFont.truetype(p, s, index=0)
    W, H = 1200, 675
    im = Image.new("RGB", (W, H), "#0d0b1c"); g = ImageDraw.Draw(im)
    for y in range(H):  # 縦グラデーション
        t = y / H; g.line([(0, y), (W, y)], fill=(int(36 - 20 * t), int(22 - 10 * t), int(70 - 40 * t)))
    try:
        dog = Image.open(P("img", "app-180.png")).convert("RGBA").resize((64, 64)); im.paste(dog, (48, 36), dog)
    except Exception:
        pass
    dt = datetime.date.fromisoformat(last)
    g.text((128, 38), "むぎチャート", font=F(fr, 26), fill="#ffd27a")
    g.text((128, 66), "%d/%d のワンピカ値上がりランキング" % (dt.month, dt.day), font=F(fb, 40), fill="#ffffff")
    g.text((W - 48, 52), "7日間の値上がり率", font=F(fr, 22), fill="#c9c3ea", anchor="ra")
    cw, gap, top = 196, 26, 150
    x0 = (W - (cw * 5 + gap * 4)) // 2
    for i, (c, x) in enumerate(rank):
        X = x0 + i * (cw + gap)
        g.rounded_rectangle([X, top, X + cw, top + 470], 18, fill=(255, 255, 255, 18) if False else (34, 30, 62))
        col = [(255, 214, 102), (210, 216, 228), (232, 160, 110)][i] if i < 3 else (120, 110, 170)
        g.rounded_rectangle([X + 10, top + 10, X + 52, top + 46], 10, fill=col)
        g.text((X + 31, top + 28), str(i + 1), font=F(fb, 24), fill="#1b1430", anchor="mm")
        try:
            ci = Image.open(P(c["img"])).convert("RGBA") if c.get("img") else None
            if ci:
                ih = 236; iw = int(ci.width * ih / ci.height); ci = ci.resize((iw, ih))
                im.paste(ci, (X + (cw - iw) // 2, top + 56), ci)
        except Exception:
            pass
        g.text((X + cw // 2, top + 318), "%+.1f%%" % x, font=F(fb, 38), fill="#3ddc97", anchor="ma")
        g.text((X + cw // 2, top + 368), yen(price.get(c["uid"])), font=F(fb, 26), fill="#ffffff", anchor="ma")
        nm = c["base"] if len(c["name"]) > 9 else c["name"]
        nm = nm if len(nm) <= 9 else nm[:8] + "…"
        g.text((X + cw // 2, top + 406), nm, font=F(fr, 19), fill="#e7e3ff", anchor="ma")
        g.text((X + cw // 2, top + 434), c["id"], font=F(fr, 16), fill="#a9a3c9", anchor="ma")
    g.text((W // 2, H - 30), "mugi-chart.com", font=F(fr, 22), fill="#ff9ccb", anchor="mm")
    os.makedirs(P("img", "daily"), exist_ok=True)
    fp = P("img", "daily", last + ".png")
    im.save(fp, optimize=True)
    import hashlib
    return SITE + "/img/daily/%s.png?v=%s" % (last, hashlib.md5(open(fp, "rb").read()).hexdigest()[:8])


if __name__ == "__main__":
    main()
