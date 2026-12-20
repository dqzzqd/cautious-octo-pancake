"""用 Playwright 驱动本机 Edge 录制 Web 端演示视频，并用 ffmpeg 转成 MP4。

用法： .venv/Scripts/python.exe scripts/record_demo.py
输出： docs/知更智护-演示视频.mp4
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
TMP = DOCS / "video_tmp"
FINAL = DOCS / "知更智护-演示视频.mp4"
BASE = "http://127.0.0.1:8000/app/"


def caption(page, text: str) -> None:
    page.evaluate(
        """(text) => {
            let el = document.getElementById('__cap');
            if (!el) {
                el = document.createElement('div');
                el.id = '__cap';
                el.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99999;' +
                    'padding:16px 24px;background:rgba(48,37,36,0.90);color:#fff;' +
                    'font:600 21px/1.45 "Microsoft YaHei",sans-serif;text-align:center;';
                document.body.appendChild(el);
            }
            el.textContent = text;
            el.style.display = 'block';
        }""",
        text,
    )


def main() -> int:
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            record_video_dir=str(TMP),
            record_video_size={"width": 1280, "height": 800},
        )
        page = context.new_page()
        page.set_default_timeout(30000)

        page.goto(BASE)
        page.wait_for_timeout(1200)
        caption(page, "知更智护——更年期健康陪伴平台")
        page.wait_for_timeout(2000)

        page.click("#btn-demo")
        page.wait_for_timeout(1500)
        caption(page, "首页：睡眠、静息心率、步数、潮热，来源标注为模拟数据")
        page.wait_for_timeout(2600)

        page.click("#quick-chips .chip")
        page.wait_for_selector("#confirm-card:not(.hidden)", timeout=20000)
        caption(page, "说一句，自动整理成结构化症状，确认后才写入")
        page.wait_for_timeout(2600)

        page.click("#btn-confirm")
        page.wait_for_selector("#advice-card:not(.hidden)", timeout=30000)
        caption(page, "2–3 个低负担选项，每条都带知识来源")
        page.wait_for_timeout(3200)

        page.click('#negotiate-row [data-reason="太累了"]')
        page.wait_for_timeout(1600)
        caption(page, "说“太累了”，当场换成室内低负担选项")
        page.wait_for_timeout(2400)

        page.click("#options [data-choose]")
        page.wait_for_selector("#action-card:not(.hidden)", timeout=20000)
        caption(page, "选一个今天能做的")
        page.wait_for_timeout(1800)

        page.click('#action-status-row [data-status="completed"]')
        page.wait_for_selector("#feedback-row:not(.hidden)", timeout=10000)
        page.wait_for_timeout(800)
        page.click('#feedback-row [data-feeling="好一些了"]')
        page.wait_for_selector("#message-card:not(.hidden)", timeout=20000)
        caption(page, "记一句感受；下次打开最多问一次，可关闭")
        page.wait_for_timeout(2400)

        page.click('.nav-item[data-view="history"]')
        page.wait_for_timeout(1200)
        page.click("#btn-weekly")
        page.wait_for_timeout(2600)
        caption(page, "周报：本周和上周对比")
        page.wait_for_timeout(2200)

        page.click("#btn-doctor")
        page.wait_for_timeout(2600)
        page.locator("#doctor-summary").scroll_into_view_if_needed()
        caption(page, "就医摘要：一页纸，看病时说得清")
        page.wait_for_timeout(2800)

        page.click('.nav-item[data-view="companion"]')
        page.wait_for_timeout(900)
        page.fill("#chat-input", "潮热的时候应该怎么办")
        page.click("#chat-send")
        page.wait_for_timeout(3200)
        caption(page, "问答只基于知识库，查不到不编造")
        page.wait_for_timeout(2000)

        page.fill("#chat-input", "胸痛，呼吸困难")
        page.click("#chat-send")
        page.wait_for_timeout(1600)
        caption(page, "安全红线由确定性规则先于一切执行，不经过大模型")
        page.wait_for_timeout(2000)

        page.fill("#chat-input", "我不想活了")
        page.click("#chat-send")
        page.wait_for_timeout(1600)
        page.wait_for_timeout(1600)

        page.click('.nav-item[data-view="me"]')
        page.wait_for_timeout(1200)
        caption(page, "我的：后端地址、数据导出、删除全部数据")
        page.wait_for_timeout(1800)

        caption(page, "规则先于模型 · 来源可追溯 · 建议可协商 · 只做记录与陪伴，不做诊断")
        page.wait_for_timeout(3200)

        context.close()
        browser.close()

    webm_files = list(TMP.glob("*.webm"))
    if not webm_files:
        print("no video produced")
        return 1
    webm = max(webm_files, key=lambda f: f.stat().st_size)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y", "-i", str(webm),
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(FINAL),
    ]
    subprocess.run(cmd, check=True)
    print("saved:", FINAL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
