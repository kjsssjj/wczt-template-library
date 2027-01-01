#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图库落盘（异步多标签）：单浏览器 + N 个标签并发，比每次起浏览器快数倍。
用法: K=10 /usr/bin/python3 wcztnew_library_async.py
断点续跑：library/%05d.png 存在且 >5000 即跳过；结果追加到 rasy.jsonl。
"""
import asyncio, json, os, hashlib, sys, time

BASE = "/opt/playwright-web"
REP = f"{BASE}/reports/wczt_pages"
LIB = f"{REP}/library"
STATE = f"{BASE}/state/wcztnew_live.json"
BG = f"{REP}/assets/73a5f8.png"
BG_HASH = "73a5f8fae65cc3d8b4a17dcb896a4b71eecce4a16a6d3f65f6c9f623d6a03ccd"
K = int(os.environ.get("K", "10"))
OUT = f"{REP}/rasy.jsonl"

FILL = """() => { let n = 0; for (const e of [...document.querySelectorAll('textarea')].filter(x => x.offsetParent)) { e.focus(); e.value = '测试520.13'; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); n++; } return n; }"""
JS_CLICK = """() => { const b = [...document.querySelectorAll('button')].find(x => (x.innerText || '').replace(/\\s+/g, '').includes('保存图片')); if (!b) return false; b.click(); return true; }"""

allp = {x["idx"]: x for x in json.load(open(f"{REP}/all_pages.json"))}
ALL = sorted(allp)
todo = [i for i in ALL if not (os.path.isfile(f"{LIB}/{i:05d}.png") and os.path.getsize(f"{LIB}/{i:05d}.png") > 5000)]
print(f"待下载 {len(todo)} / {len(ALL)}，并发 {K}", flush=True)

from playwright.async_api import async_playwright

lock = asyncio.Lock()
done = [0, 0]  # ok, fail
t0 = time.time()
last_log = [0.0]


def log(rec):
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


async def one(page, idx):
    meta = allp[idx]
    dst = f"{LIB}/{idx:05d}.png"
    rec = {"idx": idx, "name": meta.get("name"), "route": meta.get("route")}
    for plan in ((12000, 25000, False), (15000, 40000, True)):
        ws, dw, js = plan
        try:
            await page.goto("about:blank")
            await page.goto("https://wcztnew.com/#" + meta["route"], wait_until="domcontentloaded", timeout=45000)
            try:
                await page.wait_for_selector("textarea", state="visible", timeout=ws)
            except Exception:
                pass
            await page.wait_for_timeout(700)
            rec["filled"] = await page.evaluate(FILL)
            await page.wait_for_timeout(250)
            tmp = dst + ".part"
            async with page.expect_download(timeout=dw) as di:
                if js:
                    if not await page.evaluate(JS_CLICK):
                        raise RuntimeError("没找到保存图片按钮")
                else:
                    await page.locator("button:has-text('保存图片')").first.click(timeout=6000)
            d = await di.value
            await d.save_as(tmp)
            os.replace(tmp, dst)
            sz = os.path.getsize(dst)
            rec.update({"ok": True, "size": sz, "via": "js" if js else "click"})
            break
        except Exception as e:
            rec["why"] = str(e)[:90]
            await page.wait_for_timeout(500)
    async with lock:
        done[0 if rec.get("ok") else 1] += 1
        log(rec)
        now = time.time()
        if now - last_log[0] > 30:
            last_log[0] = now
            el = (now - t0) / 60
            print(f"ok {done[0]} 失败 {done[1]} 用时 {el:.0f}m 速率 {done[0]/max(el,1e-9):.1f}/min", flush=True)


async def worker(page, q):
    while True:
        try:
            idx = q.pop(0)
        except IndexError:
            return
        try:
            await asyncio.wait_for(one(page, idx), timeout=150)
        except Exception as e:
            async with lock:
                done[1] += 1
                log({"idx": idx, "ok": False, "why": f"outer:{str(e)[:70]}"})


async def main():
    q = list(todo)
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await b.new_context(storage_state=STATE, viewport={"width": 1440, "height": 900},
                                  locale="zh-CN", accept_downloads=True)
        if os.path.exists(BG):
            await ctx.route(f"**/{BG_HASH}.png", lambda r: r.fulfill(status=200, content_type="image/png",
                                                                     body=open(BG, "rb").read()))
        pages = [await ctx.new_page() for _ in range(K)]
        await asyncio.gather(*[worker(pg, q) for pg in pages])
        await b.close()
    have = sum(1 for i in ALL if os.path.isfile(f"{LIB}/{i:05d}.png") and os.path.getsize(f"{LIB}/{i:05d}.png") > 5000)
    print(f"收尾 图库 {have}/{len(ALL)} 本轮 ok {done[0]} 失败 {done[1]}", flush=True)


asyncio.run(main())
