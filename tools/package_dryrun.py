"""打包演练：在本地按 CI 的同一条命令跑一遍 tools/install.py，再检查打出来的包。

CI 的 install 工作流每次推送都会打包，推上去才发现问题太慢，所以提交前先在这里跑。
只针对 Windows x64。框架二进制取自 pip 装的 MaaFw；OCR 模型用占位文件顶替，真实的在
没有拉取的子模块里。所以这里验证的是打包脚本和包的结构，不验证 OCR 模型本身。

    python tools/package_dryrun.py

打完会把包里的框架二进制和包里的资源真实加载一次。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NOT_COPIED = shutil.ignore_patterns(
    ".git", ".venv", "debug", "__pycache__", "install", "node_modules"
)
VERSION = "v0.0.0-dryrun"


def site_packages() -> Path:
    for entry in sys.path:
        candidate = Path(entry)
        if (candidate / "maa" / "bin").is_dir():
            return candidate
    raise SystemExit("找不到 pip 装的 MaaFw，请先按 README 安装依赖")


def read_interface_version(path: Path) -> str:
    # interface.json 带注释，优先用 json-with-comments 读
    try:
        import jsonc  # type: ignore[import-not-found]

        return jsonc.load(path.open(encoding="utf-8"))["version"]
    except ImportError:
        return json.loads(path.read_text(encoding="utf-8"))["version"]


def main() -> int:
    libs = site_packages()
    with tempfile.TemporaryDirectory(prefix="maanodus_pkg_") as tmp:
        repo = Path(tmp) / "repo"
        shutil.copytree(REPO_ROOT, repo, ignore=NOT_COPIED)

        # 对应 CI 里下载到 deps 的 MaaFramework
        shutil.copytree(libs / "maa" / "bin", repo / "deps" / "bin")
        shutil.copytree(
            libs / "MaaAgentBinary", repo / "deps" / "share" / "MaaAgentBinary"
        )

        # 对应 CI 里 checkout 出来的子模块里的 OCR 模型
        ocr = repo / "assets" / "MaaCommonAssets" / "OCR" / "ppocr_v6" / "small"
        ocr.mkdir(parents=True)
        for name in ("det.onnx", "keys.txt", "rec.onnx"):
            (ocr / name).write_text("placeholder", encoding="utf-8")

        # 与 CI 同一条命令
        subprocess.run(
            [sys.executable, "install.py", VERSION, "win", "x86_64"],
            cwd=repo / "tools",
            check=True,
        )

        package = repo / "install"
        native = package / "runtimes" / "win-x64" / "native"
        checks = {
            "interface.json 版本已写入": read_interface_version(package / "interface.json") == VERSION,
            "README 和 agent 已打进包": (package / "README.md").is_file()
            and (package / "agent" / "main.py").is_file(),
            "模板的 MIT 声明已打进包": (package / "THIRD_PARTY_NOTICES.md").is_file(),
            "资源已打进包": (package / "resource" / "image" / "empty.png").is_file(),
            "框架二进制已打进包": (native / "MaaFramework.dll").is_file(),
            "AgentServer 二进制已打进包": (package / "libs" / "MaaAgentBinary").is_dir(),
        }

        # 包里的二进制和包里的资源，真实加载一次
        loaded = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools" / "run_task.py"),
                "--check-resource",
                "--resource",
                str(package / "resource"),
            ],
            env=dict(os.environ, MAAFW_BINARY_PATH=str(native)),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        checks["包里的框架能加载包里的资源"] = loaded.returncode == 0
        if loaded.returncode != 0:
            print(loaded.stderr.strip())

        for name, passed in checks.items():
            print(f"[{'通过' if passed else '未通过'}] {name}")
        print(f"结果：{'PASS' if all(checks.values()) else 'FAIL'}")
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
