"""Run through the real tailnet ingress in a disposable browser."""

from playwright.sync_api import sync_playwright, expect
import sys

url = sys.argv[1]
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1512, "height": 960})
    page.set_default_timeout(35000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    expect(page.locator("#code")).to_contain_text("FFMA", timeout=30000)
    page.locator("#code .link").filter(has_text="FFMA").first.click()
    page.locator("#code .on").first.wait_for()
    page.click("[data-view=ptx]")
    assert "sm_120a" in page.inner_text("#code")
    page.click("[data-view=live]")
    assert "GPR" in page.inner_text("#code")
    page.click("[data-view=sass]")
    page.click("[data-action=trace]")
    expect(page.locator("#output")).to_contain_text("PASS", timeout=30000)
    print("SAXPY", page.inner_text("#output")[:320], flush=True)
    assert page.locator(".event").count() == 8
    page.screenshot(path="/tmp/cuda-lab-browser-test.png")
    page.uncheck("#fma")
    page.click("[data-action=compile]")
    expect(page.locator("#code")).to_contain_text("FMUL", timeout=30000)
    assert "FADD" in page.inner_text("#code")
    page.check("#fma")
    page.select_option("#lesson", "warps")
    page.click("[data-action=run]")
    expect(page.locator(".track .warp")).to_have_count(8, timeout=30000)
    print("Warp probes", page.inner_text("#output")[:160], flush=True)
    page.select_option("#lesson", "lanes")
    page.click("[data-action=run]")
    expect(page.locator(".lanes div")).to_have_count(32, timeout=30000)
    assert "4 个 32 B 地址段" in page.inner_text("#output")
    print("32 lanes, 4 sectors")
    page.select_option("#lesson", "rmsnorm")
    page.click("[data-action=run]")
    expect(page.locator("#output")).to_contain_text("PASS", timeout=30000)
    print("RMSNorm", page.inner_text("#output"), flush=True)
    page.click("#coach")
    page.fill("#question", "请根据我当前实验输出，简短解释这个误差数字。")
    page.click("#ask")
    expect(page.locator("#ask")).to_be_enabled(timeout=100000)
    answer = page.inner_text("#answer")
    print("Local tutor", answer[:330], flush=True)
    assert len(answer) > 12 and "未能回答" not in answer
    assert not errors, errors
    browser.close()
