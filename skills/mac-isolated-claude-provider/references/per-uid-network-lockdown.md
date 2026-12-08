# 每 UID 网络封堵与 8 组验收矩阵

仅靠应用层 `HTTPS_PROXY` 环境变量或代理客户端的「进程路径规则」，无法防止子孙进程、不支持代理的工具或代理异常退出时回落直连暴露真实 IP。本手册记录基于 **专用代理 UID + 独立 PF 防火墙锚点 + SHA-256 规则指纹看门狗 + 继承式 `sandbox-exec`** 的三层网络封堵方案。

---

## 1. 设计目标与边界

- **强约束范围**：目标 Claude 进程及其 `fork/exec` 派生的所有本地子孙进程（Shell、Node、Python、Git、curl、额度探测），除明确批准的极小本机回环例外外，**只能建立指向 `127.0.0.1:<账号专属代理端口>` 的 IPv4 TCP 连接**。不支持代理的程序必须直接报错失败，不得静默直连。
- **代理侧强约束**：每个账号的本地代理以独立、不可登录的服务 UID（如 `_clproxy_acct1`）运行，仅监听 `127.0.0.1:<端口>`，关闭局域网共享、关闭 DNS listener、关闭 UDP/IPv6，上游锁死在已验证的固定中转/住宅入口 IPv4:Port，**零 `DIRECT`、零自动回落**。
- **Fail-closed（故障断网）**：PF 防火墙锚点独立于代理进程运行。即使代理崩溃、被挂起、停止，或上游不可达，目标 UID 也无法切到整机默认出口。
- **诚实边界**：
  - macOS 系统证书验证服务（`com.apple.trustd.agent`）、共享编排后台以及远端主机代执行任务运行在各自的执行身份下，走各自网络策略，不包含在 Claude UID 的出口保证内。
  - PF `user` 规则约束的是归属本机 socket UID 的流量；不承诺未知内核缺陷或人为放宽规则后的绝对零泄漏。

---

## 2. 默认开放范围表

| 对象 / 用途 | 规则策略 | 验收要点 |
| --- | --- | --- |
| Claude 本体、子孙进程、额度查询 | 仅允许 IPv4 TCP → `127.0.0.1:<专属端口>` | 清空代理环境变量后直连公网/内网/其他账号代理均应报错 |
| 专用代理服务 UID（`_clproxy_*`） | 仅允许 IPv4 TCP → `<固定上游IP>:<端口>` 与回环回复 | 无 DIRECT/fallback；禁止直连其他公网地址 |
| DNS | HTTP CONNECT 传域名；SOCKS 使用 `socks5h://` | 阻断直连 UDP/TCP 53/853 与 mDNSResponder；配合抓包确认 |
| UDP / QUIC / STUN / IPv6 | 默认全面禁止直连 | 分别探测 UDP 53/3478/443 与 IPv6 TCP/UDP 均失败 |
| 钥匙串与系统证书 IPC | 精确放行 `securityd` 与 `com.apple.trustd.agent` | 解决 `gh` 报 `x509: OSStatus -26276`；不放开全部 Mach 服务，不关 TLS 校验 |
| 本机编排 HTTP MCP（可选） | 仅放行 `lo0 127.0.0.1:<固定MCP端口>` + `NO_PROXY=127.0.0.1` | 须用真实 Claude `initialize` + `mcp_status` 验通；相邻端口与局域网/Tailscale 段仍阻断 |

---

## 3. 五步部署闭环

1. **建立独立非登录代理服务**：
   - 为每个账号创建不可登录服务用户（如 `_clproxy_acct1`），由 `launchd` 直接监管代理进程（例如独立轻量的 Mihomo/sing-box 实例），状态与日志放在该服务用户私有目录。
2. **加载并固化独立 PF 锚点**：
   - 参考 `assets/pf-anchor.example.conf`，把隔离账号锚点排在整机通用放行规则之前并正确使用 `quick`。
   - 先用 `pfctl -n -a <anchor> -f <file>` 校验语法，再显式重载并回读 `pfctl -a <anchor> -sr` 验证；仅清理目标 UID 旧连接状态，绝不整机 `pfctl -F all`。
