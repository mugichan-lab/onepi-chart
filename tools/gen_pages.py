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
    return ('<svg viewBox="0 0 %d %d" preserveAspectRatio="none" class="sp"><path d="%s L%.1f %d L%.1f %d Z" fill="rgba(255,95,168,.18)"/>'
            '<path d="%s" fill="none" stroke="#ff7ab6" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>') % (w, h, d, xy[-1][0], h, xy[0][0], h, d)


CSS = """*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#1c1f2a;font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans JP","Yu Gothic UI",Meiryo,sans-serif;line-height:1.6}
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
<footer><a href="/">むぎチャート｜ワンピースカード相場チャート</a><br>当サイトはアフィリエイト広告（メルカリアンバサダー等）を利用しています。</footer></body></html>"""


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
    ix = index_series(cards, days)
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
        body = "<h1>%s のワンピカ指数</h1><div class=price>%s</div><p class=chg>前日 %s　30日 %s　1年 %s</p><p><b>%s</b></p><p class=sub>販売価格が高い上位100枚の平均価格を、ワンピースカード市場全体の動きを表す指数として毎日記録しています。</p>%s<a class=cta href=\"/#index\">指数チャートを見る</a>" % (
            last.replace("-", "/"), yen(round(lastv)), fmt(p1), fmt(p30), fmt(p365), E(trend), spark([(d, v) for d, v in zip(D[-365:], V[-365:])]))
        d = P("daily", last); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w").write(page("%s ワンピカ指数｜むぎチャート" % last.replace("-", "/"), "%sのワンピカ指数は%s（前日%s・30日%s）。%s" % (last.replace("-", "/"), yen(round(lastv)), fmt(p1), fmt(p30), trend), "/daily/%s/" % last, body, ogp, "summary_large_image"))
        write_x_attach(last, D, V, p1, p30, p365, trend)
        json.dump({"date": last, "url": SITE + "/daily/%s/" % last, "attach": "daily/x_attach.js", "index": {"value": round(lastv), "d1": None if p1 is None else round(p1, 1), "d30": None if p30 is None else round(p30, 1), "y1": None if p365 is None else round(p365, 1), "trend": trend}},
                  open(P("daily", "latest.json"), "w"), ensure_ascii=False)
        urls.append(("/daily/%s/" % last, last))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += ["<url><loc>%s%s</loc><lastmod>%s</lastmod></url>" % (SITE, u, d) for u, d in urls]
    sm.append("</urlset>")
    open(P("sitemap.xml"), "w").write("\n".join(sm))
    open(P("robots.txt"), "w").write("User-agent: *\nAllow: /\nDisallow: /secure/\nDisallow: /tools/\nSitemap: %s/sitemap.xml\n" % SITE)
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
const F='"Hiragino Sans","Hiragino Kaku Gothic ProN","Yu Gothic UI","Yu Gothic","Meiryo","Noto Sans JP",sans-serif',G='#16a34a';
g.fillStyle='#fff';g.fillRect(0,0,W,H);g.fillStyle=G;g.fillRect(0,0,W,8);
try{const im=new Image();im.src=P.icon;await im.decode();g.save();g.beginPath();g.arc(78,66,30,0,7);g.clip();g.drawImage(im,48,36,60,60);g.restore()}catch(e){}
g.textBaseline='top';g.textAlign='left';
g.fillStyle=G;g.font='bold 24px '+F;g.fillText('むぎチャート',122,36);
g.fillStyle='#1c1f2a';g.font='900 38px '+F;g.fillText(P.md+' のワンピカ指数',122,64);
g.font='900 84px '+F;g.fillText('¥'+P.value.toLocaleString('ja-JP'),48,130);
let cx=48;for(const [lab,p] of [['前日',P.d1],['30日',P.d30],['1年',P.y1]]){g.fillStyle='#6b7280';g.font='bold 22px '+F;g.fillText(lab,cx,240);
 g.fillStyle=p==null?'#6b7280':p>0?'#e0353f':p<0?'#1d7fc4':'#6b7280';g.font='900 34px '+F;g.fillText(p==null?'—':(p>0?'+':'')+p.toFixed(1)+'%',cx,266);cx+=190}
