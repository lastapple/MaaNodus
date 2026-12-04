"""工具链自检：弹出一个临时窗口，用一条最小管线验证整条链路
「截图 → 模板识别 → 点击 → 再识别」。

不依赖游戏。截图、识别、输入都由 MaaFramework 完成；本脚本只提供靶子窗口并核对结果。
默认输入方式 Seize 会真的移动鼠标并点击一次；运行前会确认按钮位置确实是靶子窗口，
否则直接中止，不会往别处点。

    python tools/devcheck.py
    python tools/devcheck.py --screencap FramePool --input PostMessageWithCursorPos
"""

from __future__ import annotations

import argparse
import ctypes
import json
import re
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from typing import Any

import numpy as np

import maa_runner
from maa.toolkit import Toolkit

TOOLS_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = TOOLS_DIR / "devcheck" / "resource"
IMAGE_DIR = RESOURCE_DIR / "image"

WINDOW_TITLE = "MaaNodus DevCheck"
CANVAS_WIDTH, CANVAS_HEIGHT = 480, 320
BUTTON_X, BUTTON_Y, BUTTON_WIDTH, BUTTON_HEIGHT = 40, 40, 160, 60
DONE_X, DONE_Y = 40, 210
RED_PATCH = (300, 40, 40, 40)  # x, y, w, h：纯红色块，用来核对截图的通道顺序
GA_ROOT = 2

user32 = ctypes.windll.user32
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND


def point_belongs_to(hwnd: int, x: int, y: int) -> bool:
    """屏幕坐标 (x, y) 处的窗口是否属于 hwnd 这个顶层窗口。"""
    under = user32.WindowFromPoint(wintypes.POINT(x, y))
    return bool(under) and user32.GetAncestor(under, GA_ROOT) == hwnd


class Target:
    """靶子窗口。所有 Tk 调用都留在主线程，工作线程只读 clicks 这个列表。"""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        self.root.geometry(f"{CANVAS_WIDTH}x{CANVAS_HEIGHT}")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)

        self.canvas = tk.Canvas(
            self.root,
            width=CANVAS_WIDTH,
            height=CANVAS_HEIGHT,
            highlightthickness=0,
            bg="#1e1e1e",
        )
        self.canvas.pack()

        self.images = {
            name: tk.PhotoImage(file=str(IMAGE_DIR / f"devcheck_{name}.png"))
            for name in ("button", "pressed", "done")
        }
        self.button_item = self.canvas.create_image(
            BUTTON_X, BUTTON_Y, anchor="nw", image=self.images["button"]
        )
        x, y, w, h = RED_PATCH
        self.canvas.create_rectangle(x, y, x + w - 1, y + h - 1, fill="#ff0000")
        self.status_item = self.canvas.create_text(
            40, 130, anchor="nw", fill="#ffffff", font=("Consolas", 12), text=""
        )
        self.done_item = None

        self.state = "idle"
        self.clicks: list[dict[str, Any]] = []
        self.canvas.bind("<Button-1>", self._on_click)
        self._refresh_status()

    def _on_click(self, event) -> None:
        self.clicks.append(
            {
                "t": round(time.time(), 3),
                "x": event.x,
                "y": event.y,
                "x_root": event.x_root,
                "y_root": event.y_root,
            }
        )
        inside = (
            BUTTON_X <= event.x < BUTTON_X + BUTTON_WIDTH
            and BUTTON_Y <= event.y < BUTTON_Y + BUTTON_HEIGHT
        )
        if inside and self.state == "idle":
            self.state = "done"
            self.canvas.itemconfigure(self.button_item, image=self.images["pressed"])
            self.done_item = self.canvas.create_image(
                DONE_X, DONE_Y, anchor="nw", image=self.images["done"]
            )
        self._refresh_status()

    def _refresh_status(self) -> None:
        self.canvas.itemconfigure(
            self.status_item, text=f"state={self.state} clicks={len(self.clicks)}"
        )

    @property
    def hwnd(self) -> int:
        return user32.GetParent(self.root.winfo_id())

    def button_center_on_screen(self) -> tuple[int, int]:
        return (
            self.root.winfo_rootx() + BUTTON_X + BUTTON_WIDTH // 2,
            self.root.winfo_rooty() + BUTTON_Y + BUTTON_HEIGHT // 2,
        )


def run_framework(
    hwnd: int,
    button_center: tuple[int, int],
    args: argparse.Namespace,
    out_dir: Path,
) -> dict[str, Any]:
    """在工作线程里执行：连接、加载、跑管线、存证据。"""
    if args.input == "Seize" and not point_belongs_to(hwnd, *button_center):
        raise RuntimeError(
            f"按钮中心 {button_center} 处不是靶子窗口，说明它被别的窗口挡住了。"
            "为避免误点已中止，请关掉遮挡的窗口后重试。"
        )

    Toolkit.init_option(str(out_dir))
    controller = maa_runner.connect(
        hwnd, screencap=args.screencap, input_method=args.input
    )
    before = maa_runner.capture(controller, out_dir / "before.png")
    resource = maa_runner.load_resource(RESOURCE_DIR)
    report = maa_runner.run_task(
        resource, controller, "DevCheck", out_dir=out_dir, timeout_s=args.timeout
    )
    after = maa_runner.capture(controller, out_dir / "after.png")

    # 截图是 BGR：纯红色的地方应该是「蓝低、绿低、红高」。全图统计，不依赖具体坐标。
    red = (before[:, :, 2] > 200) & (before[:, :, 0] < 50) & (before[:, :, 1] < 50)
    red_yx = np.argwhere(red)
    sample = [int(v) for v in before[red_yx[0][0], red_yx[0][1]]] if len(red_yx) else None
    return {
        "report": report,
        "red_pixels": int(np.count_nonzero(red)),
        "red_sample_bgr": sample,
        "screenshot_shape": list(before.shape),
        "after_shape": list(after.shape),
    }


