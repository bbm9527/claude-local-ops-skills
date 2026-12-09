---
name: adspower-env-config
description: "AdsPower 指纹浏览器自洽环境配置与验收实战手册：解决 macOS UA-CH 锁定 x86 导致的 WebGL 矛盾、iOS Safari 模拟、Linux 浏览器对齐、本地无认证代理防错、物理像素陷阱，以及 6 大体检站 100% 验收方法。凡是要在 AdsPower 里新建、对齐或验收 Claude/Apple 注册与登录环境时使用。"
---

# AdsPower 指纹环境自洽对齐实战手册

本手册沉淀于真实 macOS（Apple Silicon）环境下的长期多账号实测与排障。如果你只需要用网页版 Claude，或需要一个干净隔离的浏览器环境来完成账号注册、充值验证与 Claude Code OAuth 授权，先按本手册配出「自洽过检」的环境，再执行登录操作。

**配套一键脚本**：`scripts/new-env.sh` 已固化下方的 macOS / iOS / Linux 配方、三行备注模板和 6 个体检标签页；`assets/` 目录下也提供了可直接参考的脱敏 JSON 模板。

```bash
# macOS 自洽环境（2019 MBP 16" 配方，用于 Apple/Claude 网页登录与 OAuth 授权）
./scripts/new-env.sh --mac --account claude-01@yourdomain.com --platform claude.ai --proxyid 1 --tags Pro --dry-run

# iOS 模拟环境
./scripts/new-env.sh --ios --account claude-02@yourdomain.com --name "claude-02 (iOS)" --platform claude.ai --proxyid 2 --tags Pro --dry-run

# Linux 环境（需提供目标机真实 UA）
./scripts/new-env.sh --linux --account claude-03@yourdomain.com --platform claude.ai --proxyid 3 --ua "<目标机 navigator.userAgent>" --cores 8 --dry-run
```

---

## 0. 前置与常见环境坑

- **API 凭据管理**：AdsPower 本地接口默认校验 API Key，建议存入仅当前用户可读的文件 `~/.adspower-cli.env`（权限 `0600`）：
  ```bash
  export ADS_API_KEY="<your-adspower-api-key>"
  ```
- **Node.js 运行时注意**：部分环境下新版 Homebrew Node 可能会遇到本地/出站 socket 兼容问题；如果 `ads` CLI 报错异常，建议优先切换到稳定的 LTS 版本（如 Node 22 via nvm）。
- **内核目录有两份**：CLI runtime（通常在 `~/.adspowerCli/chrome_<ver>`）与桌面客户端（macOS 在 `~/Library/Application Support/adspower_global/cwd_global/chrome_<ver>`）各自维护内核，首次使用新内核版本时先用 `ads download-kernel` 拉取。
- **占用锁定**：某环境在 AdsPower 客户端里处于打开状态时，CLI 无法修改或再打开它；修改配置前先关闭对应浏览器窗口。
- **`get-browser-list` 不返回指纹详情**：API 列表接口不直接回显完整 `fingerprint_config`，指纹是否自洽必须启动环境并在**前台可见标签页**实测验证。

---

## 1. 命名、标签与备注约定

建议统一用固定命名与备注格式管理多账号台账：

| 字段 | 规范 | 示例 |
| --- | --- | --- |
| `name` | 账号登录邮箱 | `claude-01@yourdomain.com` |
| `platform` / `username` | 站点域名 / 登录账号 | `claude.ai` / `claude-01@yourdomain.com` |
| `profile_tag_ids` | 登录方式 + 订阅套餐 + 机器标识 | `邮箱登录`、`Pro` / `Max5X` / `Max20X` |
| `remark` | 三行固定格式（5h 用量 / 7d 用量 / 到期时间） | 见下方模板 |

```text
5h: 0% 重置: HH:MM (剩余)
7d: 0% 重置: MM-DD HH:MM (剩余)
会员到期: YYYY-MM-DD HH:MM:SS
```

---

## 2. 配方 A：macOS 自洽环境（强烈推荐）

### 核心踩坑

1. **为什么不能填宿主机的 Apple M 系列 GPU**：AdsPower 对 macOS 环境会统一把 Client Hints（UA-CH）里的 `architecture` 锁定为 **`x86`**，且 API 没有任何字段可以把 arch 改成 `arm`。如果在 `webgl_config` 里硬填宿主机真实的 Apple GPU，**BrowserScan 会直接扣分并报警**：
   > *WebGL vendors vary — Your WebGL vendor does not match your actual hardware information. You appear to be hiding actual hardware information.*（真实性仅 95%）
