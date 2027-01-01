# [已废弃 2027-01-02] 旧版：>5KB 即视为成功、先入库后校验、断点看记录不看磁盘 → 会永久跳过全透明图。请改用 wcztnew_renders_v2.py + crawl_wczt_library_v2_driver.py。
#!/usr/bin/env python3
"""全量导出图落盘驱动：6739 页逐页导出 PNG 存 library/，2 路并发、每块 30 页、可断点续跑。"""
import json, os, glob, threading, urllib.request, time
from concurrent.futures import ThreadPoolExecutor

BASE = "/opt/playwright-web"
REP = f"{BASE}/reports/wczt_pages"
LIB = f"{REP}/library"
os.makedirs(LIB, exist_ok=True)
tpl = open(f"{BASE}/scripts/wcztnew_library_chunk.py").read()

PAGES = json.load(open(f"{REP}/all_pages.json"))
ALL = sorted(x["idx"] for x in PAGES)
LIST_PATH = f"{REP}/library_list.json"
json.dump(ALL, open(LIST_PATH, "w"))

CHUNK = int(os.environ.get("CHUNK", "20"))
chunks = [(i, min(i + CHUNK, len(ALL))) for i in range(0, len(ALL), CHUNK)]
lock = threading.Lock()
done = [0]
t0 = time.time()


def pending(s, e):
    n = 0
    for idx in ALL[s:e]:
        if not (os.path.isfile(f"{LIB}/{idx:05d}.png") and os.path.getsize(f"{LIB}/{idx:05d}.png") > 5000):
            n += 1
    return n


def run_chunk(rng):
    s, e = rng
    cf = f"{REP}/rlib_{s:05d}.json"
    if os.path.isfile(cf):
        try:
            rows = json.load(open(cf))
            if len(rows) == e - s and all(r.get("ok") or os.path.isfile(f"{LIB}/{r['idx']:05d}.png") for r in rows):
                with lock:
                    done[0] += 1
                return
        except Exception:
            pass
    if pending(s, e) == 0:
        with lock:
            done[0] += 1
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
            print(f"块 {s}-{e} ok={d.get('ok')} {d.get('elapsed_ms')}ms 进度 {done[0]}/{len(chunks)} 用时 {el:.0f}m", flush=True)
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


SHARD = int(os.environ.get("SHARD", "0"))
SHARDS = int(os.environ.get("SHARDS", "1"))
q = [c for i, c in enumerate(chunks) if i % SHARDS == SHARD]
ths = [threading.Thread(target=worker, args=(q,), daemon=True) for _ in range(int(os.environ.get("WORKERS", "3")))]
for t in ths:
    t.start()
for t in ths:
    t.join()

rows = []
for cf in sorted(glob.glob(f"{REP}/rlib_*.json")):
    rows += json.load(open(cf))
merged = {r["idx"]: r for r in rows}
out = [merged[i] for i in sorted(merged)]
if SHARD == 0:
    json.dump(out, open(f"{REP}/render_library.json", "w", encoding="utf-8"), ensure_ascii=False)
have = sum(1 for i in ALL if os.path.isfile(f"{LIB}/{i:05d}.png"))
print("落盘完成", have, "/", len(ALL), "记录", len(out), flush=True)
