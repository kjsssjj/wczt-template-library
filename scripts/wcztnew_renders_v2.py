# 落盘 v2：真等渲染完成再导出，导出后校验（拒绝全透明/过小/打不开）
import json, os, hashlib, time, sys
from PIL import Image

START, END, LIST, CHUNK = START, END, LIST, CHUNK
LIB = "/opt/playwright-web/reports/wczt_pages/library"
os.makedirs(LIB, exist_ok=True)
idx_list = json.load(open(LIST))[START:END]
allp = {x["idx"]: x for x in json.load(open("/opt/playwright-web/reports/wczt_pages/all_pages.json"))}
BG = "/opt/playwright-web/reports/wczt_pages/assets/73a5f8.png"

FILL = """() => { let n = 0; for (const e of [...document.querySelectorAll('textarea')].filter(x => x.offsetParent)) { e.focus(); e.value = '测试520.13'; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); n++; } return n; }"""
READY = """() => {
  const txt = document.body ? document.body.innerText : '';
  const imgs = [...document.querySelectorAll('img')].filter(i => i.offsetParent);
  return {init: txt.includes('正在初始化'), pending: imgs.filter(i => !(i.complete && i.naturalWidth > 0)).length};
}"""


def validate(path):
    """返回 (ok, 原因, 信息)。全透明 RGBA、打不开、过小都算失败。"""
    try:
        sz = os.path.getsize(path)
    except Exception as e:
        return False, "stat", str(e)[:40]
    if sz <= 5000:
        return False, "too_small", sz
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:
        return False, "open", str(e)[:40]
    info = {"size": sz, "mode": im.mode, "dims": list(im.size)}
    if im.mode in ("RGBA", "LA", "PA"):
        a = im.convert("RGBA").getchannel("A")
        lo, hi = a.getextrema()
        info["alpha"] = [lo, hi]
        if hi == 0:
            return False, "all_transparent", info
    # 计算内容像素占比（按 RGB 通道与 0/255 差异近似）
    g = im.convert("L").resize((64, 64))
    px = list(g.getdata())
    ink = sum(1 for v in px if v < 235) / len(px)
    info["ink"] = round(ink, 4)
    return True, "ok", info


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
    if os.path.isfile(dst):
        ok0, why0, info0 = validate(dst)
        if ok0:
            rec.update({"ok": True, "cached": True, **info0,
                        "md5": hashlib.md5(open(dst, "rb").read()).hexdigest()})
            out.append(rec)
            continue
    ok = False
    for attempt in range(4):
        try:
            t0 = time.time()
            pg.goto("https://wcztnew.com/#" + meta["route"], wait_until="domcontentloaded", timeout=60000)
            try:
                pg.wait_for_selector("textarea", state="visible", timeout=8000)
            except Exception:
                pass
            # 等「正在初始化」消失 + 所有 <img> 加载完成，最少停留 2.5s
            while time.time() - t0 < 12:
                st = pg.evaluate(READY)
                if not st["init"] and st["pending"] == 0 and time.time() - t0 > 2.5:
                    break
                pg.wait_for_timeout(400)
            rec["filled"] = pg.evaluate(FILL)
            pg.wait_for_timeout(500)
            with pg.expect_download(timeout=40000) as di:
                pg.locator("button:has-text('保存图片')").first.click(timeout=12000)
            tmp = dst + ".part"
            di.value.save_as(tmp)
            ok1, why1, info1 = validate(tmp)
            if ok1:
                os.replace(tmp, dst)
                rec.update({"ok": True, "why": "ok", **info1,
                            "md5": hashlib.md5(open(dst, "rb").read()).hexdigest()})
                ok = True
                break
            rec["why"] = why1
            rec["bad_try"] = info1
            try:
                os.remove(tmp)
            except Exception:
                pass
            pg.wait_for_timeout(1200)
        except Exception as e:
            rec["why"] = str(e)[:90]
            pg.wait_for_timeout(1500)
    if not ok:
        rec["ok"] = False
    out.append(rec)
    if len(out) % 5 == 0:
        open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
open(CHUNK, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False))
print("done", len(out), "ok", sum(1 for r in out if r.get("ok")), "cached",
      sum(1 for r in out if r.get("cached")), flush=True)
b.close()
p.stop()
