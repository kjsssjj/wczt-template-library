# -*- coding: utf-8 -*-
"""重新登录 wcztnew.com 并刷新 storage_state（headless）。
账号密码从环境变量 WC_USER / WC_PASS 读取，不写入仓库。
登录后必须等 9 秒再保存 state，否则只存到 3.4KB 的过期态（大键还没写进 localStorage）。
"""
import os, sys, shutil
from playwright.sync_api import sync_playwright

USER = os.environ.get("WC_USER")
PASS = os.environ.get("WC_PASS")
if not USER or not PASS:
    sys.exit("缺少环境变量 WC_USER / WC_PASS")

STATE = os.environ.get("WC_STATE", "/opt/playwright-web/state/wcztnew_live.json")
BAK = os.environ.get("WC_STATE_BAK", "/opt/playwright-web/state/wcztnew_live.expired.json")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
    pg = ctx.new_page()
    pg.goto("https://wcztnew.com/#/login", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(3500)
    pg.evaluate("""([u, pw]) => {
      function setv(el, v){ const d = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; d.call(el, v); el.dispatchEvent(new Event('input', {bubbles:true})); el.dispatchEvent(new Event('change', {bubbles:true})); }
      setv(document.querySelector('input[placeholder="请输入账号"]'), u);
      setv(document.querySelector('input[placeholder="请输入密码"]'), pw);
    }""", [USER, PASS])
    pg.wait_for_timeout(400)
    pg.locator("button.submit-btn").first.click()
    for _ in range(30):
        if "#/login" not in pg.url:
            break
        pg.wait_for_timeout(1000)
    print("URL:", pg.url, flush=True)
    if "#/login" in pg.url:
        raise RuntimeError("登录未成功")
    pg.wait_for_timeout(9000)
    print("LS_KEYS", pg.evaluate("Object.keys(localStorage).length"), flush=True)
    if os.path.exists(STATE) and not os.path.exists(BAK):
        shutil.copy2(STATE, BAK)
    ctx.storage_state(path=STATE)
    print("STATE_SAVED", os.path.getsize(STATE), flush=True)
    b.close()
