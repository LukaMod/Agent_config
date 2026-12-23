# Codex CLI · Windows + WSL2

在家里的 Windows PC 上复用工作机的 Codex 配置。目标环境是 **WSL2 Ubuntu、VS Code 集成终端和 Fish**，已用 Codex CLI 0.180.0、Fish 4.2.1 验证。

## 在家安装

以下命令都在 **WSL** 里执行。已有 Git、Python 3.11+、Fish 和 Codex CLI 时，直接运行下面四行。只需要对这个仓库有读取权限。

```sh
git clone --branch codex --single-branch git@github.com:LukaMod/Agent_config.git ~/Agent_config-codex
cd ~/Agent_config-codex
python3 -I install.py --dry-run
python3 -I install.py
```

没配 GitHub SSH 时，可把克隆地址换成 `https://github.com/LukaMod/Agent_config.git`。安装脚本使用当前用户的目录，请直接运行，避免用 `sudo` 安装个人配置。

新开一个 Fish 终端。如果 VS Code 仍然打开 Bash，先输入 `fish`。首次使用这台机器时运行 `codex login`，然后输入 `codex` 即可。每台机器单独登录、确认信任的项目。

<details>
<summary>刚装好的 Ubuntu 还缺工具</summary>

```sh
sudo apt update
sudo apt install -y git fish python3 curl
python3 --version
```

Ubuntu 22.04 自带 Python 3.10，可额外安装 `sudo apt install python3-tomli`。Python 3.11 起无需第三方 Python 包。

