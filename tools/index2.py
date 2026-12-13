# ワンピカ指数（美品・等ウェイト）を計算する
#
# 考え方（サイトの「指数の計算方法」ページと同じ内容）
#  1. 各カードの「美品の相場」を日ごとに用意する
#     - 2026-11-11 以降：むぎチャートの毎日の相場（ショップ販売・スニダン取引・フリマ/ヤフオクの売り切れ等の中央値。data/pub/<日付>.json の md）
#     - それより前：スニーカーダンクの状態A取引価格（tools/snkchart.json）。カードごとに、毎日の相場と重なる期間の比率で水準をそろえる
#     - 取引の無い日は直前の価格を引き継ぐ（最後の取引から STALE 日を過ぎたら「価格なし」）
#  2. 毎月1日に構成カードを選び直す：直近30日に価格の記録があるカードのうち、相場の高い順に TOP 枚
#  3. 選んだ日を基準に、各カードの値動き（基準日の何倍か）を同じ重みで平均し、前の期間の終わりの値につなぐ（連鎖）
#     → 1枚の高額カードに引っぱられず、「人気・高額カード全体が平均で何%動いたか」を表す
#  4. 円に換算：直近の見直し日の構成カード100枚の平均価格に合わせる（値動きの%は変わらない）
import json, os, datetime as dt, statistics

TOP = 100
STALE = 60
RECENT = 30
BASE = 1000.0
CLIP = (0.2, 5.0)
# 相場の計算元が切り替わった日。この日は値動きを0とみなして基準をつなぎ直す（切り替えによる見かけの上下を指数に入れない）
#  2026-11-11: スニダン取引価格 → 毎日の相場（複数ショップの中央値）
#  2026-12-03: 売れた価格が3件以上あるカードは、フリマ・ヤフオクの売り切れ価格の中央値を相場に
BREAKS = {"2026-11-11", "2026-12-03"}  # 1枚の異常値で指数が大きく動かないよう、基準日比はこの範囲に収める


def _d(s): return dt.date.fromisoformat(s)


def _compute(root, min_cards=30):
    P = lambda *a: os.path.join(root, *a)
    keys = json.load(open(P("tools", "masterkeys.json")))
    pub = sorted(f[:-5] for f in os.listdir(P("data", "pub")) if f[:4].isdigit() and f.endswith(".json") and len(f) == 15)
    md = {}  # key -> {date: price}
    for d in pub:
        try:
            doc = json.load(open(P("data", "pub", d + ".json")))
        except Exception:
            continue
        a = (doc.get("md") or "").split(",")
        for i, x in enumerate(a):
            if x and i < len(keys):
                try: md.setdefault(keys[i], {})[d] = float(x)
                except ValueError: pass
    snk = {}
    try:
        for k, pts in json.load(open(P("tools", "snkchart.json"))).items():
            m = {}
            for d, p in pts:
                if p and p > 0: m.setdefault(d, []).append(p)
            if m: snk[k] = {d: statistics.median(v) for d, v in m.items()}
    except Exception:
        pass
    first_md = pub[0] if pub else None
    # カードごとの観測値（日付→価格）。11/11より前はスニダンを毎日の相場の水準に換算
    obs = {}
    for k in set(md) | set(snk):
        o = {}
        m = md.get(k, {}); s = snk.get(k, {})
        if s:
            rs = []
            for d, v in m.items():
                near = [s[x] for x in s if abs((_d(x) - _d(d)).days) <= 7]
                if near: rs.append(v / statistics.median(near))
            r = statistics.median(rs) if rs else None
            if r is not None and 0.2 <= r <= 5:
                for d, v in s.items():
                    if first_md is None or d < first_md: o[d] = v * r
        o.update(m)
        if o: obs[k] = o
    if not obs:
        return None
    start = min(min(o) for o in obs.values()); end = max(max(o) for o in obs.values())
    # 日ごとの価格（直前の値を引き継ぐ）
    days = []
    cur = _d(start)
    while cur <= _d(end):
        days.append(cur.isoformat()); cur += dt.timedelta(days=1)
    evs = {}
    for k, o in obs.items():
        for d, v in o.items(): evs.setdefault(d, []).append((k, v))
    state = {}  # k -> (price, last_obs_date)
    out_d, out_v, members_hist = [], [], []
    reb = None
    level = None; mem = []; basep = {}; prev_live = {}
    for ds in days:
        for k, v in evs.get(ds, []): state[k] = (v, ds)
        today = _d(ds)
        live = {k: p for k, (p, ld) in state.items() if (today - _d(ld)).days <= STALE}
        # 毎月1日（と最初）に構成を選び直す
        if level is not None and ds in BREAKS and ds[8:] != "01":
            level = level * _ratio(mem, basep, prev_live)
            basep = {k: live[k] for k in mem if k in live}
        prev_live = dict(live)
        if level is None or ds[8:] == "01":
            elig = {k: p for k, (p, ld) in state.items() if (today - _d(ld)).days <= RECENT}
            if len(elig) >= min_cards:
                if level is not None:
                    level = level * _ratio(mem, basep, live)
                else:
                    level = BASE
                mem = sorted(elig, key=lambda k: -elig[k])[:TOP]
                basep = {k: elig[k] for k in mem}
                members_hist.append((ds, mem))
                reb = (ds, level, sum(basep.values()) / len(basep))
        if level is None:
            continue
        out_d.append(ds); out_v.append(round(level * _ratio(mem, basep, live), 2))
    return {"dates": out_d, "vals": out_v, "base": BASE, "start": out_d[0] if out_d else None,
            "members": members_hist[-1][1] if members_hist else [], "rebalanced": members_hist[-1][0] if members_hist else None,
            "top": TOP, "ver": 2, "reb": reb}


BACK_MIN = 10  # 基準日より前は、取引のあるカードが10枚以上の日までさかのぼる（参考値）


def compute(root):
    r = _compute(root, 30)
    if not r:
        return r
    try:
        b = _compute(root, BACK_MIN)
    except Exception:
        b = None
    s0 = r["dates"][0]
    if b and b["dates"] and b["dates"][0] < s0 and s0 in b["dates"]:
        j = b["dates"].index(s0)
        f = r["vals"][0] / b["vals"][j]
        r["dates"] = b["dates"][:j] + r["dates"]
        r["vals"] = [round(v * f, 2) for v in b["vals"][:j]] + r["vals"]
        r["back"] = {"from": b["dates"][0], "to": s0, "min_cards": BACK_MIN}
    # 円に換算：直近の見直し日（毎月1日）の構成カード100枚の平均価格 = その日の指数、となる倍率を全期間にかける
    ds, lv, avg = r.pop("reb")
    f = avg / lv
    r["pt"] = r["vals"]
    r["vals"] = [round(v * f) for v in r["vals"]]
    r["unit"] = "yen"; r["yen"] = {"date": ds, "avg": round(avg), "factor": f}
    r["ver"] = 3
    return r


def _ratio(mem, basep, live):
    rs = []
    for k in mem:
        p = live.get(k)
        if p is None or not basep.get(k): continue  # 価格が切れたカードは除いて平均（その日の分母から外す）
        rs.append(min(CLIP[1], max(CLIP[0], p / basep[k])))
    return sum(rs) / len(rs) if rs else 1.0


if __name__ == "__main__":
    import sys
    r = compute(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    print(r["start"], r["dates"][-1], len(r["dates"]), r["vals"][:3], r["vals"][-5:], r["rebalanced"], len(r["members"]))
