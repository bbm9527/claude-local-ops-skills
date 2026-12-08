---
name: mac-isolated-claude-provider
description: "单台 Mac 上使用独立标准 macOS 用户（独立 UID）+ 专用钥匙串 + sandbox-exec + 每 UID 独立本地代理与 PF 锚点 + 独立进程时区 TZ + 无 Token 跨用户额度查询，高并发隔离运行多个 Claude Code 账号的完整架构与实操手册。适用于同时并行十几个 Claude Code 会话的重度开发者。"
---

# macOS 独立标准用户隔离运行多账号 Claude Code

当你需要在一台 Mac（例如 16GB/24GB Mac mini）上长期并行运行多个 Claude Code 账号与十几个会话时，相比为每个账号起一台完整虚拟机（高内存开销），**macOS 原生独立标准用户（UID）硬隔离** 几乎零额外虚拟化资源占用，同时能做到文件目录、钥匙串、缓存、进程时区和网络出口全链路隔离。

---

## 1. 选型：同用户目录隔离 vs 独立标准用户 UID 隔离

| 维度 | 轻量方案：同用户多 `CLAUDE_CONFIG_DIR` | 硬核最优：独立 macOS 标准用户（独立 UID） |
| --- | --- | --- |
| 配置成本 | 低（5 分钟配好） | 中高（一次性搭好模板后可复用） |
| 内存/CPU 额外开销 | 极低 | **极低**（无虚拟机开销，大并发首选） |
| 凭据与钥匙串隔离 | 共享同一系统用户钥匙串 | **完全独立专用 `.keychain-db`** |
| MCP 日志与缓存 | `~/Library/Caches/claude-cli-nodejs` 仍共用 | **各自独立 `HOME/Library/Caches`** |
| 网络出口防漏 | 仅靠应用代理环境变量或路径规则，子进程易漏 | **每 UID 独立代理 + 独立 PF + `sandbox-exec` 继承，fail-closed 断网零回落**（不依赖宿主机全局 TUN，不与企业内网 VPN 冲突） |
| 进程时区对齐 | 与宿主机相同 | **在 `sudo` 后按账号注入对应 IANA `TZ`** |

> 提示：如果只用网页版，优先用指纹浏览器（见相邻技能 `adspower-env-config`）；如果本机开发但并发不大，也可以直接使用开箱即用的隔离工作台（如 Claude Cage）；**当你经常并行跑十几个 Claude Code 会话时，强烈建议切到本方案**。

---

## 2. 总体架构与启动链

```text
统一编排后台（如 Paseo / 普通 admin 用户）
  └─▶ provider-launch.zsh（校验允许 cwd + 通过私有管道传钥匙串口令）
        └─▶ sudo -H -u claude_acct1（切换到目标非管理员标准用户 UID）
              └─▶ root 所有的 launch-as-user.zsh（校验 UID/HOME/TZ + 检查 PF 看门狗门禁）
                    └─▶ sandbox-exec -f network-and-file.sb（文件+网络双沙箱，fork/exec 自动继承）
                          └─▶ 独立 Claude Code 二进制（流量被锁死在 127.0.0.1:<专属代理端口>）
```

详细实现分成两份按需查阅的深度手册：
- **用户、钥匙串、文件隔离、共享工具链、Git worktree 防误删与跨用户额度**：见 [独立用户与工作环境手册](references/isolated-user-setup.md)
- **每 UID 专用代理、独立 PF 锚点、SHA-256 指纹守护与 8 组验收矩阵**：见 [每 UID 网络封堵与验收手册](references/per-uid-network-lockdown.md)

---

## 3. OAuth 登录与掉登录止损铁律

### 3.1 防止 macOS 误弹 Safari + 终端折行链接校验

在 macOS 上直接执行 `claude auth login --claudeai` 会调用默认浏览器（通常是 Safari）打开授权页，造成出口和浏览器指纹串号。必须遵守以下三步：

1. **在 `sudo` 之后设置 `BROWSER=/usr/bin/true`**，阻止自动拉起系统默认浏览器，让 CLI 在终端打印手动授权链接。
2. **用脚本拼接终端折行链接**（手工拼接极易漏字或多连字符导致 OAuth 失败）：
   ```bash
   python3 -I scripts/join_login_url.py < wrapped-terminal-output.txt
   ```
   脚本会自动校验 `code_challenge` 与 `state` 均为 43 个字符，否则直接报错退出。
3. **放回对应指纹浏览器完成授权**：把输出链接粘贴到该账号专属的 AdsPower（或独立浏览器 Profile）环境中完成 Authorize，并确保浏览器出口、时区与本机隔离 UID 的代理出口、进程 `TZ` 完全一致。

### 3.2 掉登录或报错时的止损检查（切忌无脑连续重试 OAuth）

连续重试网页 OAuth 容易把短冷却叠加成 12 小时频控。遇到异常先按顺序排查：

1. **报 `ECONNRESET` / 连接被重置**：先查该账号专用代理日志，区分是上游住宅代理换了 IP 还是账号问题，切勿直接重登。
2. **报 `code 51`（`SecKeychainUnlock ... passphrase ... not correct`）**：先以 root 运行只读副本核对脚本：
   ```bash
   sudo python3 -I scripts/check-keychain-passwords.py --cred-glob "$HOME/.paseo/*/local-user-credential.json" --inspect-backups
   ```
   若活跃库或备份库里仍有未过期 `refreshToken`，通过纯内存 `security -i` 迁入新钥匙串后即可自动刷新，无需触发网页 OAuth。
3. **单个隔离账号报 `Not logged in` 且其他账号正常**：先测 `time id <目标用户>`——在 16GB 内存高 swap 压力下，macOS `opendirectoryd` 可能对单个用户卡死约 300 秒，导致 `sudo`/钥匙串/额度全挂；此时凭据仍在，重启目录服务（`sudo killall opendirectoryd`）后即可恢复，**严禁直接重登**。

---

## 4. 配套模板与脚本

| 路径 | 作用 |
| --- | --- |
| `assets/network.sb.example` | Seatbelt (`sandbox-exec`) 文件与网络双沙箱模板 |
| `assets/pf-anchor.example.conf` | 每账号 UID 与专用代理 UID 的 PF 防火墙锚点模板 |
| `assets/provider.example.json` | Paseo 多账号配置示例（包含同用户目录模式与独立 UID 模式） |
| `scripts/join_login_url.py` | 终端折行 OAuth 登录链接自动拼接与 43 位参数校验脚本 |
| `scripts/check-keychain-passwords.py` | 只读副本法校验隔离用户专用钥匙串口令与 `refreshToken` 可恢复性脚本 |
