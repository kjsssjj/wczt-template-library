#!/usr/bin/env python3
"""图库 v2 驱动：只补「校验不过」的页（全透明 / 过小 / 打不开），每块 CHUNK 页、WORKERS 路并发。
结束时强制校验 6739 张，生成 render_library.json；有缺则退出码非 0。"""
import json, os, glob, threading, urllib.request, time, sys, hashlib
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

BASE = "/opt/playwright-web"
REP = f"{BASE}/reports/wczt_pages"
LIB = f"{REP}/library"
REC = f"{REP}/rlib_v2"
os.makedirs(LIB, exist_ok=True)
os.makedirs(REC, exist_ok=True)
tpl = open(f"{BASE}/scripts/wcztnew_renders_v2.py").read()

PAGES = json.load(open(f"{REP}/all_pages.json"))
ALL = sorted(x["idx"] for x in PAGES)
LIST_PATH = f"{REP}/library_list.json"
json.dump(ALL, open(LIST_PATH, "w"))

CHUNK = int(os.environ.get("CHUNK", "10"))
WORKERS = int(os.environ.get("WORKERS", "5"))
chunks = [(i, min(i + CHUNK, len(ALL))) for i in range(0, len(ALL), CHUNK)]
lock = threading.Lock()
done = [0]
t0 = time.time()
skipped = [0]


def validate(path):
    try:
        sz = os.path.getsize(path)
    except Exception:
        return False, "stat"
    if sz <= 5000:
        return False, "too_small"
    try:
        im = Image.open(path)
        im.load()
    except Exception:
        return False, "open"
    if im.mode in ("RGBA", "LA", "PA"):
        if im.convert("RGBA").getchannel("A").getextrema()[1] == 0:
            return False, "all_transparent"
    return True, "ok"


def bad_pages(s, e):
    return [i for i in ALL[s:e] if not validate(f"{LIB}/{i:05d}.png")[0]]


def run_chunk(rng):
    s, e = rng
    cf = f"{REC}/rlib2_{s:05d}.json"
    bad = bad_pages(s, e)
    if not bad:
        with lock:
            done[0] += 1; skipped[0] += 1
        return
    code = f"START = {s}\nEND = {e}\nLIST = {LIST_PATH!r}\nCHUNK = {cf!r}\n" + tpl
    body = json.dumps({"code": code, "timeout_s": 900, "state": "wcztnew_live"}).encode()
    req = urllib.request.Request("http://127.0.0.1:8966/api/run", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=980))
        with lock:
            done[0] += 1
            el = (time.time() - t0) / 60
            print(f"块 {s}-{e} 待补{len(bad)} ok={d.get('ok')} {d.get('elapsed_ms')}ms 进度 {done[0]}/{len(chunks)} 用时 {el:.0f}m", flush=True)
    except Exception as ex:
        with lock:
            print(f"块 {s}-{e} 异常 {ex}", flush=True)


def worker(q):
    while True:
        with lock:
            if not q:
                return
            rng = q.pop(0)
        run_chunk(rng)


q = list(chunks)
ths = [threading.Thread(target=worker, args=(q,), daemon=True) for _ in range(WORKERS)]
for t in ths:
    t.start()
for t in ths:
    t.join()

rows = {}
for cf in sorted(glob.glob(f"{REC}/rlib2_*.json")):
    for r in json.load(open(cf)):
        rows[r["idx"]] = r

# 以磁盘真实状态为准重建全量记录
final = []
bad = []
for i in ALL:
    p = f"{LIB}/{i:05d}.png"
    ok, why = validate(p)
    r = rows.get(i)
    meta = next((x for x in PAGES if x["idx"] == i), {})
    rec = {"idx": i, "name": meta.get("name"), "tile": meta.get("tile"), "route": meta.get("route"),
           "ok": ok, "why": "ok" if ok else why}
    if os.path.isfile(p):
        rec["size"] = os.path.getsize(p)
        rec["md5"] = hashlib.md5(open(p, "rb").read()).hexdigest()
        rec["verified_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if i in rows:
        for k in ("dims", "mode", "alpha", "ink", "cached"):
            if k in rows[i]:
                rec[k] = rows[i][k]
    if not ok:
        bad.append(i)
    final.append(rec)
json.dump(final, open(f"{REP}/render_library.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump({"total": len(final), "bad": bad, "bad_count": len(bad),
           "verified_at": time.strftime("%Y-%m-%d %H:%M:%S")},
          open(f"{REP}/render_library_summary.json", "w", encoding="utf-8"), ensure_ascii=False)
print("完成", len(final), "不合格", len(bad), bad[:10], flush=True)
sys.exit(0 if not bad else 1)