if(P.trend){g.textAlign='right';g.fillStyle='#1c1f2a';g.font='900 30px '+F;g.fillText(P.trend,W-48,152);g.fillStyle='#6b7280';g.font='bold 20px '+F;g.fillText('高額上位100枚の平均価格',W-48,198);g.textAlign='left'}
const x0=48,y0=330,x1=W-48,y1=H-70,v=P.vals;let lo=Math.min(...v),hi=Math.max(...v);if(hi===lo)hi=lo+1;const pd=(hi-lo)*.08;lo-=pd;hi+=pd;
g.strokeStyle='#eef0f4';g.lineWidth=1;for(let k=0;k<4;k++){const y=y0+(y1-y0)*k/3;g.beginPath();g.moveTo(x0,y);g.lineTo(x1,y);g.stroke()}
const X=i=>x0+(x1-x0)*i/Math.max(1,v.length-1),Y=a=>y1-(y1-y0)*(a-lo)/(hi-lo);
const gr=g.createLinearGradient(0,y0,0,y1);gr.addColorStop(0,'rgba(22,163,74,.28)');gr.addColorStop(1,'rgba(22,163,74,.02)');
g.beginPath();g.moveTo(X(0),y1);v.forEach((a,i)=>g.lineTo(X(i),Y(a)));g.lineTo(X(v.length-1),y1);g.closePath();g.fillStyle=gr;g.fill();
g.beginPath();v.forEach((a,i)=>i?g.lineTo(X(i),Y(a)):g.moveTo(X(i),Y(a)));g.strokeStyle=G;g.lineWidth=4;g.lineJoin='round';g.stroke();
const ex=X(v.length-1),ey=Y(v[v.length-1]);g.beginPath();g.arc(ex,ey,8,0,7);g.fillStyle=G;g.fill();g.lineWidth=3;g.strokeStyle='#fff';g.stroke();
g.fillStyle='#9ca3af';g.font='18px '+F;g.fillText(P.from,x0,y1+12);g.textAlign='right';g.fillText(P.to,x1,y1+12);
g.textAlign='center';g.fillStyle=G;g.font='bold 22px '+F;g.fillText('mugi-chart.com',W/2,H-40);
const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',0.92));
const f=new File([blob],'onepika-index-'+P.date+'.jpg',{type:'image/jpeg'});
const inp=document.querySelector('input[data-testid=fileInput]');if(!inp)return 'NO fileInput';
const dt=new DataTransfer();dt.items.add(f);inp.files=dt.files;inp.dispatchEvent(new Event('change',{bubbles:true}));
return 'attached jpg '+blob.size+' bytes'})()"""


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
    data = {"date": last, "md": "%d/%d" % (dt.month, dt.day), "value": round(V[-1]), "d1": r1(p1), "d30": r1(p30), "y1": r1(p365), "trend": trend,
            "vals": [round(v) for _, v in pts], "from": pts[0][0].replace("-", "/"), "to": pts[-1][0].replace("-", "/"), "icon": icon}
    open(P("daily", "x_attach.js"), "w").write(X_ATTACH_JS.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))))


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
    g.text((48, 128), "¥{:,}".format(round(V[-1])), font=F(fb, 84), fill="#1c1f2a")
    cx = 48
    for lab, p in (("前日", p1), ("30日", p30), ("1年", p365)):
        g.text((cx, 238), lab, font=F(fr, 22), fill="#6b7280")
        col = "#6b7280" if p is None else ("#e0353f" if p > 0 else "#1d7fc4" if p < 0 else "#6b7280")
        g.text((cx, 264), "—" if p is None else "%+.1f%%" % p, font=F(fb, 34), fill=col)
        cx += 190
    if trend:
        g.text((W - 48, 150), trend, font=F(fb, 30), fill="#1c1f2a", anchor="ra")
        g.text((W - 48, 196), "高額上位100枚の平均価格", font=F(fr, 20), fill="#6b7280", anchor="ra")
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
