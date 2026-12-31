# 有料会員向けの詳細データを暗号化して公開リポジトリに置き、無料向けの中央値データを作る
#
#   python3 tools/secure.py pack     # data/ の詳細ファイル → secure/*.bin（暗号化）＋ data/pub/（中央値のみ）
#   python3 tools/secure.py unpack   # secure/*.bin → data/ に復元（毎日の取得の最初に実行）
#
# 鍵は環境変数 MUGI_KEY（base64の32バイト）か、ファイル ~/.mugikey から読む。
# 鍵はサーバー（Supabase の app_secrets）にも置いてあり、有料会員にだけ復号して返す。
import base64, glob, gzip, json, os, statistics, sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SEC = os.path.join(ROOT, "secure")
PUB = os.path.join(DATA, "pub")
EXTRA = ["flea_items.json", "flea_cards.json", "snk_hist.json"]

def key():
    k = os.environ.get("MUGI_KEY")
    if not k:
        p = os.path.expanduser("~/.mugikey")
        if os.path.exists(p): k = open(p).read().strip()
    if not k: sys.exit("MUGI_KEY がありません")
    return base64.b64decode(k)

def enc(raw: bytes) -> bytes:
    n = os.urandom(12)
    return base64.b64encode(n + AESGCM(key()).encrypt(n, gzip.compress(raw, 9), None))

def dec(b64: bytes) -> bytes:
    b = base64.b64decode(b64)
    return gzip.decompress(AESGCM(key()).decrypt(b[:12], b[12:], None))

def csv(s):
    return [(float(x) if x not in ("", None) else None) for x in (s or "").split(",")] if s else []

def med(vals):
    v = [x for x in vals if x is not None and x > 0]
    return round(statistics.median(v)) if v else None

def flea_mix(a, o=0):
    if not a: return None
    y, yn, m, mn = a[o], a[o + 1] or 0, a[o + 2], a[o + 3] or 0
    if y is None and m is None: return None
    if y is None: return m
    if m is None: return y
    return round((y * yn + m * mn) / (yn + mn)) if (yn + mn) else round((y + m) / 2)

def pub_doc(d):
    cm, mb, sa, fc = csv(d.get("cm")), csv(d.get("mb")), csv(d.get("sa")), csv(d.get("fc"))
    n = max(len(cm), len(mb), len(sa), len(fc))
    g = lambda a, i: a[i] if i < len(a) else None
    fn = csv(d.get("fn"))
    # 相場：フリマ・ヤフオクの売り切れ価格（3件以上あれば）を優先。少ないときはショップ・スニダン・買取と合わせた中央値
    md = [(round(g(fc, i)) if g(fc, i) and (g(fn, i) or 0) >= 3 else med([g(cm, i), g(mb, i), g(sa, i), g(fc, i)])) for i in range(n)]
    try: bx = json.loads(d["bx"]) if d.get("bx") else {}
    except Exception: bx = {}
    try: bxf = json.loads(d["bxf"]) if d.get("bxf") else {}
    except Exception: bxf = {}
    bmd = {}
    for k in set(bx) | set(bxf):
        a = bx.get(k) or []
        f = bxf.get(k) or []
        fm = flea_mix(f)
        fn = (f[1] or 0) + (f[3] or 0) if len(f) > 3 else 0
        # カードラッシュの販売価格は在庫があるときだけ使う（在庫なしの価格は古いまま残っていることがある）
        cr = a[0] if len(a) > 1 and a[0] and (a[1] or 0) > 0 else None
        # BOXの相場：フリマ・ヤフオクの売り切れ（テープ付き）が3件以上あればそれを使う（買取価格は相場より安いので混ぜない）。少ないときはショップ販売・買取と合わせた中央値
        v = fm if fm and fn >= 3 else med([cr, a[6] if len(a) > 6 else None, fm])
        if v: bmd[k] = v
    return {"v": "pub1", "date": d.get("date"), "md": ",".join("" if x is None else str(x) for x in md), "bmd": bmd}


def _src_card(d):
    return [csv(d.get(k)) for k in ("cm", "mb", "sa", "fc")]

def _src_box(d):
    try: bx = json.loads(d["bx"]) if d.get("bx") else {}
    except Exception: bx = {}
    try: bxf = json.loads(d["bxf"]) if d.get("bxf") else {}
    except Exception: bxf = {}
    out = {}
    for k in set(bx) | set(bxf):
        a = bx.get(k) or []
        out[k] = [a[0] if len(a) > 0 else None, a[6] if len(a) > 6 else None, flea_mix(bxf.get(k))]
    return out

def _pick(vals, j, n):
    """j 番目の日の値。無ければ前後2日以内で近い日の値（新しい側の日は使わない）"""
    for k in (j, j - 1, j + 1, j - 2, j + 2):
        if 0 <= k < n - 1 and vals[k] is not None and vals[k] > 0:
            return vals[k]
    return None

