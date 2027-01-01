# [已废弃 2027-01-02] 旧版：>5KB 即视为成功、先入库后校验、断点看记录不看磁盘 → 会永久跳过全透明图。请改用 wcztnew_renders_v2.py + crawl_wczt_library_v2_driver.py。
# 落盘补跑（逐次放宽 + 纯 JS 触发兜底）：最多 4 次，goto 60s
import json, os, hashlib, time
from PIL import Image

START, END, LIST, CHUNK = START, END, LIST, CHUNK
LIB = "/opt/playwright-web/reports/wczt_pages/library"
os.makedirs(LIB, exist_ok=True)
idx_list = json.load(open(LIST))[START:END]
allp = {x["idx"]: x for x in json.load(open("/opt/playwright-web/reports/wczt_pages/all_pages.json"))}
BG = "/opt/playwright-web/reports/wczt_pages/assets/73a5f8.png"

FILL = """() => { let n = 0; for (const e of [...document.querySelectorAll('textarea')].filter(x => x.offsetParent)) { e.focus(); e.value = '测试520.13'; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); n++; } return n; }"""
JS_CLICK = """() => { const b = [...document.querySelectorAll('button')].find(x => (x.innerText || '').replace(/\\s+/g, '').includes('保存图片')); if (!b) return false; b.click(); return true; }"""

p, b = launch()
ctx = b.new_context(storage_state=STATE_FILE, viewport={"width": 1440, "height": 900},
                    locale="zh-CN", accept_downloads=True)
if os.path.exists(BG):
    ctx.route("**/73a5f8fae65cc3d8b4a17dcb896a4b71eecce4a16a6d3f65f6c9f623d6a03ccd.png",
              lambda r: r.fulfill(status=200, content_type="image/png", body=open(BG, "rb").read()))
pg = ctx.new_page()
out = []


def grab(dst, click_wait, dl_wait, js):
    tmp = dst + ".part"
    with pg.expect_download(timeout=dl_wait) as di:
        if js:
            if not pg.evaluate(JS_CLICK):
                raise RuntimeError("找不到保存图片按钮")
        else:
            pg.locator("button:has-text('保存图片')").first.click(timeout=click_wait)
    di.value.save_as(tmp)
    os.replace(tmp, dst)


for idx in idx_list:
    meta = allp[idx]
    rec = {"idx": idx, "name": meta.get("name"), "route": meta.get("route"), "fix": True}
    dst = f"{LIB}/{idx:05d}.png"
    if os.path.isfile(dst) and os.path.getsize(dst) > 5000:
        rec.update({"ok": True, "size": os.path.getsize(dst), "cached": True})
        out.append(rec)
        open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
        continue
    PLAN = [(6000, 25000, False), (15000, 60000, False), (15000, 90000, True), (20000, 120000, True)]
    for attempt, (cw, dw, js) in enumerate(PLAN):
        try:
            pg.goto("https://wcztnew.com/#" + meta["route"], wait_until="domcontentloaded", timeout=60000)
            try:
                pg.wait_for_selector("textarea", timeout=15000)
            except Exception:
                pass
            pg.wait_for_timeout(3000)
            rec["filled"] = pg.evaluate(FILL)
            pg.wait_for_timeout(1200)
            grab(dst, cw, dw, js)
            sz = os.path.getsize(dst)
            im = Image.open(dst).convert("L")
            lo, hi = im.getextrema()
            rec.update({"ok": True, "size": sz, "md5": hashlib.md5(open(dst, "rb").read()).hexdigest(),
                        "contrast": hi - lo, "dims": list(im.size), "attempt": attempt + 1,
                        "via": "js_click" if js else "click"})
            rec.pop("why", None)
            break
        except Exception as e:
            rec["why"] = str(e)[:90]
            rec["last_plan"] = f"{cw}/{dw}/js={js}"
            pg.wait_for_timeout(2000)
    out.append(rec)
    open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
print("fix done", len(out), "ok", sum(1 for r in out if r.get("ok")), flush=True)
b.close()
p.stop()
