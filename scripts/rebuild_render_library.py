import os, json, hashlib, time
from PIL import Image

REP = "/opt/playwright-web/reports/wczt_pages"
LIB = f"{REP}/library"
PAGES = {x["idx"]: x for x in json.load(open(f"{REP}/all_pages.json"))}
recs = {}
for f in os.listdir(f"{REP}/rlib_v2"):
    if f.endswith(".json"):
        for r in json.load(open(f"{REP}/rlib_v2/{f}")):
            recs[r["idx"]] = r

out, bad = [], []
t0 = time.time()
for i in sorted(PAGES):
    p = f"{LIB}/{i:05d}.png"
    meta = PAGES[i]
    rec = {"idx": i, "name": meta.get("name"), "tile": meta.get("tile"), "route": meta.get("route")}
    if not os.path.isfile(p):
        rec.update({"ok": False, "why": "missing"})
    else:
        sz = os.path.getsize(p)
        im = Image.open(p)
        alpha = None
        if im.mode in ("RGBA", "LA", "PA"):
            alpha = list(im.getchannel("A").getextrema())
        ok = sz > 5000 and (alpha is None or alpha[1] > 0)
        rec.update({"ok": ok, "why": "ok" if ok else ("too_small" if sz <= 5000 else "all_transparent"),
                    "size": sz, "mode": im.mode, "dims": list(im.size),
                    "md5": hashlib.md5(open(p, "rb").read()).hexdigest(),
                    "checked_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        if alpha:
            rec["alpha"] = alpha
        if not ok:
            bad.append(i)
    out.append(rec)
json.dump(out, open(f"{REP}/render_library.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump({"total": len(out), "ok": len(out) - len(bad), "bad": bad, "bad_count": len(bad),
           "verified_at": time.strftime("%Y-%m-%d %H:%M:%S")},
          open(f"{REP}/render_library_summary.json", "w", encoding="utf-8"), ensure_ascii=False)
print("total", len(out), "ok", len(out) - len(bad), "bad", bad, "用时 %.0fs" % (time.time() - t0))