按照 [Codex CLI 官方指引](https://learn.chatgpt.com/docs/codex/cli) 在 WSL 内安装 Linux 版 CLI。已有可用的 npm 版就可以继续用。

```sh
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex --version
```

如果新开的 Fish 找不到安装在 `~/.local/bin` 里的命令，可运行 `fish_add_path ~/.local/bin`。通过 VS Code 的 WSL 扩展打开 Linux 目录，在终端的「选择默认配置文件」中选 Fish。

</details>

## 安装了什么

| 项目 | 效果 |
| --- | --- |
| [用户配置模板](config.toml.in) | GPT-6.3 Astra、Persistent、计划模式 xhigh、Fast、实时搜索、自动审批复核 |
| [Windows 通知](notify-windows.py) | 每轮完成时弹出 **Codex 本轮已完成**。终端保留审批、计划确认、异步提问提醒 |
| Fish 永久变量 | 在 VS Code + WSL 中启用增强键盘协议，使 Shift+Enter 换行、Enter 发送 |
| [Fish 补全](fish/codex.fish) | 输入 `codex` 后按 Tab。第一次补全时加载当前版本的命令列表 |
| 彩色状态栏 | 模型和推理强度、工作目录、对话名、每周额度、Fast 状态。部分字段按可用数据展示 |
| 其他界面偏好 | 关闭全屏对话记录和 `tui_multi_backend`，隐藏切换模型的额度提示 |

安装时会根据 `$CODEX_HOME`（默认 `~/.codex`）生成实际路径，**不要直接复制模板**。安装器会合并同名选项，包括已有的 `notify`。未涉及的设置、快捷预设和项目授权会保留。配置无法安全合并时会停止写入。

**用量和上下文**　默认复现工作机的 1,050,000 token 窗口、900,000 token 自动压缩阈值。安装器从本机 `codex debug models --bundled` 生成 `models-6.3-1m.json`，只改 Astra 的 `context_window` 和 `max_context_window`。这不会扩大服务端支持的窗口。[官方说明](https://learn.chatgpt.com/docs/models?surface=cli)列出的上限是 872,000，长会话有可能在触发自定义压缩前触及限制。Persistent 和 Fast 也可能更快消耗额度。

想让 CLI 使用模型自带窗口和压缩策略，可以在首次安装或以后运行下面的命令。它会移除 `model_context_window`、`model_catalog_json` 和 `model_auto_compact_token_limit`，保留本地已生成的目录文件。

```sh
python3 -I install.py --stock-context
```

不用 Fish 时，给安装命令加 `--no-fish`。可与 `--stock-context`、`--dry-run` 组合。

## 到家后验证

### 1. Windows 桌面通知

```sh
python3 -I ~/.codex/notify-windows.py --test
```

使用自定义 `CODEX_HOME` 时把路径改为 `"$CODEX_HOME/notify-windows.py"`。随后正常发一条消息，确认一轮结束只弹一次。通知由 Windows PowerShell 发送，无需额外安装模块。

[Codex notify](https://learn.chatgpt.com/docs/config-file/config-advanced#notifications) 会把事件 JSON 交给 WSL 里的 Python 脚本。它只检查 `agent-turn-complete`，交给 PowerShell 的命令固定，不包含问题、回答或目录。如果没有弹窗，检查 WSL 能否运行 `powershell.exe`、Windows 的通知权限、Windows PowerShell 的横幅和「请勿打扰」。

### 2. Shift+Enter 和命令补全

安装器已经在 Fish 执行了以下命令。手动配置其他机器时也只需运行一次。

```fish
set -Ux CODEX_TUI_DISABLE_KEYBOARD_ENHANCEMENT 0
```

`-U` 持久保存到当前用户的所有 Fish 会话，`-x` 让子进程继承。变量名里有 `DISABLE`，所以 `0` 表示启用增强协议。它需要在启动 Codex 前设置。

- 在新 Fish 里运行 `printenv CODEX_TUI_DISABLE_KEYBOARD_ENHANCEMENT` 应得到 `0`。输入 `codex --pro` 再按 Tab，应能补出 `--profile`。
- 在 Codex 里输入 `/keymap debug`，按 Shift+Enter 应看到 `shift+enter`。用 Ctrl+C 退出检测。
- 如果仍显示 `enter`，检查 VS Code 中的 `terminal.integrated.enableKittyKeyboardProtocol`，重新打开终端。也可按需使用 [VS Code 快捷键示例](vscode/keybindings.example.jsonc)。Alt+Enter 和 Ctrl+J 也可换行。
- [Codex 在 WSL 中的兼容性处理](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/tui/src/terminal_capabilities/keyboard_modes.rs#L58-L85)与组合字符输入有关。如遇输入异常，在 Fish 执行 `set -eU CODEX_TUI_DISABLE_KEYBOARD_ENHANCEMENT` 后重启 Codex 即可撤销。若以前已设过这个变量，请恢复原值。

安装器将补全脚本放在 `~/.config/fish/completions/codex.fish`，支持 `XDG_CONFIG_HOME`。已有 `codex completion fish | source` 的 `config.fish` 会保留原方案。

### 3. 登录、状态栏及可选技能

运行 `codex login status` 查看登录状态。在 Codex 里用 `/status` 查看当前模型和权限，`/statusline` 可调整底部字段。若账号没有目标模型或推理档位，用 `/model` 选择可用配置。

工作机还装有 [OpenAI PDF 技能](https://github.com/openai/skills/tree/main/skills/.curated/pdf)。如需使用，可在 Codex 里输入 `$skill-installer pdf`，按提示安装后重启。安装脚本不会下载技能或同步第三方账号。

## 更新与恢复

```sh
cd ~/Agent_config-codex
git pull --ff-only
python3 -I install.py --dry-run
python3 -I install.py
```

升级 Codex 后重新运行安装器可以刷新模型目录。如果之前选了 `--stock-context` 或 `--no-fish`，更新时继续带上相同选项。

只有内容变动的文件会被替换。已有文件先在同一目录备份为 `原文件名.bak-时间戳`。需要回退时先退出 Codex，按安装日志恢复相应备份。首次创建的文件可移走。Fish 的永久变量单独按上文撤销。

仓库只维护可迁移的偏好和脚本。登录凭据、会话记录、个人目录、项目授权、历史批准的命令规则、插件缓存和完整模型目录均留在本地。测试使用临时用户目录，运行 `python3 -B -m unittest discover -s tests -v` 即可复查。
