# 独立 macOS 标准用户与工作环境手册

本手册记录在一台 Mac 上用**独立标准系统用户（非管理员 UID）**运行多个 Claude Code Provider 的完整落地细节与实战避坑。所有路径与用户名均为通用占位符，部署时按实际账号替换。

---

## 1. 隔离边界与能力范围

- **强隔离项**：每个账号拥有独立标准 UID、独立 `/Users/<acct>` 主目录、独立 `.claude` 配置与历史、独立专用钥匙串（`~/Library/Keychains/claude-<acct>.keychain-db`）、独立缓存（含 `~/Library/Caches/claude-cli-nodejs`）、独立进程时区 `TZ` 以及独立网络出口。
- **可控共享项**：
  - 统一编排后台（如 Paseo）仍以管理员主用户运行，不为每个账号重复跑守护进程；
  - 共享代码仓库盘（如 `/Volumes/SharedDrive/Projects`）与共享工具链目录（`/Volumes/SharedDrive/Toolchains`）默认向所有隔离账号开放；
  - 彼此的 `/Users/<other_user>` 主目录通过目录权限 `0700` 与 `sandbox-exec` 双重阻断。
- **诚实边界**：同一编排后台提供的 MCP 控制面仍共用；共享项目仓库中的项目级配置与文件变更自然由同项目成员共享。不宣称这是“完全不可互信的租户级安全边界”。

---

## 2. 创建标准用户与最小权限

1. **创建非管理员标准用户**：通过系统设置或 `sysadminctl` 创建（例如 `claude_acct1`，UID 531），确认 `id claude_acct1` 不包含 `admin` 组。
2. **收紧主目录权限**：主目录、`.claude`、`tmp`、`cache/xdg` 权限设为 `0700`；私密环境文件与钥匙串设为 `0600`。
3. **配置 `projects` 双向继承 ACL**：如果编排后台需要恢复/分叉（fork）会话，给目标用户的 `.claude/projects` 赋予**后台用户和目标用户双方**的读写、追加、删除与继承 ACL（`file_inherit,directory_inherit`），避免后台 fork 出的会话文件无法被目标用户继续追加（报 `EACCES`）。
4. **外置数据盘 Owners=Disabled 注意事项**：macOS 外置 SSD 默认关闭卷所有权（`Owners: Disabled`）时，仅靠普通 UID 权限无法阻挡跨目录访问，**必须保留外层 `sandbox-exec` 文件沙箱**；同时确认共享项目根目录不为 `0700`（应为 `0755`），防止标准用户无法遍历 `.git/worktrees`。
5. **固定启动器与最小 `sudoers`**：把启动器脚本和独立 Claude 二进制安装到 root 所有且目标用户不可改写的路径（如 `/usr/local/libexec/claude-isolated/<acct>/`）。`sudoers` 仅授权后台用户免密执行这一个固定入口，**绝不授予目标用户任何 sudo 权限**；修改后必须用 `visudo -cf` 校验。

---

## 3. 启动器环境清理与独立进程时区（`TZ`）

- **两层 cwd 校验**：后台侧启动器在读取解锁口令前先解析真实 cwd 是否在允许目录范围；进入 `sudo` 后目标侧启动器再校验一次，避免静默切换工作目录或引发 `BrokenPipeError`。
- **清理原用户环境**：`sudo` 会重置环境，只白名单透传 SDK 必需变量（如 `CLAUDE_CODE_ENTRYPOINT`、`CLAUDE_AGENT_SDK_VERSION` 等），**绝不继承原用户的 API key、OAuth token 或整份私密环境**。
- **在 `sudo` 之后设置独立环境变量**：
  - `HOME=/Users/claude_acct1`
  - `CLAUDE_CONFIG_DIR=/Users/claude_acct1/.claude`（绝对路径；钥匙串条目名称由该字符串哈希决定）
  - `TMPDIR` / `CLAUDE_CODE_TMPDIR` / `XDG_CACHE_HOME` 全部指向目标主目录内
  - `BROWSER=/usr/bin/true`（阻止 `claude auth login` 误拉起 Safari）
  - `export TZ="America/New_York"`（按该账号对应浏览器环境实测的 `Intl.DateTimeFormat().resolvedOptions().timeZone` 单独设定，不改整机系统时区）
- **验证时区**：在目标 UID 与沙箱内用 Node 验证 `Intl.DateTimeFormat().resolvedOptions().timeZone` 及 1 月/7 月的 `getTimezoneOffset()`，确认即便外层传入 `TZ=UTC` 仍稳定保持设定值。

---

## 4. 专用钥匙串初始化、无头解锁与故障恢复