def _robust(series_by_src, n_back):
    """出どころ（ショップ・フリマなど）ごとの変化率の中央値。両方の日に値がある出どころだけで比べる。
    出どころが増えた・減っただけで中央値が跳ねる（実際は値動きなし）のを防ぐ。"""
    pcts = []
    for vals in series_by_src:
        n = len(vals)
        if n < 2 or vals[-1] is None or vals[-1] <= 0: continue
        old = _pick(vals, max(0, n - 1 - n_back), n)
        if old: pcts.append((vals[-1] - old) / old * 100)
    return round(statistics.median(pcts), 1) if pcts else None

def changes(days):
    """days: 日付順の詳細データ。カード・BOXの7日・30日の変化率（出どころ別の中央値）を返す"""
    docs = [json.load(open(os.path.join(DATA, d + ".json"))) for d in days]
    cs = [_src_card(d) for d in docs]
    nk = max((len(a) for c in cs for a in c), default=0)
    g = lambda a, i: a[i] if i < len(a) else None
    out = {"date": days[-1] if days else None}
    for nb, name in ((7, "c7"), (30, "c30")):
        vals = []
        for i in range(nk):
            ser = [[g(c[s], i) for c in cs] for s in range(4)]
            v = _robust(ser, nb)
            vals.append("" if v is None else str(v))
        out[name] = ",".join(vals)
    # BOXは画面の相場（pub_doc の bmd＝グラフに描く値）そのものの変化率にする。
    # 出どころ別の中央値だと、在庫なしで動かないショップ価格・買取価格に引っぱられて
    # グラフが動いていても 0.0% になるため（不具合報告#8）
    bs = [pub_doc(d).get("bmd") or {} for d in docs]
    keys = set(k for b in bs for k in b)
    for nb, name in ((7, "b7"), (30, "b30")):
        out[name] = {}
        for k in keys:
            v = _robust([[b.get(k) for b in bs]], nb)
            if v is not None: out[name][k] = v
    return out

def pack():
    os.makedirs(SEC, exist_ok=True); os.makedirs(PUB, exist_ok=True)
    idx = json.load(open(os.path.join(DATA, "index.json")))
    done = []
    for d in idx:
        p = os.path.join(DATA, d + ".json")
        if not os.path.exists(p): continue
        raw = open(p, "rb").read()
        open(os.path.join(SEC, d + ".bin"), "wb").write(enc(raw))
        json.dump(pub_doc(json.loads(raw)), open(os.path.join(PUB, d + ".json"), "w"), separators=(",", ":"))
        done.append(d)
    for f in EXTRA:
        p = os.path.join(DATA, f)
        if os.path.exists(p): open(os.path.join(SEC, f.replace(".json", ".bin")), "wb").write(enc(open(p, "rb").read()))
    if done:
        json.dump(changes(done), open(os.path.join(PUB, "chg.json"), "w"), separators=(",", ":"))
    # 無料プラン向け：最新日のショップ別価格と、フリマの売り切れ履歴はそのまま公開する
    if done:
        open(os.path.join(PUB, "latest.json"), "wb").write(open(os.path.join(DATA, done[-1] + ".json"), "rb").read())
    fi = os.path.join(DATA, "flea_items.json")
    if os.path.exists(fi):
        open(os.path.join(PUB, "flea_items.json"), "wb").write(open(fi, "rb").read())
    # カードの売り切れ履歴は大きいので、型番の頭（OP18, EB02 など）ごとに分けて公開する
    fc = os.path.join(DATA, "flea_cards.json")
    if os.path.exists(fc):
        allc = json.load(open(fc)); shards = {}
        for k, v in allc.items():
            shards.setdefault(k.split("-")[0].upper(), {})[k] = v
        os.makedirs(os.path.join(PUB, "flea"), exist_ok=True)
        for sk, v in shards.items():
            json.dump(v, open(os.path.join(PUB, "flea", sk + ".json"), "w"), ensure_ascii=False, separators=(",", ":"))
        old = os.path.join(PUB, "flea_cards.json")
        if os.path.exists(old): os.remove(old)
    json.dump(done, open(os.path.join(SEC, "index.json"), "w"))
    json.dump(done, open(os.path.join(PUB, "index.json"), "w"))
    print("packed", len(done), "days +", [f for f in EXTRA if os.path.exists(os.path.join(DATA, f))])

def unpack():
    os.makedirs(DATA, exist_ok=True)
    n = 0
    for p in glob.glob(os.path.join(SEC, "*.bin")):
        name = os.path.basename(p)[:-4] + ".json"
        open(os.path.join(DATA, name), "wb").write(dec(open(p, "rb").read())); n += 1
    if os.path.exists(os.path.join(SEC, "index.json")):
        json.dump(json.load(open(os.path.join(SEC, "index.json"))), open(os.path.join(DATA, "index.json"), "w"))
    print("unpacked", n)

if __name__ == "__main__":
    {"pack": pack, "unpack": unpack}[sys.argv[1]]()
