"""命令行入口：无界面地跑一条任务或截一张图，并把证据存盘。

截图、识别、输入全部交给 MaaFramework，这里只负责传参和落盘。
常用写法见 README「开发」一节。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import maa_runner

REPO_ROOT = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list-windows", action="store_true", help="列出所有桌面窗口后退出"
    )
    parser.add_argument("--task", metavar="ENTRY", help="要执行的入口节点名")
    parser.add_argument(
        "--screenshot-only",
        action="store_true",
        help="只截一张图存到 --out 目录，不执行任务",
    )
    parser.add_argument(
        "--check-resource",
        action="store_true",
        help="只检查 --resource 能否被框架加载，然后退出。提交前必跑",
    )
    parser.add_argument("--hwnd", type=int, help="窗口句柄")
    parser.add_argument("--window-title", metavar="REGEX", help="窗口标题的正则")
    parser.add_argument("--window-class", metavar="REGEX", help="窗口类名的正则")
    parser.add_argument(
        "--resource",
        type=Path,
        default=REPO_ROOT / "assets" / "resource",
        help="资源目录，默认 assets/resource",
    )
    parser.add_argument(
        "--screencap",
        choices=sorted(maa_runner.SCREENCAP_METHODS),
        default="PrintWindow",
        help="截图方式，默认 PrintWindow",
    )
    parser.add_argument(
        "--input",
        choices=sorted(maa_runner.INPUT_METHODS),
        default="Seize",
        help="鼠标键盘输入方式，默认 Seize",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="证据目录，默认 debug/runs/<时间戳>",
    )
    parser.add_argument(
        "--timeout", type=float, default=120.0, help="单个任务的最长执行秒数"
    )
    parser.add_argument(
        "--override", metavar="JSON", help="临时覆盖 pipeline 的 JSON 对象"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.list_windows:
        for window in maa_runner.list_windows():
            print(
                f"hwnd={window['hwnd']:<12} class={window['class_name']!r} "
                f"title={window['window_name']!r}"
            )
        return 0

    if not (args.task or args.screenshot_only or args.check_resource):
        print("需要 --task、--screenshot-only 或 --check-resource 之一。", file=sys.stderr)
        return 2

    if args.check_resource:
        try:
            resource = maa_runner.load_resource(args.resource)
        except Exception as e:
            print(f"资源 {args.resource} 加载失败：{e}", file=sys.stderr)
            return 1
        print(f"资源 {args.resource} 可以加载，节点：{resource.node_list}")
        return 0

    out_dir = args.out or REPO_ROOT / "debug" / "runs" / time.strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.hwnd is not None:
        hwnd = args.hwnd
    else:
        hwnd = maa_runner.find_window(args.window_class, args.window_title)

    maa_runner.Toolkit.init_option(str(out_dir))
    controller = maa_runner.connect(
        hwnd, screencap=args.screencap, input_method=args.input
    )
    print(f"已连接窗口 hwnd={hwnd}，分辨率 {controller.resolution}")

    if args.screenshot_only:
        maa_runner.capture(controller, out_dir / "screenshot.png")
        print(f"截图已保存：{out_dir / 'screenshot.png'}")
        return 0

    override = json.loads(args.override) if args.override else None
    resource = maa_runner.load_resource(args.resource)
    report = maa_runner.run_task(
        resource,
        controller,
        args.task,
        out_dir=out_dir,
        pipeline_override=override,
        timeout_s=args.timeout,
    )
    maa_runner.capture(controller, out_dir / "final.png")
    print(maa_runner.format_report(report))
    return 0 if report.success else 1


if __name__ == "__main__":
    sys.exit(main())