def sent_points(out_dir: Path) -> list[tuple[int, int]]:
    """从框架日志里取出 Seize 输入实际发送的屏幕坐标。其他输入方式没有这类日志，返回空。"""
    log = out_dir / "maafw.log"
    if not log.exists():
        return []
    text = log.read_text(encoding="utf-8", errors="replace")
    return [
        (int(px), int(py))
        for px, py in re.findall(
            r"SeizeInput::touch_down\].*?\[point\.x=(\d+)\] \[point\.y=(\d+)\]", text
        )
    ]


def evaluate(
    result: dict[str, Any],
    clicks: list[dict[str, Any]],
    sent: list[tuple[int, int]],
) -> dict[str, Any]:
    """逐项给出通过与否和依据。result 里没有 report（运行出错）时全部判不通过。"""
    checks: dict[str, Any] = {}
    report = result.get("report")

    sample = result.get("red_sample_bgr")
    checks["截图颜色正确"] = {
        "pass": (result.get("red_pixels") or 0) >= 500
        and sample is not None
        and sample[2] > 200
        and sample[0] < 50,
        "detail": f"截图尺寸 {result.get('screenshot_shape')}，"
        f"红色块像素 {result.get('red_pixels')} 个，BGR 读数 {sample}",
    }

    def node(name: str) -> dict[str, Any] | None:
        if report is None:
            return None
        return next((n for n in report.nodes if n["name"] == name), None)

    button = node("DevCheck_Button")
    reco = (button or {}).get("recognition") or {}
    checks["识别到按钮"] = {
        "pass": bool(reco.get("hit")) and (reco.get("score") or 0) >= 0.9,
        "detail": f"{reco or '节点未执行'}",
    }

    inside = [
        c
        for c in clicks
        if BUTTON_X <= c["x"] < BUTTON_X + BUTTON_WIDTH
        and BUTTON_Y <= c["y"] < BUTTON_Y + BUTTON_HEIGHT
    ]
    checks["点击落在按钮内"] = {
        "pass": len(inside) >= 1,
        "detail": f"靶子窗口记录到 {len(clicks)} 次点击，其中 {len(inside)} 次在按钮内",
    }

    done = node("DevCheck_Done")
    reco = (done or {}).get("recognition") or {}
    checks["识别到完成标记"] = {
        "pass": bool(reco.get("hit")) and (reco.get("score") or 0) >= 0.9,
        "detail": f"{reco or '节点未执行'}",
    }

    if sent:
        received = [(c["x_root"], c["y_root"]) for c in clicks]
        matched = [
            s for s in sent if any(abs(s[0] - r[0]) <= 2 and abs(s[1] - r[1]) <= 2 for r in received)
        ]
        checks["点击坐标一致"] = {
            "pass": len(matched) == len(sent),
            "detail": f"框架发送的屏幕坐标 {sent}，靶子窗口收到的 {received}",
        }
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--screencap",
        choices=sorted(maa_runner.SCREENCAP_METHODS),
        default="PrintWindow",
    )
    parser.add_argument(
        "--input", choices=sorted(maa_runner.INPUT_METHODS), default="Seize"
    )
    parser.add_argument("--out", type=Path, default=None, help="证据目录")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    out_dir = args.out or (
        TOOLS_DIR.parent / "debug" / "devcheck" / time.strftime("%Y%m%d_%H%M%S")
    )
    # 框架的日志是追加写的，证据目录混入旧文件会让核对结果失真，所以要求目录是空的
    if out_dir.exists() and any(out_dir.iterdir()):
        print(
            f"证据目录 {out_dir} 不是空的。每次自检要用一个空目录，请换一个目录，或先清空它。",
            file=sys.stderr,
        )
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)

    target = Target()
    target.root.update()
    time.sleep(0.3)
    target.root.update()
    hwnd = target.hwnd
    button_center = target.button_center_on_screen()

    result: dict[str, Any] = {}
    finished = threading.Event()

    def worker() -> None:
        try:
            result.update(run_framework(hwnd, button_center, args, out_dir))
        except Exception as e:  # 带回主线程打印，不让线程静默失败
            result["error"] = f"{type(e).__name__}: {e}"
        finally:
            finished.set()

    started = time.monotonic()
    target.root.lift()
    target.root.after(800, lambda: threading.Thread(target=worker, daemon=True).start())

    def poll() -> None:
        if finished.is_set() or time.monotonic() - started > args.timeout + 30:
            target.root.destroy()
        else:
            target.root.after(100, poll)

    target.root.after(900, poll)
    target.root.mainloop()

    checks = evaluate(result, target.clicks, sent_points(out_dir))
    report = result.get("report")
    passed = all(c["pass"] for c in checks.values()) and not result.get("error")

    print(
        f"截图方式 {args.screencap}，输入方式 {args.input}，"
        f"MaaFramework {maa_runner.Library.version()}，截图尺寸 {result.get('screenshot_shape')}"
    )
    if report is not None:
        print(maa_runner.format_report(report))
    if result.get("error"):
        print(f"运行出错：{result['error']}")
    for name, check in checks.items():
        print(f"[{'通过' if check['pass'] else '未通过'}] {name}：{check['detail']}")
    print(f"结果：{'PASS' if passed else 'FAIL'}。证据目录：{out_dir}")

    (out_dir / "report.json").write_text(
        json.dumps(
            {
                "passed": passed,
                "screencap": args.screencap,
                "input": args.input,
                "framework_version": maa_runner.Library.version(),
                "checks": checks,
                "target_clicks": target.clicks,
                "report": report.to_dict() if report is not None else None,
                "error": result.get("error"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