3. **部署 SHA-256 规则指纹看门狗（`guard.py` + `gate.py`）**：
   - 计算 `pfctl -a <anchor> -sr` 实时输出的 SHA-256（无尾换行）存入 root 所有的指纹文件。
   - root 守护进程每秒核对一次 PF 是否启用、锚点顺序与实时指纹是否一致，并刷新 `/var/run/<anchor>-ready.json` 就绪时间戳；一旦发现规则被篡改或 PF 被关闭，立即删除就绪标记并终止专用代理。
   - 启动器进入沙箱前调用 `gate.py`：若就绪标记缺失或过期，直接以退出码 `77` 拒绝启动 Claude。
   - **运维铁律**：以后凡是修改 PF 锚点，必须在同一个原子脚本里同步重载锚点并写回新 SHA-256 指纹，否则看门狗会在 1 秒内杀掉代理导致全员报 `exit 77` / `egress-probe-failed`。
4. **套用继承式 `sandbox-exec` 双沙箱**：
   - 参考 `assets/network.sb.example`，合并文件隔离与网络隔离规则，覆盖 Claude、额度查询和全部诊断入口。
   - PF 与 `network.sb` 必须**成对修改**——只放开 PF 不放开 `network.sb`，沙箱内依然会被 `(deny network*)` 拦截。
5. **配置客户端代理环境变量与 `NO_PROXY`**：
   - 在 `sudo` 之后、沙箱内最后写入 `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY=socks5h://...` 及大小写变量。
   - 接入本机固定 loopback MCP 端口时设置 `NO_PROXY=127.0.0.1` 与 `no_proxy=127.0.0.1`，防止 Claude 原生 MCP 客户端把本机请求送入远端住宅代理导致失败（若无本机 HTTP 例外则置空）。
   - 特别注意：Node.js / WebSocket CLI 工具常常无视 `HTTPS_PROXY` 环境变量，必须经显式注入 `HttpsProxyAgent` 的适配入口调用，且校验失败即报错退出，严禁静默直连回落。

---

## 4. 上游住宅代理换 IP 故障排查（区别于账号封禁）

当使用静态 IP 锁定上游住宅代理（例如某上游域名定期轮换 A 记录）时，某天可能突然出现该上游对应的几个账号同时报 `API Error: Connection dropped (ECONNRESET)`，而其他出口账号完全正常：

1. **先读专用代理日志（不要先怀疑封号或重登！）**：Claude 侧的 `ECONNRESET` 区分不出是上游不可达还是换了服务器，代理日志会清晰写出连接超时、拒连或 `x509: certificate is valid for ..., not ...`。
2. **用 `openssl s_client` 与公共 DoH 核对实时 A 记录**：确认上游域名是否已解析到新 IP。
3. **两套长治久安的解法**：
   - 方案 A（推荐）：把动态上游放到海外中转机（如阿里云 ECS 的 `sing-box`）后面，由中转机通过 DoH 动态解析上游域名，本机 PF 只锁死固定的中转机公网 IP；
   - 方案 B：若坚持本机直连固定上游 IP，更新时在同一个原子脚本里同步更新代理配置、PF 锚点与 SHA-256 指纹，并只重启受影响的专用代理。

---

## 5. 交付前 8 组验收矩阵（一组通过不替代另一组）

| 验收组 | 最低实测证据 |
| --- | --- |
| 1. 正常网络 | Claude 本体、Shell/Node/Python/Git/curl 子进程与额度查询均经专用代理，实测出口 IP 与预期一致 |
| 2. 负向网络 | 清空代理环境变量后，直连公网/上游/内网/其他账号代理、UDP 53/3478/443、IPv6 全部被拒绝 |
| 3. 独立 PF 验收 | 受控测试下**不套 `sandbox-exec`** 以目标 UID 探测外连，确认单靠 PF 层已拦截（不把 sandbox 的 EPERM 误当成 PF 生效） |
| 4. 故障与恢复演练 | 停止/挂起/杀掉目标代理进程，确认立刻断网且不回落默认出口；停止看门狗确认新启动被 `gate.py` 拒绝 |
| 5. 真实工作工具 | 实测 `gh api user`、目标仓库 API、`git ls-remote` 与真实 Claude 原生 `initialize` + `mcp_status`（不能用 `--version` 或裸 `curl` 代替） |
| 6. 本地隔离能力 | 专用钥匙串读写、共享工具链与获准项目/worktree 正常；其他用户的 `/Users/<other>` 私人目录被拒绝 |
| 7. 真实工作流 | 最小模型回复、跨用户额度卡片更新、会话恢复全部跑通；浏览器出口另行在对应指纹环境中核对 |
| 8. 生效范围核对 | 明确区分已热加载变更与需重载会话才生效的新沙箱/新变量；整机重启冷启动未实测则诚实标为未验证 |