1. **登录前先初始化独立钥匙串**：以目标用户创建 `~/Library/Keychains/claude-<acct>.keychain-db`（权限 `0600`），设为该用户默认钥匙串与搜索列表，并执行 `security set-keychain-settings`（无自动锁超时，防止长任务中途锁定导致刷新令牌写入失败）。
2. **用真实临时条目验读写**：在进入 OAuth 前执行一次写入、读取、删除验证。部分 Claude Code 版本在缺少可用钥匙串时会直接报 `Keychain Not Found` 而不会静默回退 `.credentials.json`。
3. **无人值守解锁**：后台将本机标准用户口令保存在仅后台可读的 `0600` 文件中，通过独立私有管道传入解锁分支（不要消费 SDK `stdin`，也不要打印到 `stdout`）。
4. **口令一致性定期核对**：钥匙串处于已解锁状态时，`unlock-keychain` 不会校验口令，因此口令失配往往潜伏到整机重启后才爆发为退出码 `51`。
   - 运行 `scripts/check-keychain-passwords.py --inspect-backups`：脚本仅复制钥匙串到临时目录，先用随机错口令做负向对照，再用正确口令测试，不触碰、不解锁原库。
   - **出现 `code 51` 禁止直接跳网页重登**：若核对脚本确认活跃库或 `*.broken-*` 备份副本可解且 `refreshTokenValid=true`，先备份原库、新建干净钥匙串，再用 `security -i` 通过 stdin（凭据不落盘、不入 argv）把 `Claude Code-credentials-*` 与 `gh:github.com` 迁回新库，触发一次刷新即可无痛复活。
5. **警惕 `opendirectoryd` 卡死**：高内存/swap 压力下，单个隔离用户可能突然报 `Not logged in` 且 `id <user>` 卡顿 300 秒返回 `no such user`。此时凭据完好，在系统原生终端执行 `sudo killall opendirectoryd` 让系统自动拉起服务即可恢复。

---

## 5. 真实文件副本迁移（拒绝跨账号隐私软链）

- **可以复制到各账号的真实副本**：`CLAUDE.md`、自研 `skills/`（解析软链为普通文件）、所需 `settings.json` 与 `hooks/`（同步后校验 `st_nlink == 1` 且无跨用户符号链接）。
- **严禁跨账号软链或共享的隐私内容**：`.claude.json`、`projects/`、`history.jsonl`、`file-history/`、`shell-snapshots/`、`session-env/`、`sessions/`、`cache/`、`downloads/`、`plans/`、`telemetry/`、`debug/`、`backups/`、钥匙串凭据与 `skills/synced/`（某账号同步目录会清理非本账号文件）。

---

## 6. 共享开发工具链与共享 Git `worktree prune` 防误删

### 6.1 共享 `/Volumes/SharedDrive/Toolchains`
- 将通用 CLI（`node`、`npm`、`pnpm`、`gh`、`rg`）安装到共享目录 `/Volumes/SharedDrive/Toolchains`，各隔离用户在 `launch-as-user.zsh` 的 `PATH` 头部引入 `/Volumes/SharedDrive/Toolchains/bin`，并在沙箱中放行该目录。
- **缓存与凭据仍按账号隔离**：npm/pnpm store（`PNPM_CONFIG_STORE_DIR`）、`GH_CONFIG_DIR` 和 GitHub keyring 均保存在各自 `HOME` 中，避免凭据串联。

### 6.2 共享 Git 仓库的 `worktree prune` 惨案
- **根因**：如果隔离账号的沙箱只开放了部分 checkout，却拥有主仓库 `.git` 元数据写权限，此时在受限账号里运行全局 `git worktree prune`（或触发自动 `git gc` / `maintenance`），Git 会把沙箱无权读取的其他工作区误判为“目录已删除”，**直接清空其他人的 worktree 登记**！
- **防御措施**：
  1. 清理脚本只删除自己明确创建的临时 worktree，严禁在 `finally` 里顺手跑全局 `git worktree prune`。
  2. 受限账号的 Git 子进程关闭自动维护（`gc.auto=0`、`maintenance.auto=false`、`gc.worktreePruneExpire=never`）；全局维护统一交由可见全部目录的可信主用户执行。
  3. 任何全局 prune 前先做只读预检：只要有任意登记路径返回 `PermissionError` 或卷离线，立刻中止清理。

---

## 7. 无 Token 跨用户额度查询架构

统一后台（admin 用户）无法也不应该直接读取其他标准用户的专用钥匙串。安全做法是**反过来调用目标用户侧的只读查询入口**：

1. 后台维护一份 `0600` 权限映射表，将每个隔离账号的 `CLAUDE_CONFIG_DIR` 映射到其可信固定启动器与只读参数（如 `--usage-probe`）。
2. 目标用户侧查询程序运行在目标 UID、同一 `sandbox-exec` 与账号专用代理内：
   - **先验出口**：请求出口探测接口核对公网 IP 是否与预期住宅出口一致；不一致或超时立刻中止，**绝不发出账号 API 请求**。
   - **仅吐脱敏字段**：`Authorization` header 经 curl stdin 传递，绝不进命令行参数或日志；仅返回账号标识、订阅套餐（优先按实时 `/api/oauth/profile` 判断，解决在线升级 Pro→Max 后钥匙串快照未刷新问题）与 5h/7d 窗口用量。
   - **凭据自刷新**：查询前如令牌临近过期，由目标用户自己的官方 Claude CLI 发起一次仅初始化的轻量调用完成自动续期，后台插件全程不碰 `accessToken` 和 `refreshToken`。
3. **持久化缓存与 429 退避**：正常结果缓存 5 分钟；遇到 HTTP `429` 后落盘持久化等待 15 分钟，重载和手动刷新均不可绕过，避免雪崩触发更严频控。
