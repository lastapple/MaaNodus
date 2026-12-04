"""无界面运行器：把 MaaFw 的 Python 接口包成几个函数，供 run_task.py 和 devcheck.py 共用。

这里只写胶水：找窗口、连接、加载资源、执行任务、保存证据。
截图、识别、输入全部由 MaaFramework 完成，本文件不自行实现其中任何一项。

接口依据 MaaFw 5.16.1 的 maa.controller / maa.resource / maa.tasker / maa.toolkit。
"""

from __future__ import annotations

import json
import re
import struct
import time
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from maa.controller import Win32Controller
from maa.define import (
    LoggingLevelEnum,
    MaaWin32InputMethodEnum,
    MaaWin32ScreencapMethodEnum,
)
from maa.library import Library
from maa.resource import Resource
from maa.tasker import Tasker
from maa.toolkit import Toolkit

# 名字 -> 框架枚举值。新增方式前先查 MaaFramework 文档「2.4 控制方法」。
SCREENCAP_METHODS = {
    "PrintWindow": MaaWin32ScreencapMethodEnum.PrintWindow,
    "FramePool": MaaWin32ScreencapMethodEnum.FramePool,
    "GDI": MaaWin32ScreencapMethodEnum.GDI,
    "DXGI_DesktopDup_Window": MaaWin32ScreencapMethodEnum.DXGI_DesktopDup_Window,
    "ScreenDC": MaaWin32ScreencapMethodEnum.ScreenDC,
}

INPUT_METHODS = {
    "Seize": MaaWin32InputMethodEnum.Seize,
    "PostMessageWithCursorPos": MaaWin32InputMethodEnum.PostMessageWithCursorPos,
    "SendMessageWithCursorPos": MaaWin32InputMethodEnum.SendMessageWithCursorPos,
    "PostMessage": MaaWin32InputMethodEnum.PostMessage,
    "None": MaaWin32InputMethodEnum.Null,
}


@dataclass
class TaskReport:
    """一次任务执行的结果。nodes 是框架返回的逐节点明细。"""

    entry: str
    success: bool
    timed_out: bool
    elapsed_s: float
    framework_version: str
    nodes: list[dict[str, Any]]
    out_dir: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def wait_job(job, label: str, timeout_s: float) -> None:
    """等待作业结束。超时或失败就抛异常，绝不无限等待。"""
    deadline = time.monotonic() + timeout_s
    while not job.done:
        if time.monotonic() > deadline:
            raise TimeoutError(f"{label}：超过 {timeout_s:g} 秒仍未结束")
        time.sleep(0.02)
    if job.failed:
        raise RuntimeError(f"{label}：失败")


def list_windows() -> list[dict[str, Any]]:
    """列出当前所有桌面窗口（框架自带的 Toolkit.find_desktop_windows）。"""
    return [
        {
            "hwnd": int(getattr(w.hwnd, "value", w.hwnd)),
            "class_name": w.class_name,
            "window_name": w.window_name,
        }
        for w in Toolkit.find_desktop_windows()
    ]


def find_window(
    class_regex: str | None = None, title_regex: str | None = None
) -> int:
    """按类名、标题的正则找唯一窗口并返回 hwnd。匹配到 0 个或多个都报错，并列出候选。"""

    def matches(window: dict[str, Any]) -> bool:
        by_class = class_regex is None or re.search(
            class_regex, window["class_name"] or ""
        )
        by_title = title_regex is None or re.search(
            title_regex, window["window_name"] or ""
        )
        return bool(by_class) and bool(by_title)

    hits = [w for w in list_windows() if matches(w)]
    if len(hits) != 1:
        shown = "\n".join(
            f"  hwnd={w['hwnd']} class={w['class_name']!r} title={w['window_name']!r}"
            for w in hits
        )
        raise LookupError(
            f"匹配到 {len(hits)} 个窗口，需要恰好 1 个：\n{shown or '  （无）'}"
            "\n用 --list-windows 查看全部窗口。"
        )
    return hits[0]["hwnd"]


def connect(
    hwnd: int, *, screencap: str = "PrintWindow", input_method: str = "Seize"
) -> Win32Controller:
    """创建 Win32 控制器并连接到窗口。截图保持原始分辨率，不做缩放。"""
    controller = Win32Controller(
        hwnd,
        screencap_method=SCREENCAP_METHODS[screencap],
        mouse_method=INPUT_METHODS[input_method],
        keyboard_method=INPUT_METHODS[input_method],
    )
    controller.set_screenshot_use_raw_size(True)
    wait_job(controller.post_connection(), "连接窗口", timeout_s=15)
    return controller


