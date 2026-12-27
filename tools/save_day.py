#!/usr/bin/env python3
"""1日分の相場データを data/<日付>.json に保存し、data/index.json を更新する。

使い方:
  python3 tools/save_day.py <ファイル>
ファイルは、ブラウザで window.__opDump() を実行した結果が保存されたもの
（ツール出力の保存ファイル＝JSON配列でも、DAYDUMP...ENDDUMP を含むテキストでもよい）、
または 1日分のJSONそのもの。
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = "cm,cs,ci,ua,ka,ia,ub,kb,ib,uc,kc,ic,cp,kp,ip,cu,mb,sa,sn,sp,si,fc,fn".split(",")


def load(path):
    raw = open(path, encoding="utf-8").read()
    text = raw
    try:  # ツール出力の保存形式 [{type,text}]
        arr = json.loads(raw)
        if isinstance(arr, list):
            text = "".join(x.get("text", "") for x in arr if isinstance(x, dict))
        elif isinstance(arr, dict) and arr.get("v") == "m1":
            return arr
        elif isinstance(arr, str):
            text = arr
    except Exception:
        pass
    m = re.search(r"DAYDUMP(.*?)ENDDUMP", text, re.S)
    if not m:
        sys.exit("DAYDUMP ... ENDDUMP が見つかりません")
    body = m.group(1)
    try:
        return json.loads(body)
    except Exception:
        return json.loads(json.loads('"' + body + '"'))  # 二重にエスケープされている場合


def load_snk(path):
    text = open(path, encoding="utf-8").read()
    try:
        arr = json.loads(text)
        if isinstance(arr, list):
            text = "".join(x.get("text", "") for x in arr if isinstance(x, dict))
        elif isinstance(arr, dict):
            return arr
    except Exception:
        pass
    m = re.search(r"SNKDUMP(.*?)ENDDUMP", text, re.S)
    if not m:
        sys.exit("SNKDUMP ... ENDDUMP が見つかりません")
    body = m.group(1)
    try:
        return json.loads(body)
    except Exception:
        return json.loads(json.loads('"' + body + '"'))


def _refs(day, snk):
    """カードごとの基準価格（スニダン状態A sa・カードラッシュ販売 cm・メルカード買取 mb）。当日に無ければ直近7日の詳細データから補う"""
    import glob
    KL = json.load(open(os.path.join(ROOT, "tools", "masterkeys.json")))
    docs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(ROOT, "data", "20??-??-??.json")))[-7:]
            if os.path.basename(p)[:10] < day.get("date", "")]
    docs.append(day)
    if snk and snk.get("state") == "done" and snk.get("sa"):
        docs.append({"sa": snk["sa"]})
    ref = {}
    for d in docs:
        for f in ("mb", "sa", "cm"):
            a = (d.get(f) or "").split(",")
            for i, x in enumerate(a[:len(KL)]):
                try:
                    if x: ref.setdefault(KL[i], {})[f] = float(x)
                except ValueError:
                    pass
    return ref


import re as _re
# フィギュア付属・記念品などの特別版（相場のキーに無い仕様）。タイトルにあれば別物として外す
OTHER_RE = _re.compile(r"レカフィグ|lecafig|金文字|ゴールド文字|フィギュア"
                      # 配布・記念品・差し替え版など、相場のキーに無い別バージョン
                      r"|新規イラスト|イラスト違い|ワンピースデー|one\s*piece\s*day|応募者全員|vジャンプ|フラッグシップ|優勝記念|チャンピオンシップ", _re.I)
LO, HI = 0.5, 2.0  # 基準相場の0.5倍未満・2倍超の売り切れは使わない


def ref_price(r):
    """基準相場：スニダン状態A・カードラッシュ販売価格・メルカード買取価格÷0.75 の中央値（あるものだけ）"""
    import statistics
    v = [x for x in (r.get("sa"), r.get("cm"), (r["mb"] / 0.75 if r.get("mb") else None)) if x]
    return statistics.median(v) if v else None


def fake_filter(store, day, snk=None):
    """スニダン・ショップの価格から基準相場を出し、そこから大きく外れたフリマ・ヤフオクの売り切れ
    （偽物・状態難・別仕様の可能性が高い）を相場から外す（ent[site] から ent["x"] へ移す）。
    ・全カード：基準相場（1,000円以上）の0.5倍未満・2倍超の売り切れ
    ・tools/fake_watch.json に載せたカード（偽物が多く出回っているもの）：フリマ・ヤフオクの売り切れは使わない
    毎回 ent["x"] をいったん戻してから判定し直すので、基準相場が変われば結果も変わる"""
    import statistics
    try:
        watch = json.load(open(os.path.join(ROOT, "tools", "fake_watch.json")))
    except Exception:
        watch = {}
    ref = _refs(day, snk)
    # 遊々亭の参考価格（data/cards.json の ysell）をキーごとに
    YS = {}
    try:
        km = json.load(open(os.path.join(ROOT, "tools", "keymeta.json")))
        ys = {c["uid"]: c.get("ysell") for c in json.load(open(os.path.join(ROOT, "data", "cards.json")))["cards"]}
        for kk, mm in km.items():
            v = ys.get((mm or {}).get("uid"))
            if v: YS[kk] = float(v)
    except Exception:
        pass
    med = lambda L: int(round(statistics.median([x[1] for x in L]))) if L else None
    nx = 0
    for k, ent in store.items():
        # 前回外したものを元に戻す
        for x in ent.pop("x", None) or []:
            site, it = x[0], x[1:]
            v = ent.get(site) or [None, 0, []]
            L = list(v[2] or [])
            if it[0] not in set(y[0] for y in L): L.append(it)
            ent[site] = [med(L), len(L), L]
        R = ref_price(ref.get(k, {}))
        if R is None and YS.get(k):
            R = YS[k]  # ショップ・スニダンの価格が無いときは遊々亭の参考価格を使う
        cheap = R is not None and R < 1000
        # 1,000円未満のカードは安い側のブレが大きいので、高すぎる売り切れ（別仕様の混入）だけを外す
        hi_lim = (max(3 * R, R + 1000) if cheap else HI * R) if R is not None else None
        lo_lim = (LO * R if not cheap else 0) if R is not None else None
        w = k in watch
        tag = k.split("|")[1] if "|" in k else ""
        special = OTHER_RE if tag not in ("sign",) else None
        if R is None and not w and not special: continue
        xs = []
        for site in ("y", "m", "a"):
            v = ent.get(site) or [None, 0, []]
            keep = []
            for it in v[2] or []:
                if w or (special and special.search(str(it[2] if len(it) > 2 else ""))) or (R is not None and it[1] and (it[1] < lo_lim or it[1] > hi_lim)):
                    xs.append([site] + list(it)); nx += 1
                else:
                    keep.append(it)
            ent[site] = [med(keep), len(keep), keep]
        if xs: ent["x"] = xs
    if nx:
        print("基準相場から大きく外れた売り切れを相場から除外:", nx, "件", file=sys.stderr)
    return nx


def refilter():
    """保存済みの売り切れ履歴に fake_filter をかけ直し、最新日の fc/fn を作り直す"""
    import datetime, statistics
    idx = json.load(open(os.path.join(ROOT, "data", "index.json")))
    p = os.path.join(ROOT, "data", idx[-1] + ".json"); day = json.load(open(p))
    fp = os.path.join(ROOT, "data", "flea_cards.json"); store = json.load(open(fp))
    fake_filter(store, day)
    KL = json.load(open(os.path.join(ROOT, "tools", "masterkeys.json"))); pos = {k: i for i, k in enumerate(KL)}
    lim = (datetime.date.fromisoformat(day["date"]) - datetime.timedelta(days=7)).isoformat()
    cut = (datetime.date.fromisoformat(day["date"]) - datetime.timedelta(days=30)).isoformat()
    fc = [""] * len(KL); fn = [""] * len(KL)
    for k, ent in store.items():
        if k not in pos or (ent.get("d") or "") < lim: continue
        ps = [x[1] for site in ("y", "m", "a") for x in ((ent.get(site) or [None, 0, []])[2] or []) if x[1] and not (len(x) > 3 and x[3] and x[3] < cut)]
        if ps:
            fc[pos[k]] = str(int(round(statistics.median(ps)))); fn[pos[k]] = str(len(ps))
    day["fc"] = ",".join(fc); day["fn"] = ",".join(fn)
    json.dump(day, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(store, open(fp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("refiltered", day["date"])


def main():
    if sys.argv[1:] == ["--refilter"]:
        return refilter()
    day = load(sys.argv[1])
    # 2つ目以降の引数：スニダン（SNKDUMP）・フリマBOX相場（FLEADUMP）の結果（任意）
    snk = None
    flea = {}
    fcard = {}
    for path in sys.argv[2:]:
        txt = open(path, encoding="utf-8").read()
        if "FCARDDUMP" in txt:
            try:
                arr = json.loads(txt)
                if isinstance(arr, list):
                    txt = "".join(x.get("text", "") for x in arr if isinstance(x, dict))
            except Exception:
                pass
            body = re.search(r"FCARDDUMP(.*?)ENDDUMP", txt, re.S).group(1)
            try:
                f = json.loads(body)
            except Exception:
                f = json.loads(json.loads('"' + body + '"'))
            if f.get("state") == "done" and f.get("date") == day.get("date"):
                fcard[f.get("site")] = f.get("res", {})
            else:
                print("カードのフリマ(" + str(f.get("site")) + ")の結果は日付不一致または未完了のため使いません", file=sys.stderr)
            continue
        if "FLEADUMP" in txt:
            try:
                arr = json.loads(txt)
                if isinstance(arr, list):
                    txt = "".join(x.get("text", "") for x in arr if isinstance(x, dict))
            except Exception:
                pass
            body = re.search(r"FLEADUMP(.*?)ENDDUMP", txt, re.S).group(1)
            try:
                f = json.loads(body)
            except Exception:
                f = json.loads(json.loads('"' + body + '"'))
            if f.get("state") == "done" and f.get("date") == day.get("date"):
                flea[f.get("site")] = f.get("res", {})
            else:
                print("フリマ(" + str(f.get("site")) + ")の結果は日付不一致または未完了のため使いません", file=sys.stderr)
        else:
            snk = load_snk(path)
    if flea:
        bxf = {}
        for k in set(list(flea.get("y", {})) + list(flea.get("m", {}))):
            # [Yテープ付き, 件数, Mテープ付き, 件数, Yテープカット, 件数, Mテープカット, 件数]
            y = (flea.get("y", {}).get(k) or []) + [None, 0, None, 0]
            m = (flea.get("m", {}).get(k) or []) + [None, 0, None, 0]
            bxf[k] = [y[0], y[1], m[0], m[1], y[2], y[3], m[2], m[3]]
        day["bxf"] = json.dumps(bxf, ensure_ascii=False, separators=(",", ":"))
        # 相場に使ったフリマの出品（最新日分だけを別ファイルに保存）
        items = {"date": day.get("date"), "y": {}, "m": {}}
        for site in ("y", "m"):
            for k, v in flea.get(site, {}).items():
                if isinstance(v, list) and len(v) > 4 and v[4]:
                    items[site][k] = v[4]
        ip_ = os.path.join(ROOT, "data", "flea_items.json")
        json.dump(items, open(ip_, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    if fcard or os.path.exists(os.path.join(ROOT, "data", "flea_cards.json")):
        # カードの売り切れ価格（Yahoo!フリマ・メルカリ・ヤフオク落札）。各カード3日に1回取得するので、
        # 直近7日以内の記録を毎日の相場に使う。詳細は data/flea_cards.json（カードごとに最新の取得結果）。
        import datetime, statistics
        KL = json.load(open(os.path.join(ROOT, "tools", "masterkeys.json")))
        n = len(KL); pos = {k: i for i, k in enumerate(KL)}
        fp = os.path.join(ROOT, "data", "flea_cards.json")
        store = json.load(open(fp)) if os.path.exists(fp) else {}
        for k in set(k for s in fcard.values() for k in s):
            ent = {"d": day.get("date")}
            for site in ("y", "m", "a"):
                v = fcard.get(site, {}).get(k)
                if v is None and k in store and site in store[k]:
                    v = store[k][site]  # その日取れなかったサイトは前回分を残す
                ent[site] = v or [None, 0, []]
            # ヤフオクの検索結果に混ざるYahoo!フリマの出品（zで始まるID）はYahoo!フリマ側へ移し、同じIDは1件にまとめる
            yi = list(ent["y"][2] or []); ys = set(x[0] for x in yi)
            ai = []
            for x in ent["a"][2] or []:
                if str(x[0]).startswith("z"):
                    if x[0] not in ys: yi.append(x); ys.add(x[0])
                else: ai.append(x)
            med = lambda L: int(round(statistics.median([x[1] for x in L]))) if L else None
            ent["y"] = [med(yi), len(yi), yi]; ent["a"] = [med(ai), len(ai), ai]
            store[k] = ent
        fake_filter(store, day, snk)
        lim = (datetime.date.fromisoformat(day["date"]) - datetime.timedelta(days=7)).isoformat()
        fc = [""] * n; fn = [""] * n
        for k, ent in store.items():
            if k not in pos or (ent.get("d") or "") < lim: continue
            # 30日より前に売れた出品は相場に使わない
            cut = (datetime.date.fromisoformat(day["date"]) - datetime.timedelta(days=30)).isoformat()
            ps = [x[1] for site in ("y", "m", "a") for x in ((ent.get(site) or [None, 0, []])[2] or []) if x[1] and not (len(x) > 3 and x[3] and x[3] < cut)]
            if ps:
                fc[pos[k]] = str(int(round(statistics.median(ps)))); fn[pos[k]] = str(len(ps))
        day["fc"] = ",".join(fc); day["fn"] = ",".join(fn)
        json.dump(store, open(fp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    if snk is not None:
        if snk.get("state") == "done" and snk.get("date") == day.get("date"):
            for f in ("sa", "sn", "sp", "si"):
                if snk.get(f):
                    day[f] = snk[f]
            day["snItems"] = snk.get("snItems")
        else:
            print("スニダンの結果は日付不一致または未完了のため使いません", file=sys.stderr)
    day["v"] = "m1"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day.get("date", "")):
        sys.exit("データ形式が不正です")
    n = json.load(open(os.path.join(ROOT, "tools", "nkeys.json")))
    for f in FIELDS:
        if f in day and len(day[f].split(",")) > n:
            sys.exit(f"{f} の件数が {len(day[f].split(','))}（期待値 {n}）")
    if "bx" in day:
        json.loads(day["bx"])
    d = os.path.join(ROOT, "data")
    os.makedirs(d, exist_ok=True)
    json.dump(day, open(os.path.join(d, day["date"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ip = os.path.join(d, "index.json")
    idx = json.load(open(ip)) if os.path.exists(ip) else []
    if day["date"] not in idx:
        idx.append(day["date"])
    idx.sort()
    json.dump(idx, open(ip, "w"))
    print(json.dumps({"date": day["date"], "fields": [f for f in FIELDS if f in day], "box": "bx" in day,
                      "crItems": day.get("crItems"), "mcItems": day.get("mcItems"), "days": len(idx)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
