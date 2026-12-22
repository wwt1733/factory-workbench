"""Smoke-test both live FastAPI and a self-contained replay. Run as python -m tests.browser_walkthrough."""

import argparse
import os
import socket
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import expect, sync_playwright

import app
from review.store import Reviews


@contextmanager
def server():
    with TemporaryDirectory() as here, socket.socket() as sock:
        app.db = Reviews(Path(here) / "demo.db")
        sock.bind(("127.0.0.1", 0))
        config = uvicorn.Config(app.app, log_level="warning")
        svc = uvicorn.Server(config)
        worker = Thread(target=svc.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(120):
                if svc.started:
                    break
                time.sleep(0.1)
            assert svc.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            svc.should_exit = True
            worker.join(timeout=8)


def walk(browser, url, path, mobile):
    page = browser.new_page(
        viewport={"width": 390, "height": 844} if mobile else {"width": 1440, "height": 1000},
        locale="zh-CN",
    )
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    offline = url.startswith("file:")

    def snap(name):
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), name
        assert page.locator("#message").text_content() == ""
        if path:
            suffix = ("-mobile" if mobile else "") + ("-offline" if offline else "")
            page.screenshot(path=path / (name + suffix + ".png"), full_page=True)

    page.goto(url)
    expect(page.locator(".lane")).to_have_count(3, timeout=20000)
    snap("plan")
    page.locator('[data-mode="baseline"]').click()
    expect(page.locator('[data-mode="baseline"]')).to_have_class("on")
    page.select_option("#down", "0")
    expect(page.locator(".track .down")).to_have_count(0)
    page.select_option("#weight", "8")
    expect(page.locator(".lane")).to_have_count(3)
    page.locator('[data-mode="optimized"]').click()
    page.locator('nav a[href="#delivery"]').click()
    expect(page.locator("#rowcount")).to_contain_text("230")
    page.select_option("#depot", "GZ")
    page.select_option("#outcome", "late")
    expect(page.locator("#rowcount")).to_contain_text("18")
    snap("delivery")
    with page.expect_download() as info:
        page.locator("#csv").click()
    assert len(info.value.path().read_text("utf-8-sig").splitlines()) == 231
    page.select_option("#day", "10")
    expect(page.locator("#rowcount")).not_to_contain_text("230")
    page.locator('nav a[href="#quality"]').click()
    expect(page.locator("[data-id]")).to_have_count(6)
    snap("quality")
    if mobile:
        page.set_viewport_size({"width": 320, "height": 760})
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        page.set_viewport_size({"width": 390, "height": 844})
    wanted = page.locator("[data-id]").first.get_attribute("data-id")
    page.locator("[data-id]").first.click()
    expect(page.locator("#batch")).to_have_value(wanted)
    page.locator("#reviewform button").click()
    expect(page.locator("#history form")).to_have_count(1)
    expect(page.locator(".trace").first).to_contain_text("score_lot")
    page.locator('[name="note"]').fill("等待二次抽检")
    page.locator('[value="accepted"]').click()
    expect(page.locator(".review").first).to_contain_text("已采纳")
    snap("review")
    page.reload()
    if offline:
        expect(page.locator(".review")).to_have_count(0)
    else:
        expect(page.locator(".review").first).to_contain_text("等待二次抽检")
    page.locator('nav a[href="#stock"]').click()
    expect(page.locator("[data-step]")).to_have_count(8)
    expect(page.locator(".card strong").first).to_have_text("21 件")
    snap("stock")
    for i, amount, status in [
        (0, 30, 200),
        (1, 21, 200),
        (2, 21, 200),
        (3, 21, 409),
        (4, 21, 409),
        (5, 30, 200),
        (6, 30, 200),
        (7, 30, 200),
    ]:
        page.locator(f'[data-step="{i}"]').click()
        expect(page.locator(".card strong").first).to_have_text(f"{amount} 件")
        expect(page.locator(".card strong").last).to_have_text(str(status))
    expect(page.locator("#stocknote")).to_contain_text("已释放")
    page.locator("summary").click()
    expect(page.locator("pre")).to_contain_text('"cancelled": true')
    assert not errors, errors
    page.close()
    print("PASS", "replay" if offline else "server", "mobile" if mobile else "desktop", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", type=Path)
    parser.add_argument("--screens", type=Path)
    args = parser.parse_args()
    if args.screens:
        args.screens.mkdir(exist_ok=True, parents=True)
    os.environ.pop("WORKBENCH_OLLAMA", None)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("WORKBENCH_BROWSER"), headless=True
        )
        try:
            for mobile in (False, True):
                with server() as url:
                    walk(browser, url, args.screens, mobile)
                if args.demo:
                    walk(browser, args.demo.resolve().as_uri(), args.screens, mobile)
        finally:
            browser.close()
