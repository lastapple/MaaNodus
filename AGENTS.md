# MaaNodus 协作约定

> 每个会话自动生效。本文件规定 AI 助手在这个仓库里怎么工作。
> 用户只负责两件事：定范围（做什么、不做什么）、判断结果（对不对）。
> 最后核对：2026-12-05。事实类内容过时就改，并更新表里的核对日期。

## 1. 项目现状

《源初之结》（Nodusfall）的自动化小助手，基于 MaaFramework，非官方。

- 游戏尚未首测。官网新闻中心截至 2026-12-05 只有一条公告（科隆亮相），没有测试或招募消息。
- 仓库里**没有任何游戏任务**：`assets/interface.json` 的 `task` 是空数组，`assets/resource/` 下还没有 pipeline 目录（没有任务就没有管线目录）。
- 已有的只是工具链：无界面运行器和工具链自检，见第 5 节。

## 2. 用户定下的事

这些不讨论、不更改，也不替用户追加：

- 用 MaaFramework。流程写成 Pipeline JSON，识别用框架内置算法，界面走 `interface.json` 加官方通用 UI。
- **只做 Windows PC**（用户 2026-12-05 定）。安卓、Linux、macOS 不做；打包矩阵只有 `win x86_64` 一个任务。不要为其他平台写代码、配置或文档。
- 做哪些功能、先做哪个，由用户定。助手可以提供信息，但要标明是建议。
- **README 首页只放 teaser 图和一句话**（用户 2026-12-05 定，版式参考 MaaEnd/MaaEnd）。teaser 图就是用户给的那张原图，按 MaaEnd 的 logo 那样 256×256 居中，不另加文字和排版（用户 2026-12-05 指出拼横幅太复杂）。状态、开发命令、目录、致谢都不放首页：开发命令在本文件第 5 节，仓库目录在第 4 节，进度在 `PLAN.md`。
- **技术红线：用户还没有为本项目立过。** MaaPetit 用的是「纯视觉：只截图和模拟键鼠，不注入、不读内存、不改客户端」。本项目是否沿用，等用户说了算。在那之前既不扩大手段，也不替用户立法。

## 3. 助手必须做到的

每一条都对应前两个项目（MaaPetit、autochess）里真实发生过的失败。

### 架构

1. **框架已有的能力不自研。** 截图、输入、模板/OCR/颜色识别、任务编排、界面、日志、调试截图，全用框架的。要写自定义识别或自定义动作，先写明查了哪份文档、哪次实测证明框架做不到，并且挂在框架的 agent 机制上（`agent/`，写法见 `docs/zh_cn/develop/agent.md`）。
2. **不做没有任务在使用的东西。** 每个功能都是一条从进入到结束能在真机跑通的管线。工具、抽象层、控制台都不排在管线前面。

### 顺序

3. **参照先行。** 写任何识别之前，先有那个界面的真实截图。对着截图裁模板、定 ROI。
4. **小步。** 一次只做一个可验证的小块：做完、验证、本地提交，再做下一个。
5. **先做用户一眼能判断对错的东西。**

### 验证与汇报

6. **验收只认真机证据。** 用 `tools/run_task.py` 跑出来的节点明细和截图，放在 `debug/` 下，汇报时给出路径。测试数量、代码行数、编译通过都不算验收。
7. **用户不当测试员。** 截窗、点击、跑管线都由助手自己做。需要用户的只有两件事：把游戏开到指定界面；看截图说对不对。不让用户去开控制台、回放录制、贴报错。
8. **汇报先说差距。** 先列哪里还不对，再说做到了什么。不用「质变」「基本一致」「还原度高」这类没法核对的词，用节点名、坐标、截图路径说话。
9. **「我没找到」不等于「不存在」。** 没查到就写没查到，并写明查了哪里。

### 安全