2. **为什么不能直接用 AdsPower 默认 macOS 预置**：默认预置常见组合是 `Intel Iris Pro`（2015 年老显卡）+ 4 核，搭配最新 macOS 版本（如 macOS 26 / Sequoia 等）在真实苹果硬件历史上是不存在的，同样容易暴露异常。
3. **不要用 Chromium 内核硬伪装 Safari UA**：实测把 `Chrome 153` 内核的 UA 强改成 `Safari 27.0` 后，BrowserScan 会直接报 `Different browser version (-5%)`。

### 自洽配方：2019 MacBook Pro 16"（x86 Intel Mac）

2019 款 16 寸 MacBook Pro 是经典的 Intel x86 + Intel UHD Graphics 630 机型，既被新系统支持，又与 AdsPower 锁死的 `x86` UA-CH 架构完全自洽：

- 内核与 UA 版本对齐：`browser_kernel_config` 的版本与 `random_ua.ua_version` 保持一致（如同为 `"153"`，或根据客户端当前最新可用内核对齐），**优先用 `random_ua` 而非手写自定义 `ua`**（手写固定 `ua` 往往会让 UA-CH `uaFullVersion` 变成假的 `x.0.0.0`）。
- CPU 核心数：`hardware_concurrency: "8"`
- WebGL Vendor：`Google Inc. (Intel Inc.)`
- WebGL Renderer：`ANGLE (Intel, ANGLE Metal Renderer: Intel UHD Graphics 630, Unspecified Version)`
- WebGPU 提示：API 中的 `webgl_config.webgpu.webgpu_switch` 实测对关闭/伪装效果有限，显示 `not support` 时 BrowserScan 并不报警，保持即可。

完整脱敏 JSON 见 `assets/profile-macos-mbp16.example.json`。

---

## 3. 配方 B：iOS 移动环境模拟（可选）

AdsPower API 没有专门的 `iOS` 开关（`platform` 指的是目标网站域名），但可以通过以下组合在需要移动视角时模拟出高自洽的 iPhone Pro Safari 指纹：

| 配置项 | 推荐值 | 原理解析 |
| --- | --- | --- |
| `ua` | iPhone Mobile Safari UA（如 `Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1`） | 设置自定义移动端 UA 后，`navigator.userAgentData` 会自动变为 `undefined`，符合真实 Safari 特征 |
| `webgl_config` | `Apple Inc.` / `Apple GPU` | 与真实 iPhone GPU 一致 |
| `screen_resolution` | `"1206_2622"` | 物理像素；CSS 像素与 DPR 相乘后对齐 iPhone Pro 尺寸 |
| `launch_args` | `["--touch-events=enabled", "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4"]` | **触控模拟关键**：让页面准确识别 `maxTouchPoints=5`、`(pointer: coarse)=true`、`(hover: none)=true` |

> **脚本防错提示**：通过 API 创建 iOS 环境后再补 `launch_args` 时，必须使用 `create-browser` 返回的精确 `profile_id`，切忌按 `name` 反查（PC 与 iOS 同名时会误改另一个环境）。详见 `assets/profile-ios-iphone.example.json`。

---

## 4. 配方 C：Linux 环境（对齐远端服务器 Chrome）

当网页端需要与某台 Linux 服务器上的浏览器特征对齐时（完整 JSON 见 `assets/profile-linux.example.json`）：

- `ua`：直接使用目标机上真实测得的 `navigator.userAgent`。
- `hardware_concurrency`：对齐目标机实际核心数。
- WebGL（无独显 Linux 常见 SwiftShader 软件渲染）：
  - `unmasked_vendor`: `Google Inc. (Google)`
  - `unmasked_renderer`: `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`
- **WebGPU 取舍**：在 macOS 宿主机模拟 Linux 时，单纯的启动参数往往关不掉 WebGPU，可能露出宿主的 `apple/metal-3`。如果目标站严查此项，可评估是否设 `gpu: "2"`（注意这会连带关闭 WebGL）。

---

## 5. 屏幕分辨率与代理配置避坑

### 5.1 屏幕分辨率是「物理像素」

- 在 AdsPower 配置中，`screen_resolution` 遵循物理像素语义（例如在 2x 屏下填 `"3024_1900"`，页面读到的 CSS 视口才是 `1512×950`；若误填 `"1512_950"`，页面会缩成 `756×475`）。只想跟随宿主机时填 `"none"`。
- 修改 `screen_resolution` 往往会同步改变真实窗口尺寸；如果只想指定窗口大小，建议改用 `launch_args`。

