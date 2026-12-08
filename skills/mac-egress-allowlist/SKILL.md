---
name: mac-egress-allowlist
description: macOS 强制代理出口环境（Surge TUN 增强模式 + PF surge-killswitch 防火墙）下的出网防漏与指定站点加白指南。适用于防止应用直连泄漏真实 IP，以及在拦截环境下诊断并安全放行必需的直连域名（常见于国内服务与 CDN）。
---

# macOS 出口防漏与直连加白（PF Killswitch 核心 + Surge / Clash TUN）

在强制代理出口环境中，**真正兜底防漏的核心是系统级 macOS PF 防火墙（`surge-killswitch`）**——默认在物理网卡层阻断一切直连出网与 53/853 端口 DNS 泄漏；前端代理客户端既可以使用 **Surge TUN 增强模式**（本文 CLI 示例所用），也可以替换为 **Clash / Mihomo TUN**，防漏保证同样成立。

> **办公机与公司内网 VPN 兼容提示**：整机 TUN 模式容易与企业内网 VPN 产生路由/虚拟网卡冲突。如果当前 Mac 需要长期运行公司内网 VPN，可以**不开宿主机 TUN**，改为使用指纹浏览器显式端口，或直接使用相邻技能 `mac-isolated-claude-provider`（每 UID 独立本地代理 + 按 UID 生效的 PF 锚点 + `sandbox-exec`）或 Claude Cage，避免影响内网连接。

遇到「某站点突然打不开」时，先按本手册分层定位，不要直接关闭 PF 防火墙或盲目放宽全网策略：

- **Surge 代理层**：以 TUN 增强模式接管全部流量（配置文件示例见 `assets/surge-direct-rules.example.conf`），兜底策略 `FINAL,US` 走海外中转与住宅出口，同时可通过 `http-listen` + `IN-PORT` 给不同指纹浏览器或本地服务绑定固定公网出口。
- **DNS 解析视角**：在强制代理模式下，Surge 加密 DNS（如 `1.1.1.1` / `8.8.8.8`）通常从海外出口发出，因此本机解析任何域名拿到的往往是**海外视角**的 CDN IP，加白放行必须以此视角的 IP 段为准。
- **PF 防火墙 kill-switch**：参考模板见 `assets/surge-killswitch.example.conf`。默认阻断一切直连出网，仅放行：回环 `lo0`、局域网、DHCP、Surge 虚拟网卡、指定中转服务器入口 `<RELAY_IP>:<RELAY_PORT>`，以及直连放行表 `<direct_allowlist>` 的 TCP 80/443；同时显式封锁 TCP/UDP 53 与 853，杜绝进程绕过 Surge 发 DNS。

---

## 1. 诊断流程（先定位是哪一层拦截）

1. **确认失败形态**：
   ```bash
   curl -sS -o /dev/null -w '%{http_code} %{time_total}\n' --max-time 10 https://<domain>
   ```
   若 TCP 秒连上但在 TLS 握手阶段被掐断（`SSL_ERROR_SYSCALL` / HTTP `000`），往往是规则或 kill-switch 拦截的典型表现。
2. **查 Surge 日志确认拒绝原因**：
   ```bash
   log show --last 5m --predicate 'process CONTAINS "Surge"' --style compact | grep -iE 'NETWORK-ERROR|forbidden' | tail
   ```
   - 出现 `to <host>:443 via DIRECT ... Connection refused` → 流量已命中 Surge `DIRECT` 规则，但目标 IP 不在 PF 的 `<direct_allowlist>` 放行表里，需要补充 PF 白名单。
   - 出现 `<host>:443 forbidden` → 流量走了海外中转代理，但中转服务端策略拒绝访问该目标（国内站点常见），需要把该域名在 Surge 改走 `DIRECT` 并同步加白 PF。
   - 无拦截日志且纯超时 → 排查域名解析或目标站点本身连通性，不要盲动防火墙。
   - 辅助确认命中规则：`surge-cli rule match <domain>`。
3. **以海外视角解析目标域名当前 IP（两个 DoH 并集）**：
   ```bash
   curl -sS "https://dns.google/resolve?name=<domain>&type=A"
   curl -sS "https://1.1.1.1/dns-query?name=<domain>&type=A" -H 'accept: application/dns-json'
   ```
4. **查询 IP 所属 ASN 与网段归属（避免盲目放行超大网段）**：
   - 查前缀归属：`https://stat.ripe.net/data/prefix-overview/data.json?resource=<ip_or_cidr>`
   - 需查整条 AS 宣告前缀时：`https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS<asn>`

---

## 2. 加白流程（Surge 规则 + PF 表联动）

1. **在 Surge `[Rule]` 的 `FINAL` 之前增加直连规则**：
   ```ini
   DOMAIN-SUFFIX,example.cn,DIRECT
   ```
   快速临时验证可用热规则（最高优先级，重启 Surge 失效，不影响磁盘配置文件）：
   ```bash
   surge-cli rule temp add "DOMAIN-SUFFIX,example.cn,DIRECT"
   ```
2. **在 PF 中同时做运行时添加与持久化写入**：
   ```bash
   sudo pfctl -a surge-killswitch -t direct_allowlist -T add <cidr>
   echo '<cidr> # <归属注释>' | sudo tee -a /etc/pf.anchors/surge-killswitch-allowlist
   ```
   > 若目标使用动态 CDN，需按 RIPEstat 查到的自然前缀宽度放行（例如特定 CDN 节点段），或者在 Surge `[Host]` 固定节点 IP。
3. **校验并热重载 Surge（不断网、不中断现有连接）**：
   ```bash
   surge-cli -c "$HOME/Library/Application Support/Surge/Profiles/Default.conf"
   surge-cli reload
   ```
   若 CLI 未在 PATH 中，通常位于 `/Applications/Surge.app/Contents/Applications/surge-cli`。
4. **端到端验证**：
   ```bash
   curl -sS -o /dev/null -w '%{http_code}\n' -A 'Mozilla/5.0 Chrome/130.0.0.0' https://<domain>
   ```
   同时再次 grep Surge 日志确认不再有 `NETWORK-ERROR` 或 `forbidden`（页面资源分布在多个 CDN 域名时，按日志把关联资源域名一并处理）。

---

## 3. 边界与回滚

- **协议边界**：该直连白名单方案仅放行 TCP `80/443` 网页或 API 访问；需要额外 UDP、自建隧道或独立系统网络扩展的程序，无法在此极简白名单下直连。
- **动态调度**：如果目标站切换了 CDN 节点 IP，重新按第 1 节查并集后补齐网段即可。
- **修改前备份与回滚**：
  ```bash
  sudo cp /etc/pf.anchors/surge-killswitch /etc/pf.anchors/surge-killswitch.bak-$(date +%Y%m%d-%H%M%S)
  # 回滚：
  sudo pfctl -a surge-killswitch -f /etc/pf.anchors/surge-killswitch.bak-<timestamp>
  ```
