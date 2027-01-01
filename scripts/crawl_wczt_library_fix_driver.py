# [已废弃 2027-01-02] 旧版：>5KB 即视为成功、先入库后校验、断点看记录不看磁盘 → 会永久跳过全透明图。请改用 wcztnew_renders_v2.py + crawl_wczt_library_v2_driver.py。
#!/usr/bin/env python3
"""图库落盘补跑驱动：等主轮跑完 → 对缺图/失败页用放宽超时的分块重跑，最多 4 轮，直到无进展。"""
import json, os, glob, threading, urllib.request, time, sys

BASE = "/opt/playwright-web"
REP = f"{BASE}/reports/wczt_pages"
LIB = f"{REP}/library"
tpl = open(f"{BASE}/scripts/wcztnew_library_fix_chunk.py").read()
ALL = sorted(x["idx"] for x in json.load(open(f"{REP}/all_pages.json")))
WAIT_PID = int(sys.argv[1]) if len(sys.argv) > 1 else 0
if WAIT_PID:
    while os.path.exists(f"/proc/{WAIT_PID}"):
        time.sleep(30)
    print("主轮进程已结束，开始补跑", flush=True)


def have(idx):
    f = f"{LIB}/{idx:05d}.png"
    return os.path.isfile(f) and os.path.getsize(f) > 5000


lock = threading.Lock()
for rnd in range(1, 5):
    todo = [i for i in ALL if not have(i)]
    print(f"第{rnd}轮 缺图 {len(todo)} 页", flush=True)
    if not todo:
        break
    CH = 15
    chunks = [(i, min(i + CH, len(todo))) for i in range(0, len(todo), CH)]
    lp = f"{REP}/library_fix_list.json"
    json.dump(todo, open(lp, "w"))
    okc = [0]

    def run(rng):
        s, e = rng
        cf = f"{REP}/rlibfix_r{rnd}_{s:05d}.json"
        code = f"START = {s}\nEND = {e}\nLIST = {lp!r}\nCHUNK = {cf!r}\n" + tpl
        body = json.dumps({"code": code, "timeout_s": 900, "state": "wcztnew_live"}).encode()
        req = urllib.request.Request("http://127.0.0.1:8966/api/run", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=980))
            with lock:
                okc[0] += 1
                print(f"补跑块 {s}-{e} ok={d.get('ok')} {d.get('elapsed_ms')}ms [{rnd}轮 {okc[0]}/{len(chunks)}]", flush=True)
        except Exception as ex:
            with lock:
                print(f"补跑块 {s}-{e} 异常 {ex}", flush=True)

    q = list(chunks)

    def worker():
        while True:
            with lock:
                if not q:
                    return
                rng = q.pop(0)
            run(rng)

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(3)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    left = sum(1 for i in ALL if not have(i))
    print(f"第{rnd}轮结束 仍缺 {left}", flush=True)
    if left == 0:
        break

rows = []
for cf in sorted(glob.glob(f"{REP}/rlibfix_r*.json")):
    rows += json.load(open(cf))
merged = {r["idx"]: r for r in rows}
out = [merged[i] for i in sorted(merged)]
json.dump(out, open(f"{REP}/render_library_fix.json", "w", encoding="utf-8"), ensure_ascii=False)
print("补跑收尾 图库文件数", sum(1 for i in ALL if have(i)), "/", len(ALL), flush=True)
