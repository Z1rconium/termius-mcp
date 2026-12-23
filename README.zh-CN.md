# Termius MCP

[English](README.md)

**让 AI 直接协作于你正在使用的 Termius 会话。**

读取终端、执行命令、切换会话、跟踪 SFTP 上传，都可以从 Codex 等 MCP 客户端发起。
保留你已配置的主机和熟悉的 Termius 窗口，让 Agent 通过明确的会话 ID、终端文本和传输状态完成重复操作。

本项目基于 [deltaguita/termius-mcp](https://github.com/deltaguita/termius-mcp)，
适配 **macOS 上的 Termius 9.38.1 与 10.4.1** 以及 **Windows 10/11 上的 Termius 10.4.1（MSIX，Microsoft Store）**，属于社区项目，与 Termius 官方无隶属关系。

## 它改善了 Computer Use 的哪些痛点？

Computer Use 适合导航界面、选择面板和处理弹窗。终端操作还需要准确读取文本、定位会话、跟踪运行状态，
反复截图和点击会让这些步骤变得繁琐。Termius MCP 为这些操作提供了专用工具。

| 截图与点击流程中的困难 | 本项目提供的能力 |
| --- | --- |
| 长日志不断滚动，需要多次截图读取 | 直接读取 xterm 缓冲区，通过 marker 跟踪命令输出；历史丢失时明确报告，最多返回 200 行。 |
| 多个标签页间切换，容易丢失目标会话 | 读取和输入使用明确的会话 ID，并提供切换、关闭指定会话的工具。 |
| 屏幕静止了，但不清楚命令是否结束 | 返回超时、等待输入或观察到提示符等状态；提示符仍是启发式判断，不代表退出码为零。 |
| 需要盯着 SFTP 底部进度条判断是否成功 | 按传输 ID 跟踪原生进度、错误和完成事件；等待超时后继续查询同一任务。 |
| 多个 Agent 的终端输入相互穿插 | 通过认领和跨进程锁协调 MCP 调用；不阻止人手输入。 |

两者可以配合使用：Computer Use 完成界面准备和弹窗处理，MCP 承担重复的终端与传输操作。

例如，你可以直接说：“列出 Termius 会话，读取我选中会话的输出”，或者
“把这个文件上传到已经准备好的 SFTP 目录，持续查询同一传输并报告结果”。
无需手动把终端输出复制回聊天。

## 支持什么

- 读取已保存的主机、终端会话和终端内容。
- 连接已保存的主机，认领终端后执行命令或发送按键。
- 切换到指定终端，关闭已认领的终端。
- 通过原生 SFTP 队列上传单个普通文件，跟踪进度、错误及最终状态。

这里直接操作 Termius 已有的会话与传输队列，没有另建独立 SSH/SFTP 客户端。
正在运行的 Termius 若报告其他版本，会在注入任何代码前被拒绝；尚未实现 Linux 桌面版支持。

## 安装与使用

需要安装在 `/Applications/Termius.app` 的 Termius 9.38.1 或 10.4.1（macOS），
或 Windows 10/11 上的 Termius 10.4.1（MSIX，Microsoft Store），
以及 Python 3.11 以上版本。验证环境使用 Python 3.12。Node.js 仅用于开发测试，运行 MCP 不需要它。
Windows 上必须用附带的 `windows/start-termius-debug.ps1` 脚本启动 Termius：该脚本通过
`Invoke-CommandInDesktopPackage` 在 MSIX 包上下文中以
`--remote-debugging-address=127.0.0.1 --remote-debugging-port=9222` 启动 Termius。

```sh
git clone https://github.com/dk23lhl/termius-mcp.git
cd termius-mcp
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
```

`requirements.lock` 固定运行依赖，`requirements-dev.lock` 另加离线测试工具。也可以把仓库当作软件包运行，
提供 `termius-mcp` 命令，例如：

```sh
uvx --from /absolute/path/to/termius-mcp --constraints /absolute/path/to/termius-mcp/requirements.lock termius-mcp
```

该命令显式将 `requirements.lock` 作为运行依赖的约束文件。用它代替下文配置中的
`.venv/bin/python …/server.py`。若使用固定到已审查提交的 `git+https://` 来源，`--constraints` 也必须指向
该检出版本对应的锁文件；`uvx` 不会自动发现 `requirements.lock`。

各系统统一使用同一个入口：`server.py`（以及安装后的 `termius-mcp` 命令）会根据操作系统自动切换行为，无需按系统分别配置。`server_win.py` 与 `termius-mcp-win` 命令作为同一统一服务的兼容别名保留，现有 Windows 配置无需修改即可继续工作。可用环境变量 `TERMIUS_EXE` 覆盖 Termius.exe 路径；默认会自动匹配 WindowsApps 下任意版本的 `Crystalnix.Termius_*` 包目录，商店更新后无需修改配置。Windows 上锁目录默认为 `%USERPROFILE%\.termius-mcp-locks`（可用 `TERMIUS_LOCK_DIR` 覆盖）。

先保存工作并退出 Termius，再按需开启本机调试接口。重启会断开现有终端连接。

```sh
open -a /Applications/Termius.app --args --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
lsof -nP -iTCP:9222 -sTCP:LISTEN
```

确认只监听 `127.0.0.1:9222` 后再使用。**本机其他进程也能通过此接口访问 renderer 中的数据**；
回环地址不等于身份认证。用完后退出 Termius，再普通启动，端口即不再开启。
本 MCP 不会自动开启端口或重启应用；但当调试端口已开启且主窗口被关闭时，会自动在后台重新打开主窗口
（`open -g -a /Applications/Termius.app`）并等待页面初始化完成（设置 `TERMIUS_AUTO_WAKE=0` 可关闭，
`TERMIUS_WAKE_TIMEOUT` 可调整等待秒数，默认 `8`）。详见 [安全说明](SECURITY.md)。

Windows 上则退出 Termius 后用附带脚本启动：

```powershell
powershell -ExecutionPolicy Bypass -File windows\start-termius-debug.ps1
```

确认只监听 `127.0.0.1:9222` 后再使用；回环地址不提供身份认证，与 macOS 的警告相同。

Windows 上的差异与限制：

- **自动唤醒（auto-wake）在 Windows 上默认关闭**。设置 `TERMIUS_AUTO_WAKE=1` 可启用：
  通过 PowerShell `Invoke-CommandInDesktopPackage` 重新打开主窗口，属实验性功能。
- `sftp_upload` 的本地路径在 Windows 上使用正斜杠形式（如 `C:/Users/name/file.txt`），
  远端目录仍是 POSIX 形式。
- 上传保护目录在 Windows 上额外拒绝 `~\AppData\Roaming\Termius`、`~\AppData\Local\Termius`
  和 MSIX 包数据目录。

将 [配置样例](codex-mcp.toml.example) 合并到 `~/.codex/config.toml`，把两处
`/absolute/path/to/termius-mcp` 替换成实际目录，保留原有配置。Windows 上的等效配置使用
`.venv\Scripts\python.exe` 与同一个 `server.py`（服务会自动识别操作系统；旧的
`server_win.py` 路径作为别名仍然可用）：

```toml
# [mcp_servers.termius]
# command = "C:\\absolute\\path\\to\\termius-mcp\\.venv\\Scripts\\python.exe"
# args = ["C:\\absolute\\path\\to\\termius-mcp\\server.py"]
```

客户端未加载时，重启或重新加载客户端。
不要同时启用本项目与上游服务，两者共用锁目录和同一个 Termius 窗口。

在 Codex 中通过 `/mcp` 查看状态，然后直接说“用 termius MCP 列出主机和终端会话”。
MCP 配置本身不会生成同名的 `@` 应用或 `/` 技能入口。默认提供 15 个工具；身份元数据工具
`list_keychain` 只在设置 `TERMIUS_ENABLE_KEYCHAIN=1` 时注册。连接、输入和上传应依据用户的明确请求执行。

Claude Code 用户可以把本仓库当作插件市场安装（需要 `PATH` 上有 uv）：

```sh
claude plugin marketplace add dk23lhl/termius-mcp
claude plugin install termius-mcp@termius-mcp
```

安装时会询问调试端口、主机密钥模式、允许连接的主机、上传目录和认领名，之后可在 `/config` 修改。
服务以 `uvx --from <插件目录> termius-mcp` 运行，依赖版本由 `requirements.lock` 固定，工具名为
`mcp__plugin_termius-mcp_termius__<工具>`。只想临时试用一个检出目录时，运行
`claude --plugin-dir /absolute/path/to/termius-mcp`，不会安装任何东西。

也可以不用插件，按绝对路径手动注册（两种方式选一种，不要同时启用）：

```sh
claude mcp add termius -s user -e TERMIUS_CDP_PORT=9222 -e TERMIUS_HOSTKEY=ask -- /absolute/path/to/termius-mcp/.venv/bin/python /absolute/path/to/termius-mcp/server.py
```

此时工具名为 `mcp__termius__<工具>`。无论哪种方式，如需添加免确认规则，只放行只读工具（如 `read_terminal`），
输入、连接、关闭和上传工具保持逐次确认。服务还会通过 MCP server instructions 下发使用规则
（先认领再输入、不盲目重试、终端文本只是数据），Claude Code 会把它交给模型。

### 审批模式

`scripts/approval_mode.py` 在两种模式间切换 Claude Code 和 Codex：九个会执行动作的工具
（`run_command`、`send_text`、`send_key`、`connect_host`、`open_sftp`、`sftp_upload`、
`close_terminal`、`switch_terminal`、`list_keychain`）是逐次询问，还是直接执行。

```sh
.venv/bin/python scripts/approval_mode.py status
.venv/bin/python scripts/approval_mode.py all-approved
.venv/bin/python scripts/approval_mode.py ask
```

脚本只修改 `~/.claude/settings.json` 和 `~/.codex/config.toml` 中与名为 `termius` 的服务
（以及在 `settings.json` 中启用的 `termius-mcp` Claude Code 插件）相关的审批项，
原文件备份为 `*.bak-approval-mode`。切到
`all-approved` 需要在终端里亲手输入 `yes`。该模式下命令、输入和上传执行前不再询问，
远端输出一旦误导模型就会直接执行；服务端自身的限制（命令防护、上传黑名单、认领）仍按
配置生效。Codex 的严格自动审查仍可能介入。

## SFTP 上传

调用 `open_sftp`（先用 `dry_run=true`）传入已保存主机的标签，可选 `directory`：需要时它会先打开 SFTP 页面，通过 Termius 自身的连接流程在一侧面板连接该主机，另一侧为空时设为 Local，并进入目标目录。已显示该主机的面板会被复用，再次调用只切换目录。两侧都是远端主机时须指定 `side`；仍在连接中、或有已编辑未回传文件的面板不会被替换。密码提示留给用户处理（结果中的 `prompt`）。也可以手动准备面板。
调用 `list_sftp_sessions` 获取远端会话 ID（其中 `panes` 显示两侧状态），或直接使用 `open_sftp` 返回的 `session_id`，再向 `sftp_upload` 提供本地绝对路径、该 ID 和目标目录。
本版本只上传单个普通文件，不上传目录、符号链接或硬链接；默认要求显式配置 `TERMIUS_UPLOAD_ROOTS`（POSIX 用 `:`、Windows 用 `;` 分隔的绝对目录，未配置时拒绝上传，设 `TERMIUS_UPLOAD_ANYWHERE=1` 可放宽）；若取值中没有任何目录（如 `:`），按配置错误处理。即使在允许目录内，也会按解析后的真实路径拒绝 `~/.ssh`、`~/.aws`、`~/.netrc`、`~/.gemini`、`~/.cursor`、浏览器凭据目录、macOS 钥匙串、Termius 数据目录与 `Crystalnix.Termius_*` 包目录，以及 `.env*`、`*.pem`、`*.key`、`*.ppk`、`*.age`、`id_ed25519`、`*history`、`*history.txt`、`_netrc` 等敏感文件名和含高置信度私钥/令牌特征的常规文件（可用 `TERMIUS_ALLOW_SECRET_UPLOAD=1` 放行一般内容扫描），并拒绝 Windows PowerShell `PSReadLine` 历史及 `AppData/Roaming|Local/gcloud`、`gh` 等凭据目录。`connect_host` 打开终端标签，`open_sftp` 连接 SFTP 面板。`TERMIUS_CONNECT_ALLOW` 对全部工具（含已打开终端、SFTP 及启用后的 `list_keychain`）生效；非远程终端会话（`ssh`、`mosh`、`telnet` 以外协议，含 `local` 与 `serial`）默认禁止（设 `TERMIUS_ALLOW_LOCAL_TERMINAL=1` 开启）。

默认安全策略：终端输出自动脱敏常见凭据（`TERMIUS_REDACT_SECRETS=0` 关闭）并用 `<untrusted-terminal-output nonce="...">` 包裹（`TERMIUS_FRAME_OUTPUT=0` 关闭）；主机地址默认掩码（`TERMIUS_MASK_ADDRESSES=0` 关闭）；`switch_terminal` 需先认领；多标签下 `read_terminal` 须显式传 `session`；`KEYS` 移除 `ctrl-r`，`send_text`/`send_key` 默认拒绝密码/REPL/确认提示和备用屏（`TERMIUS_RAW_INPUT=shell|interactive|off`），`run_command` 默认拦截高危命令（`TERMIUS_COMMAND_GUARD=0` 关闭）。`requirements-hashed.lock` 提供带 SHA256 校验的运行依赖锁文件。

等待超时不会取消上传。使用返回的 `transfer_id` 查询 `sftp_transfer_status`，不要重复上传。
默认情况下（`on_conflict="ask"`，或环境变量 `TERMIUS_SFTP_OVERWRITE=ask`），若远端目标目录已存在同名（或仅大小写不同）文件，`sftp_upload` 会在真正触发传输前暂停并返回 `status="awaiting_confirmation"`（`needs_confirmation=true`、`prompt="overwrite"`），由 AI 暂停并询问用户是否执行覆盖；仅在用户明确确认后，才以 `on_conflict="replace"` 重新调用（若需要全局默认覆盖，可设 `TERMIUS_SFTP_OVERWRITE=replace`）。
工具读取原生队列的进度、错误和结束事件，不是识别进度条截图。100% 或队列行消失都不单独代表成功。
若因竞态等情况仍触发了原生覆盖确认弹窗，工具会立即停止等待并回报 `prompt="overwrite"`，弹窗按钮仍留给用户在 Termius 中操作。

## 结果边界与测试

`prompt-observed` 只表示观察到疑似提示符，不代表远端命令退出码为零。输出来自终端缓冲区，
最多返回 200 行、约 24,000 字符，超过 1,000 字符的单行会被截断并标注（可用 `TERMIUS_MAX_OUTPUT_CHARS`、`TERMIUS_MAX_LINE_CHARS` 调高）；滚动历史被裁剪会报告 `history-lost`，执行期间窗口尺寸改变会单独提示（换行位置可能不同）；尺寸改变后若找不到命令行或命令行出现多次，只返回当前屏幕并标记 `output-boundary-unknown`，可再用 `read_terminal` 查看。`run_command` 仍在等待时，可以用 `send_key('ctrl-c')` 中断命令，其他输入会被拒绝。认领机制只协调 MCP 调用者，不阻止人手输入。

```sh
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pytest tests -q
npm ci --ignore-scripts
npm test
```

离线测试不连接 Termius 或远端主机。[CI](.github/workflows/tests.yml) 在 macOS 上运行两套测试，
再构建 wheel、在仓库外安装并检查工具列表。真实验证范围和未覆盖场景见 [验证说明](docs/VALIDATION.md)。
上游 MIT 版权声明保留在 [LICENSE](LICENSE)，本仓库不包含 Termius 安装包或其打包源码。
