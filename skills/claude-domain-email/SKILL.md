---
name: claude-domain-email
description: 配置和维护 Claude 注册、登录使用的自有域名邮箱，通过 Cloudflare Email Routing 转发到个人 Gmail，并验证收信。适用于需要集中管理多账号、添加精确别名、配置 Cloudflare 转发或排查验证码未收到时使用。
---

# Claude 域名邮箱（Cloudflare Email Routing）

将自有域名地址作为 Claude 账号的登录邮箱，通过 Cloudflare Email Routing 转发到你的主力 Gmail。域名注册商负责持有和续费；Cloudflare 负责 DNS 与邮件路由；Gmail 负责统一收件。

> **关键避坑（双层转发必失败）**：不要使用 Cloudflare 转发型域名邮箱去注册美区 Apple ID，然后再用该 Apple ID 的「隐藏邮件地址（`@privaterelay.appleid.com`）」注册 Claude。这样会形成 `Anthropic → Apple Private Relay → Cloudflare Email Routing → Gmail` 双层转发链，极易导致验证码或订阅通知投递失败。**美区 Apple ID 请用原生邮箱（Gmail / Outlook / iCloud）注册；自有域名邮箱只用于直接走 Claude 的邮箱登录入口（一跳直达 Gmail）。**

## 1. 先确认现有状态

维护已有域名时，先在本地台账（例如参考 `assets/domain-setup.example.md` 模板维护的私有记录）和 Cloudflare 控制台核对域名激活状态、Routing rules 和 Verified 目标地址；不要重复新建站点或反复修改 nameserver。

需要操作网页或邮箱时，在对应浏览器环境内完成登录与授权，不要把验证码、登录链接或密码写入任何仓库或配置文件。

## 2. 用于 Claude 注册或登录

- **邮箱字段与收件箱分开**：Claude 注册/登录页填写域名别名（如 `claude-01@yourdomain.com`），接收转发邮件的 Gmail 只是收件终端，两者不要混淆。
- **严禁误选 Google 登录**：虽然验证码转到了 Gmail，在 Claude 登录页必须选择**邮箱输入 + 验证码/链接登录**，不要点「Continue with Google」——Google OAuth 登录会进入另一个独立账户。
- **精确定位邮件**：在 Gmail 中按 `in:anywhere to:claude-01@yourdomain.com` 搜索，核对发件人、原始收件人和发送时间，再使用本次验证码或魔法链接。
- **区分收信与成号**：域名邮箱可收信不代表 Claude 账号已创建或已登录；以页面确认登录成功为准。
- **隔离粒度选型（一域名一邮箱 vs 单域名多别名）**：
  - **极致风控隔离**：一个独立域名只对应一个邮箱（不少批量运营为了隔离根域名连带风险会采用此方案）；
  - **个人自用权衡**：综合域名成本与个人场景下的连带风险，摊平后一般可用一个自有域名配合多个精确别名（如 `claude-01@yourdomain.com`、`claude-02@yourdomain.com`）通过 Cloudflare 一跳转发到同一主力 Gmail，兼顾域名邮箱优势与低维护成本。

## 3. 添加邮箱别名

已有域名启用 Email Routing 且目标 Gmail 已验证后：

1. 先查看台账，确认新前缀未分配给其他账号。
2. 在 Cloudflare **Email Routing → Routing rules** 中创建精确地址（如 `claude-02@yourdomain.com`）。
3. 动作设为 `Send to an email`，目标选择已验证的 Gmail。
4. 保存并确认规则状态为 `Active`。按需添加精确别名，不建议默认开启 Catch-all 避免垃圾邮件干扰。

## 4. 新域名接入或迁移邮件服务

1. **盘点与备份**：核对域名归属、当前是否在用收信服务、DNSSEC 和全部解析记录；迁移前备份原记录值、优先级、TTL 与原 nameserver。若原域名有在用邮箱业务，先确认迁移方案。
2. **添加站点到 Cloudflare**：核对自动导入的解析记录并补齐遗漏项；邮件客户端使用的 CNAME 保持 **DNS only（灰云）**。
3. **验证目标邮箱**：添加接收转发的 Gmail 作为 Destination address，以控制台显示 `Verified` 为准。
4. **修改 Nameserver**：使用 Cloudflare 为该域名分配的 nameserver 在域名注册商替换原 DNS 服务器（开启 DNSSEC 时按官方文档先协调 DS 记录）。
5. **开启 Email Routing**：等待域名 `Active` 后启动 Email Routing 向导，按向导写入 MX、SPF、DKIM（使用控制台实时生成的记录值，不要硬编码他人的公钥或优先级）。
6. **建立精确规则并实测**：创建第一条转发规则并确认服务 `Enabled`、规则 `Active`、目标 `Verified`。

## 5. 收信验证和排查

- **不要用目标 Gmail 给自己发测试信**：从同一个 Gmail 发往域名地址再转回该 Gmail，极易被 Gmail 邮件去重机制静默折叠，造成“假未收到”。请使用另一个不同邮箱（如 Outlook / 副号邮箱）发送测试邮件，并核对 Cloudflare **Activity log** 中的 `Forwarded` 状态与 Message-ID。
- **排查收不到验证码的顺序**：
  1. 在 Gmail 搜索 `in:anywhere to:<别名地址>` 并查看「垃圾邮件」。
  2. 打开 Cloudflare Activity log：无记录先查发件侧与公共 MX；有记录则按投递结果（SPF/DKIM/DMARC/退信码）定位。日志存在短暂延迟，不要反复改 DNS。
  3. 若本机开了代理（如 Surge/Clash Fake-IP）导致本机 `dig` 返回 `198.18.x.x`，改用公共 DoH 核对真实记录：
     ```bash
     curl -sS "https://dns.google/resolve?name=yourdomain.com&type=MX"
     ```
- **遵守限流**：短时间内高频增删目标地址会触发 Cloudflare 限流，遇到提示后等待冷却期再操作。
- **能力范围**：Cloudflare Email Routing 仅提供**收信转发**，不包含以域名地址对外发信（如需发信需配合支持自定义 SMTP/发件代收的配置，日常登录 Claude 仅收信即可）。

## 6. 官方文档参考

- [Cloudflare Email Routing 快速开始](https://developers.cloudflare.com/email-service/get-started/route-emails/)
- [路由规则与目标地址配置](https://developers.cloudflare.com/email-service/configuration/email-routing-addresses/)
- [投递问题排查指南](https://developers.cloudflare.com/email-service/reference/troubleshooting/)