def load_resource(path: Path) -> Resource:
    """加载一个资源目录（其中的 pipeline、image、model 都由框架解析）。"""
    resource = Resource()
    wait_job(resource.post_bundle(str(path)), f"加载资源 {path}", timeout_s=60)
    if not resource.loaded:
        raise RuntimeError(f"加载资源 {path}：框架报告资源不可用")
    return resource


def capture(controller: Win32Controller, path: Path) -> np.ndarray:
    """截一张图，存成 PNG，并返回 BGR 数组。"""
    job = controller.post_screencap()
    wait_job(job, "截图", timeout_s=15)
    image = job.get()
    save_png(image, path)
    return image


def run_task(
    resource: Resource,
    controller: Win32Controller,
    entry: str,
    *,
    out_dir: Path,
    pipeline_override: dict[str, Any] | None = None,
    timeout_s: float = 120.0,
) -> TaskReport:
    """执行一条任务，把识别可视化、出错截图和结果摘要都写进 out_dir。"""
    out_dir.mkdir(parents=True, exist_ok=True)

    tasker = Tasker()
    tasker.set_log_dir(str(out_dir))
    tasker.set_save_draw(True)
    tasker.set_save_on_error(True)
    # 框架的完整日志写在 out_dir 里，控制台只留警告以上，避免刷屏
    tasker.set_stdout_level(LoggingLevelEnum.Warn)
    if not tasker.bind(resource, controller):
        raise RuntimeError("Tasker 绑定资源和控制器失败")

    started = time.monotonic()
    job = tasker.post_task(entry, pipeline_override or {})
    timed_out = False
    while not job.done:
        if time.monotonic() - started > timeout_s:
            timed_out = True
            tasker.post_stop()
            wait_job(job, "停止任务", timeout_s=10)
            break
        time.sleep(0.05)

    detail = job.get()
    report = TaskReport(
        entry=entry,
        success=(not timed_out) and bool(job.succeeded),
        timed_out=timed_out,
        elapsed_s=round(time.monotonic() - started, 2),
        framework_version=Library.version(),
        nodes=[_node_summary(node) for node in detail.nodes],
        out_dir=str(out_dir),
    )
    (out_dir / "summary.json").write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def format_report(report: TaskReport) -> str:
    """把结果摘要排成便于贴进对话的几行文字。"""
    lines = [
        f"任务 {report.entry}：{'成功' if report.success else '失败'}，"
        f"耗时 {report.elapsed_s:g} 秒，MaaFramework {report.framework_version}"
    ]
    for node in report.nodes:
        reco = node["recognition"] or {}
        action = node["action"] or {}
        hit = "命中" if reco.get("hit") else "未命中"
        score = reco.get("score")
        score_text = f" score={score}" if score is not None else ""
        lines.append(
            f"  节点 {node['name']}：识别 {reco.get('algorithm')} {hit}{score_text}；"
            f"动作 {action.get('type')} "
            f"{'成功' if action.get('success') else '未成功'}"
        )
    lines.append(f"  证据目录：{report.out_dir}")
    return "\n".join(lines)


def save_png(bgr: np.ndarray, path: Path) -> None:
    """把 BGR 数组写成 PNG，不引入额外的图像库。"""
    rgb = np.ascontiguousarray(bgr[:, :, :3])[:, :, ::-1]
    height, width, _ = rgb.shape
    # 每行行首加一个过滤方式字节 0
    raw = np.zeros((height, width * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = rgb.reshape(height, width * 3)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw.tobytes(), 6))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _node_summary(node) -> dict[str, Any]:
    recognition = node.recognition
    action = node.action
    return {
        "name": node.name,
        "completed": node.completed,
        "recognition": None if recognition is None else _reco_summary(recognition),
        "action": None
        if action is None
        else {"type": _action_type(action), "success": bool(action.success)},
    }


def _action_type(action) -> str:
    return str(getattr(action.action, "value", action.action))


def _reco_summary(recognition) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "hit": bool(recognition.hit),
        "algorithm": str(getattr(recognition.algorithm, "value", recognition.algorithm)),
    }
    if recognition.box is not None:
        box = recognition.box
        summary["box"] = [box.x, box.y, box.w, box.h]
    score = getattr(recognition.best_result, "score", None)
    if score is not None:
        summary["score"] = round(float(score), 4)
    return summary
