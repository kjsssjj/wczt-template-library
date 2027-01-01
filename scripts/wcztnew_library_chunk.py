# [已废弃 2027-01-02] 旧版：>5KB 即视为成功、先入库后校验、断点看记录不看磁盘 → 会永久跳过全透明图。请改用 wcztnew_renders_v2.py + crawl_wczt_library_v2_driver.py。
# 落盘版出图：把每页「保存图片」下载的 PNG 存在 LIB 目录（不再删除），记录 md5/size/contrast
import json, os, hashlib, time, sys
from PIL import Image

START, END, LIST, CHUNK = START, END, LIST, CHUNK
LIB = "/opt/playwright-web/reports/wczt_pages/library"
os.makedirs(LIB, exist_ok=True)
idx_list = json.load(open(LIST))[START:END]
allp = {x["idx"]: x for x in json.load(open("/opt/playwright-web/reports/wczt_pages/all_pages.json"))}
BG = "/opt/playwright-web/reports/wczt_pages/assets/73a5f8.png"

FILL = """() => { let n = 0; for (const e of [...document.querySelectorAll('textarea')].filter(x => x.offsetParent)) { e.focus(); e.value = '测试520.13'; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); n++; } return n; }"""

p, b = launch()
ctx = b.new_context(storage_state=STATE_FILE, viewport={"width": 1440, "height": 900},
                    locale="zh-CN", accept_downloads=True)
if os.path.exists(BG):
    ctx.route("**/73a5f8fae65cc3d8b4a17dcb896a4b71eecce4a16a6d3f65f6c9f623d6a03ccd.png",
              lambda r: r.fulfill(status=200, content_type="image/png", body=open(BG, "rb").read()))
pg = ctx.new_page()
out = []
for idx in idx_list:
    meta = allp[idx]
    rec = {"idx": idx, "name": meta.get("name"), "tile": meta.get("tile"), "route": meta.get("route")}
    dst = f"{LIB}/{idx:05d}.png"
    if os.path.isfile(dst) and os.path.getsize(dst) > 5000:
        rec.update({"ok": True, "size": os.path.getsize(dst), "md5": hashlib.md5(open(dst, "rb").read()).hexdigest(), "cached": True})
        out.append(rec)
        continue
    ok = False
    for attempt in range(3):
        try:
            pg.goto("https://wcztnew.com/#" + meta["route"], wait_until="domcontentloaded", timeout=60000)
            try:
                pg.wait_for_selector("textarea", state="visible", timeout=2500)
            except Exception:
                pass
            pg.wait_for_timeout(800)
            rec["filled"] = pg.evaluate(FILL)
            pg.wait_for_timeout(250)
            with pg.expect_download(timeout=40000) as di:
                pg.locator("button:has-text('保存图片')").first.click(timeout=12000)
            tmp = dst + ".part"
            di.value.save_as(tmp)
            os.replace(tmp, dst)
            sz = os.path.getsize(dst)
            im = Image.open(dst).convert("L")
            lo, hi = im.getextrema()
            rec.update({"ok": True, "size": sz, "md5": hashlib.md5(open(dst, "rb").read()).hexdigest(),
                        "contrast": hi - lo, "dims": list(im.size)})
            ok = True
            break
        except Exception as e:
            rec["why"] = str(e)[:90]
            if not os.path.isfile(dst):
                rec["ok"] = False
            pg.wait_for_timeout(1500)
    out.append(rec)
    if len(out) % 10 == 0:
        open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
print("done", len(out), "ok", sum(1 for r in out if r.get("ok")), flush=True)
b.close()
p.stop()
