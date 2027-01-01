"""全量审计 v2：大小 / PNG 头 / Pillow 打开 / alpha 全透明 / 墨量 / md5 去重 / 尺寸。
输出 library_manifest.csv + audit_library.json（含 transparent 计数与明细）。"""
import os, json, hashlib, collections, datetime
from PIL import Image

REP = "/opt/playwright-web/reports/wczt_pages"
LIB = f"{REP}/library"
pages = json.load(open(f"{REP}/all_pages.json"))
names = {x["idx"]: x.get("name", "") for x in pages}
files = sorted(f for f in os.listdir(LIB) if f.endswith(".png"))
hdrmagic_bad, open_bad, transp, blank = [], [], [], []
md5c = collections.defaultdict(list)
sizes = collections.Counter()
rows = []
total = 0
for f in files:
    p = os.path.join(LIB, f)
    b = open(p, "rb").read()
    total += len(b)
    md5 = hashlib.md5(b).hexdigest()
    md5c[md5].append(f)
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        hdrmagic_bad.append(f)
    try:
        im = Image.open(p)
        im.load()
    except Exception as e:
        open_bad.append((f, str(e)[:40]))
        rows.append((f, f[:5], names.get(int(f[:5]), ""), len(b), md5, "", "", "open_fail"))
        continue
    dims = f"{im.size[0]}x{im.size[1]}"
    sizes[dims] += 1
    alpha = ""
    tag = "ok"
    if im.mode in ("RGBA", "LA", "PA"):
        lo, hi = im.convert("RGBA").getchannel("A").getextrema()
        alpha = f"{lo}-{hi}"
        if hi == 0:
            transp.append(f)
            tag = "transparent"
    g = im.convert("L").resize((64, 64))
    px = list(g.getdata())
    ink = sum(1 for v in px if v < 235) / len(px)
    if ink < 0.005 and tag == "ok":
        blank.append((f, round(ink, 4)))
    rows.append((f, f[:5], names.get(int(f[:5]), ""), len(b), md5, dims, alpha, tag))

import csv
with open(f"{REP}/library_manifest.csv", "w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["file", "idx", "name", "bytes", "md5", "dims", "alpha", "status"])
    for r in rows:
        w.writerow(r)

dups = {k: v for k, v in md5c.items() if len(v) > 1}
audit = {
    "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "files": len(files),
    "missing_idx": [i for i in sorted(names) if not os.path.isfile(f"{LIB}/{i:05d}.png")],
    "total_bytes": total,
    "total_gb": round(total / 2**30, 2),
    "median_bytes": sorted(os.path.getsize(os.path.join(LIB, f)) for f in files)[len(files) // 2],
    "png_header_bad": hdrmagic_bad,
    "open_failed": open_bad,
    "transparent": transp,
    "transparent_count": len(transp),
    "near_blank": blank,
    "md5_unique": len(md5c),
    "duplicate_files": sum(len(v) for v in dups.values()),
    "duplicate_groups": len(dups),
    "top_duplicate_groups": sorted(((k, len(v), v[:3]) for k, v in dups.items()), key=lambda x: -x[1])[:5],
    "dims": dict(sizes.most_common(10)),
}
json.dump(audit, open(f"{REP}/audit_library.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("files", len(files), "缺失", len(audit["missing_idx"]), "总 %.2f GB" % audit["total_gb"],
      "中位", audit["median_bytes"], "PNG头坏", len(hdrmagic_bad), "打不开", len(open_bad),
      "全透明", len(transp), "近空白", len(blank), "md5唯一", len(md5c), "重复文件", audit["duplicate_files"])
print("尺寸", audit["dims"])
print("透明样例", transp[:5], "空白", blank[:5])
