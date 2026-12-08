# 域名邮箱台账示例（请勿提交真实信息到公开仓库）

建议在本地私密笔记中维护如下映射表，每次新建 Claude 账号或更改转发前先核对：

| 项 | 示例值 | 说明 |
| --- | --- | --- |
| 域名 | `yourdomain.com` | 自有域名，仅用于邮箱直登 |
| 域名注册商 | Namecheap / Cloudflare Registrar / 阿里云等 | 保持自动续费 |
| DNS 托管 | Cloudflare（Free 套餐） | 域名状态需为 Active |
| 转发服务 | Cloudflare Email Routing | Enabled |
| 唯一收信 Gmail | `you@gmail.com` | 状态 Verified；勿将此 Gmail 再混作 Apple 隐藏邮件转发终点 |

## 别名分配表

| 域名别名（Claude 登录邮箱） | 转发目标 | 登录方式 | 对应环境 / 账号备注 | 状态 |
| --- | --- | --- | --- | --- |
| `claude-01@yourdomain.com` | `you@gmail.com` | 邮箱验证码 | 账号 1（如 AdsPower 环境 #1） | Active |
| `claude-02@yourdomain.com` | `you@gmail.com` | 邮箱验证码 | 账号 2（如 AdsPower 环境 #2） | Active |

> 再次提醒：美区 Apple ID 请直接使用原生邮箱（如另一个原生 Gmail）注册，避免 `Apple Private Relay → Cloudflare → Gmail` 双层转发丢信。
