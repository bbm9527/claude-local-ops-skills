# claude-local-ops-skills

> 全量脱敏的 Claude 多账号订阅、指纹浏览器自洽对齐、Surge + PF 防漏与单台 Mac OS 级高并发硬隔离实战技能库，以及配套 X（Twitter）图文深度长文。

![Claude 多账号隔离与住宅出口全景架构](./blog/images/01-cover-architecture.png)

---

## 仓库内容总览

### 1. 图文深度攻略（`blog/`）

- **[《一份从免 KYC 订阅到单台 Mac 硬隔离的 Claude 全链路实操指南》](./blog/x-article.md)**（X Articles 精炼深度长文，含 5 张高清配图、最优解 vs 低成本降级方案对照、开箱 AI 搭中转提示词、过 KYC 铁律、被 Hold 申诉指南与企业报销取票实操；技术细节直链对应 Skill）
- **[配套 X Thread 引流推文串](./blog/x-thread.md)**（6 条推文串 + 对应配图索引）

### 2. 开源脱敏 Agent Skills（`skills/`）

| 技能名称 | 说明 | 核心脚本与模板 |
| --- | --- | --- |
| [`claude-domain-email`](./skills/claude-domain-email/SKILL.md) | Cloudflare Email Routing 精确转发邮箱配置、避坑双层转发（域名转发 + Apple 隐藏邮件）、Gmail 去重与 DoH 排查 | [`domain-setup.example.md`](./skills/claude-domain-email/assets/domain-setup.example.md) |
| [`adspower-env-config`](./skills/adspower-env-config/SKILL.md) | AdsPower 2019 MBP 16" 自洽配方（解决 macOS x86 UA-CH 锁死导致的 WebGL 告警）、iOS/Linux 配方、本地无认证代理防错与 6 站 100% 验收 | [`new-env.sh`](./skills/adspower-env-config/scripts/new-env.sh) · [`3 套 Profile JSON 模板`](./skills/adspower-env-config/assets/) |
| [`mac-egress-allowlist`](./skills/mac-egress-allowlist/SKILL.md) | **macOS PF `surge-killswitch` 内核防漏（核心）** + Surge / Clash TUN 阻断直连与 53/853 DNS 泄漏、海外视角 DoH 按需加白国内站 | [`surge-killswitch.example.conf`](./skills/mac-egress-allowlist/assets/surge-killswitch.example.conf) · [`surge-direct-rules.example.conf`](./skills/mac-egress-allowlist/assets/surge-direct-rules.example.conf) |
| [`mac-isolated-claude-provider`](./skills/mac-isolated-claude-provider/SKILL.md) | **高并发大杀器**：单台 Mac 原生独立标准用户 UID + 专用 `no-timeout` 钥匙串 + `sandbox-exec` + 每 UID PF/SHA-256 看门狗 + `TZ` 时区 + 无 Token 跨用户额度查验 | [`isolated-user-setup.md`](./skills/mac-isolated-claude-provider/references/isolated-user-setup.md) · [`per-uid-network-lockdown.md`](./skills/mac-isolated-claude-provider/references/per-uid-network-lockdown.md) · [`join_login_url.py`](./skills/mac-isolated-claude-provider/scripts/join_login_url.py) · [`check-keychain-passwords.py`](./skills/mac-isolated-claude-provider/scripts/check-keychain-passwords.py) |

---

## 快速安装技能

安装脚本会通过软链接将选中或全部技能安装到 `~/.agents/skills`、`~/.claude/skills` 与 `~/.codex/skills`（遇到已存在的普通非软链目录时会安全跳过并提示，不会覆盖）：

```bash
# 安装全部技能
./scripts/install.sh

# 或者只安装指定技能
./scripts/install.sh adspower-env-config mac-isolated-claude-provider
```

---

## 脱敏与安全边界

- 本仓库已做全量脱敏，**不包含任何真实公网/私网 IP、邮箱、手机号、域名、Apple Team ID、设备 UDID、代理密码或 OAuth Token**；所有 `.example.*` 模板均使用通用占位符（如 `<RELAY_IP>`、`yourdomain.com`、`claude_acct1`）。
- `.gitignore` 已默认排除 `.env`、`*.token`、`*.key`、`*.pem`、`*.keychain-db`、`.bak*`、`local-user-credential.json` 等本地敏感文件。
- 所有方案仅用于个人开发者合法合规的环境隔离与效率运维研究，请遵守对应平台服务条款与当地法律法规。

---

## License

[MIT](./LICENSE)