10. **任何命令都有上界。** 不跑无上限的循环、批处理、压力测试；不并发跑多个实例；单个任务默认最长 120 秒（`--timeout` 可调）。
11. **下载超过 10 MB 先问用户。**
12. **用 Seize 输入前确认目标窗口在最上层。** Seize 会真实移动鼠标。`tools/devcheck.py` 里有这个检查，新写的脚本也要有。
13. **不动仓库以外的目录。** `debug/` 里不是本次运行生成的东西不删。

### Git

14. **小块只在本地提交，推送时合并成一件完整的事。** 本地小提交只是工作存档。推送前把这一轮的本地提交压成一个（`git reset --soft` 到这一轮开始前的提交，再重新提交），提交信息写清这一轮做了什么、怎么验证的。用户 2026-12-05 指出：做一点小修改就推一个提交是坏习惯，那 13 个提交合起来只算一个初始化提交，后来已压成一个。
15. **推送不用再问。** 用户交代的事，做完一轮就推一轮。建远程仓库、打标签、发版要用户说。用户已经指出现状不对、说过应该是什么样，就是要改成那样，直接做，不要再问一遍。用户 2026-12-05 为压提交的事又问了一遍，被批评。
16. **提交前先验证，对得上号的都要跑，命令见第 5 节。** 改了 `assets/`：schema 校验和 `run_task.py --check-resource`。改了 `tools/`：自检。改了打包相关的东西（`tools/install.py`、`.github/workflows/install.yml`、`interface.json`）：`tools/package_dryrun.py`。不要拿 CI 试错：2026-12-05 推上去才暴露了三个问题，没有 JSON 的空 pipeline 目录、漏带子模块、打包脚本要复制还不存在的 LICENSE。

### 上下文与交接

17. **上下文快满或额度将尽时**，先把断点写进 `PLAN.md` 的「当前断点」，再停。
18. **只在缺用户的东西时才停**：测试资格、截图、必须由用户做的决定。停的时候一次性列全所有问题，每个附推荐选项。
19. **会话结束前**更新 `PLAN.md` 的勾选和「当前断点」，并修正本文件里过期的事实。

## 4. 环境事实

| 事项 | 事实 | 核对日期 |
|---|---|---|
| 仓库 | `F:\code\MaaNodus`，分支 `main`，远程 `git@github.com:lastapple/MaaNodus.git`（公开，用户 2026-12-05 决定）。本地分支 `backup/before-squash` 存着压缩前的 14 个提交，没有推送 | 2026-12-05 |
| Python | `.venv\Scripts\python.exe`，3.12.10 | 2026-12-05 |
| MaaFw | 5.16.1 | 2026-12-05 |
| 骨架来源 | MaaXYZ/MaaPracticeBoilerplate，提交 4e4f36f，MIT 许可。仓库里 47 个文件来自它或由它改来，清单在 `THIRD_PARTY_NOTICES.md` | 2026-12-05 |
| 系统 | Windows 10 22H2，缩放 100%，屏幕 2560×1440 | 2026-12-05 |
| 截图 | `post_screencap()` 返回 BGR 数组，形状 `(高, 宽, 3)`，即窗口客户区的原始分辨率 | 2026-12-05 实测 |
| 点击 | 点击位置在目标框内随机取，不是固定点中心 | 2026-12-05 实测：两次分别为 (65,66) 和 (108,78)，目标框为 [40,40,160,60] |
| pipeline 目录 | 目录存在但里面没有 JSON 文件时，框架加载资源失败（`load_all_json failed`）；目录不存在则正常加载 | 2026-12-05 实测，并经 CI 的 maa-checker 证实 |
| MaaCommonAssets | 官方公共资源子模块（OCR 模型等，约 344 MB）。仓库里只有指向官方提交 2327247 的引用，本地没有拉取。CI 打包时自动获取；本地需要时先问用户再下载 | 2026-12-05 |
| CI | `check` 和 `install` 都已跑通（2026-12-05）。`install` 只打 Windows x64；更新日志和发版只在打 `v*` 标签时运行，这条路径还没有实际跑过 | 2026-12-05 |
| LICENSE | 项目自身的许可证未定，由用户决定。`LICENSE` 文件不存在时 `tools/install.py` 跳过并打印提示。模板的 MIT 声明在 `THIRD_PARTY_NOTICES.md`，打包时必须带上，缺了就报错 | 2026-12-05 |
| 自检 | PrintWindow 截图 + Seize 输入，五项全过 | 2026-12-05，证据在 `docs/evidence/m0-devcheck/` |
| 打包进包里的第三方 | `MaaAgentBinary` 自带 `LICENSE`（AGPL-3.0）。MaaFramework 是 LGPL-3.0，但本地打包复制的 `maa/bin` 里只有 DLL，许可文件只在 pip 包的 dist-info 里。MFAAvalonia 是 CI 下载的，本地没有 | 2026-12-05 |
| 尚未验证 | 其他截图和输入方式；真实客户端的窗口类名、截图方式、输入方式；MaaFramework 对 `deps/tools/` 里 schema 文件的许可要求；CI 下载的 MaaFramework 和 MFAAvalonia 发行包里有没有许可文件。后两项都与发版有关，仓库还没有发过版 | — |
| 包里的 README | 引用 `docs/teaser.png`，但打包不带 `docs/`，包里这个图片链接是坏的。还没发过版，没有处理 | 2026-12-05，看 `tools/install.py` 确认，没实际打开包看 |