### 5.2 强烈建议：使用本地无认证回环代理（`127.0.0.1:<port>`）

1. **避免直接填需要账密认证的远端代理**：实际测试中，AdsPower 直接填远端账密代理较容易出现 `ERR_PROXY_CONNECTION_FAILED`；把代理认证和路由交给本机 Surge / Mihomo，再通过 `http-listen = 127.0.0.1:1808x` + `IN-PORT` 规则映射到不同远端住宅出口，AdsPower 只需配置本地无认证 HTTP 代理 `127.0.0.1:1808x`，稳定性最高。
2. **避免直接 IP 连接自定义证书 TLS 代理**：如果远端代理需要用 IP + 自定义证书，AdsPower 自动定位/时区检测会因为校验不过证书而失效，全部退回默认时区（例如全部回退为 `America/New_York`，与洛杉矶/芝加哥实际出口矛盾）。通过本机 Surge 中转后，自动时区或显式钉住对应城市的 IANA 时区都能稳定生效。
3. **WebRTC 与 QUIC**：始终禁用 WebRTC 公网 IP 泄漏，并配置禁用 QUIC / 非代理 UDP 出口，防止真实本地地址通过 UDP/STUN 泄漏。
4. **内联代理与 `proxyid` 优先级**：通过 API 从托管代理改为自定义 `user_proxy_config` 时，必须同时把 `"proxyid": ""` 清空，否则托管 `proxyid` 会持续覆盖新配置。

---

## 6. 六大体检站与测量铁律

建议把以下 6 个检测站放进新建模板的 `tabs` 里，环境建好后逐一打开核对：

| # | 体检站点 | 关注重点 |
| --- | --- | --- |
| 1 | `https://www.browserscan.net/` | 总真实性需达 **100%**；不得出现 `WebGL vendors vary` 或浏览器版本矛盾 |
| 2 | `https://browserleaks.com/` | WebGL、字体、时区、WebRTC、DNS 全面自洽 |
| 3 | `https://www.ip2location.com/demo` | 公网出口 IP、ISP 运营商、城市和时区与预期住宅出口一致 |
| 4 | `https://ping0.cc/` | 风控评分、是否原生住宅属性、时区与经纬度一致性 |
| 5 | `https://ip.net.coffee/claude/` | Claude 专项信任分、住宅标识、DNS/WebRTC 无泄漏 |
| 6 | `https://ipinfo.cv/claude-ai-check` | 安全分与真人/机器流量画像（注：未完成页面人机验证前的「高风险」提示只是占位状态，验证后再读数） |

### 测量铁律：只在前台可见标签页读数

某些 Chromium 指纹内核对**后台/隐藏标签页**会返回 `outerWidth = 0`、`outerHeight = 0` 或把 `inner` 折算成物理像素。用 CDP 或脚本巡检几何参数与环境状态时，**必须确保目标页面满足 `document.visibilityState === 'visible'`**，否则会读出失真的假故障数据。

---

## 7. 一键速查：9 个高频踩坑对照表

| # | 常见错误做法 | 正确做法 |
| --- | --- | --- |
| 1 | 在后台标签页用脚本测窗口几何参数 | 只在 `document.visibilityState === 'visible'` 的前台页读取 |
| 2 | macOS 环境里配宿主真实的 Apple M 系列 GPU | AdsPower 锁死 `x86` UA-CH，改配 2019 MBP 16"（8 核 + Intel UHD 630） |
| 3 | 信任默认 macOS 预置（Iris Pro + 4 核） | 老硬件配新系统不自洽，务必显式覆盖为 UHD 630 + 8 核 |
| 4 | 在 Chrome 内核环境强行伪装 Safari UA | 会触发 BrowserScan `Different browser version (-5%)`，保持 Chrome UA |
| 5 | `screen_resolution` 按 CSS 分辨率填 `1512_950` | 它是物理像素语义，2x 屏需填 `3024_1900` 或 `none` |
| 6 | 直接在 AdsPower 里填需要认证的远端 TLS 代理 | 改为本机 Surge `http-listen` 无认证回环端口 `127.0.0.1:1808x` |
| 7 | 手写自定义桌面 `ua` 精确对齐版本 | 易导致 UA-CH `uaFullVersion` 变成 `x.0.0.0`，桌面端优先用 `random_ua` |
| 8 | 改自定义代理时忘了清空 `proxyid` | `proxyid` 优先级高于 `user_proxy_config`，必须显式置空 `""` |
| 9 | 修改指纹配置后不重启浏览器直接测 | 指纹配置仅在关闭并重新打开该环境后生效 |
