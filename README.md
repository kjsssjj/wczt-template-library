# wczt-template-library — 旺财作图（wcztnew.com）全量模板出图库

源站菜单核对：6,746 个模板条目，新增蒙古 5 条、美股 1 条、其他模板 1 条（06739–06745）。原有编号保留。图库现有 6,746 张 PNG，通过验图 6,744 张；未通过编号为 [1078, 5523]。

## 归档历史

用真实浏览器（Playwright / Chromium）遍历 `https://wcztnew.com/` 全部 **6739** 个模板，
逐页填入测试文本 → 点「保存图片」→ 下载导出的 PNG 并落盘归档。

## 成果

- `library/`：**6739 张 PNG**，`00001.png` … `06739.png`，共 **3.78 GB**
  - 尺寸：主流 `1300×2819`（4118 张），其余同宽、高度 2650–3072
  - 中位 461 KB，范围 7 KB – 6.0 MB
- `library_manifest.csv`：6739 行，`file,idx,name,bytes,md5`（可离线核对每一张）
- `all_pages.json`：模板索引，含 `idx / name / tile / route`
- `audit_library.json`：全量审计结果（坏图 0、缺图 0、近空白 1、唯一 md5 5249）
- `render_library.json`：每页出图记录（ok / size / md5）
- `REPORT.md`：抓取与出图的完整过程记录（含踩坑与根因分析）

## 审计结论

| 项目 | 结果 |
| --- | --- |
| 文件数 | 6739 / 6739（缺 0） |
| PNG 头合法 | 6739 / 6739 |
| Pillow 全量打开 | 0 失败 |
| 总大小 | 3.78 GB |
| md5 唯一 | 5249（重复文件 1490） |
| 近空白图 | 1 张（`01560.png`「回执」，模板本身白底） |

重复文件来自固定测试输入 `测试520.13`：同版式模板渲染结果完全一致（最大一组「建设回单」
879 张同 md5），不是下载错乱。

## 抓取方法

- 平台：自建 Playwright 控制台（`POST /api/run` 传 Python 脚本，服务端起 Chromium 执行）
- 流程：`goto https://wcztnew.com/#<route>` → 等可见 `textarea` → 填值并派 `input` 事件 →
  点 `button:has-text('保存图片')` → `expect_download` 存盘
- 断点续跑：**按磁盘校验**（> 5 KB + Pillow 能打开 + RGBA alpha 不全 0 才算有效）才跳过；旧版「文件存在即跳过」已废弃
- 并发实测（4 核宿主）：**10 页/块 × 5 路 ≈ 12 张/分钟** 最优；10 路反而降到 6 张/分钟
- 失败自动补跑：主轮结束后补跑驱动扫盘算缺图，最多 4 轮，直到缺 0

### 关键坑（都已修）

1. 登录态（storage_state）约 24 小时过期 → 页面全落 `#/login`，表现为 textarea 数 0、100% 超时；
   重登后必须等 9 秒再 `storage_state()`，否则只存到 3.4 KB 的过期态
2. `playwright-web` 的 systemd `TasksMax=512` 被多路浏览器打满 →
   `pthread_create: Resource temporarily unavailable`；需提到 `8192`
3. `/api/run` 的 `timeout_s` 硬上限 600 → 慢页整块作废；放宽到 1800 并把块降到 10 页
4. 反复 kill 驱动会在服务端留下占满信号量槽的僵死 run，吞吐骤降；要改参数先重启服务再起
5. 「单浏览器 + 多标签异步」不可行：该站按会话串行渲染，并发一高 `goto` 全部超时

## 脚本

- `scripts/wcztnew_renders_v2.py` + `scripts/crawl_wczt_library_v2_driver.py`：**现行版**出图/补跑（等渲染完成、`.part` 校验后入库、按磁盘状态断点、结束时重建全量记录、有坏页退出码 1）
- `scripts/audit_library_v2.py`：全量审计（大小 / PNG 头 / 解码 / alpha 全透明 / 墨量 / md5 去重 / 尺寸）
- `scripts/rebuild_render_library.py`：只按磁盘重建 `render_library.json` + 汇总
- `scripts/wcztnew_relogin.py`：重新登录并刷新 storage_state（账号密码从环境变量 `WC_USER` / `WC_PASS` 读）
- `scripts/crawl_wczt_library_driver.py` / `wcztnew_library_chunk.py` / `crawl_wczt_library_fix_driver.py` / `wcztnew_library_fix_chunk.py`：旧版（已废弃，文件头有说明）
- `scripts/wcztnew_library_async.py`：单浏览器多标签实验版（实测不可行，留作记录）

数据文件：`library/`（6739 张，5.28 GB）、`library_manifest.csv`、`audit_library.json`、`render_library.json`、`render_library_summary.json`、`e2e_verify.txt`。

脚本依赖 `playwright`，运行前需有 `state/wcztnew_live.json` 登录态与 `all_pages.json`。

## 声明

本仓库仅归档公开页面的导出结果与抓取脚本，用于模板结构研究/测试；模板版权归原站所有。