仓库目录：

```tree
assets/
├── MaaCommonAssets/       # 官方公共资源子模块（OCR 模型等），打包时用，本地没有拉取
├── interface.json         # 通用 UI 的入口配置，目前 task 为空
└── resource/
    ├── image/              # 模板图
    └── model/              # OCR 等模型，不入库
agent/                      # 自定义识别、自定义动作（框架的 agent 机制），目前只有模板示例
deps/tools/                 # 官方 JSON schema，用于校验
docs/
├── evidence/               # 验证证据
└── zh_cn/develop/          # 官方模板自带的开发文档
tools/
├── maa_runner.py           # 无界面运行器：连窗口、加载资源、跑任务、存证据
├── run_task.py             # 命令行入口
├── package_dryrun.py       # 打包演练：按 CI 同一条命令在本地打一次包
├── devcheck.py             # 工具链自检
├── devcheck/resource/      # 自检用的最小管线和靶子图片
└── install.py 等           # 官方模板自带的打包、校验脚本
```

## 5. 常用命令

都在仓库根目录执行。

```bash
# 首次准备环境：建虚拟环境并装依赖
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 工具链自检：弹出一个窗口并点击一次，约 10 秒
.venv/Scripts/python.exe tools/devcheck.py

# 校验 interface.json 和 pipeline 的写法，与 CI 的 check 工作流同一条命令
.venv/Scripts/python.exe tools/validate_schema.py --schema-dir deps/tools --resource-dirs assets/resource tools/devcheck/resource --exclude-dirs assets/resource/announcement --interface-files assets/interface.json

# 检查资源目录能否被框架加载，提交前必跑
.venv/Scripts/python.exe tools/run_task.py --check-resource

# 打包演练：按 CI 同一条命令在本地打一次包，并加载包里的二进制和资源
.venv/Scripts/python.exe tools/package_dryrun.py

# 列出桌面窗口（找游戏窗口的类名和标题）
.venv/Scripts/python.exe tools/run_task.py --list-windows

# 只截一张图
.venv/Scripts/python.exe tools/run_task.py --screenshot-only --window-title "标题正则"

# 跑一条任务，证据写入 --out
.venv/Scripts/python.exe tools/run_task.py --task 入口节点名 --window-title "标题正则" --out debug/某次运行
```

一次运行留下的证据目录里有：`before.png` 和 `after.png`（自检）或 `final.png`（`run_task.py`）、`summary.json`（逐节点明细）、`maafw.log`（框架完整日志）、`vision/*.jpg`（每次识别的可视化）。
