#!/usr/bin/env bash
# new-env.sh — 按 adspower-env-config 手册一键生成或创建自洽的 AdsPower 环境
#
# 用法示例：
#   ./new-env.sh --mac --account claude-01@yourdomain.com --platform claude.ai --proxyid 1 --tags Pro --dry-run
#   ./new-env.sh --ios --account claude-02@yourdomain.com --name "claude-02 (iOS)" --platform claude.ai --proxyid 2 --tags Pro --dry-run
#   ./new-env.sh --linux --account claude-03@yourdomain.com --platform claude.ai --proxyid 3 --tags Pro \
#                --ua "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36" --cores 16 --dry-run
#
# 可选参数：
#   --name <环境名称>          默认等于 --account
#   --remark <多行备注>        默认生成 5h/7d/会员到期 三行模板
#   --cores <核数>             覆盖 CPU 核数
#   --ua <UA字符串>            覆盖 User-Agent（--linux 必填）
#   --webgl-vendor <厂商>      覆盖 WebGL Vendor
#   --webgl-renderer <渲染器>  覆盖 WebGL Renderer
#   --kernel <版本号>          Chromium 内核版本（mac/ios 默认 153，linux 默认 150）
#   --dry-run                  仅打印并校验请求体，不调用本地 AdsPower API
#   --open                     创建后立即打开该环境
set -euo pipefail

# 如本机通过 nvm 安装了 Node 22，优先加入 PATH（可选）
if [ -d "$HOME/.nvm/versions/node" ]; then
  NODE22_BIN="$(find "$HOME/.nvm/versions/node" -maxdepth 2 -type d -name "v22.*" 2>/dev/null | sort -V | tail -n 1)/bin"
  if [ -d "$NODE22_BIN" ]; then
    export PATH="$NODE22_BIN:$PATH"
  fi
fi

# 自动加载本地凭据文件（若存在）
if [ -f "$HOME/.adspower-cli.env" ]; then
  # shellcheck source=/dev/null
  source "$HOME/.adspower-cli.env"
fi

KIND="" ACCOUNT="" PLATFORM="" PROXYID="" TAGS="Pro" REMARK="" CORES="" UA="" WGLV="" WGLR="" NAME="" KERNEL="" DRY=0 OPENIT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --mac) KIND=mac ;;
    --ios) KIND=ios ;;
    --linux) KIND=linux ;;
    --account) ACCOUNT="${2:-}"; shift ;;
    --name) NAME="${2:-}"; shift ;;
    --platform) PLATFORM="${2:-}"; shift ;;
    --proxyid) PROXYID="${2:-}"; shift ;;
    --tags) TAGS="${2:-}"; shift ;;
    --remark) REMARK="${2:-}"; shift ;;
    --cores) CORES="${2:-}"; shift ;;
    --ua) UA="${2:-}"; shift ;;
    --webgl-vendor) WGLV="${2:-}"; shift ;;
    --webgl-renderer) WGLR="${2:-}"; shift ;;
    --kernel) KERNEL="${2:-}"; shift ;;
    --dry-run) DRY=1 ;;
    --open) OPENIT=1 ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "未知参数: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -n "$KIND" ]     || { echo "缺少环境类型参数：--mac / --ios / --linux" >&2; exit 2; }
[ -n "$ACCOUNT" ]  || { echo "缺少 --account" >&2; exit 2; }
[ -n "$PLATFORM" ] || { echo "缺少 --platform（站点域名，如 claude.ai 或 apple.com）" >&2; exit 2; }
[ -n "$PROXYID" ]  || { echo "缺少 --proxyid（AdsPower 代理管理 ID）" >&2; exit 2; }

TAGFILE="$(mktemp)"
trap 'rm -f "$TAGFILE"' EXIT

if [ "$DRY" = 0 ]; then
  command -v ads >/dev/null 2>&1 || { echo "未找到 ads CLI，请先安装并确保其在 PATH 中" >&2; exit 3; }
  ads status >/dev/null 2>&1 || { echo "AdsPower runtime 未运行：请先执行 ADS_API_KEY=<key> ads start" >&2; exit 3; }
  ads get-tag-list '{}' > "$TAGFILE" 2>/dev/null
else
  echo '{"list":[]}' > "$TAGFILE"
fi

PAYLOAD=$(python3 - "$TAGFILE" "$KIND" "$ACCOUNT" "$PLATFORM" "$PROXYID" "$TAGS" "$REMARK" "$CORES" "$UA" "$WGLV" "$WGLR" "$NAME" "$KERNEL" "$DRY" <<'PY'
import json
import sys

tagfile, kind, account, platform, proxyid, tags, remark, cores, ua, wglv, wglr, name, kernel, dry = sys.argv[1:15]
dry_run = dry == "1"

raw = open(tagfile, encoding="utf-8").read()
idx = raw.find('{\n  "list"')
if idx < 0:
    idx = raw.find('{"list"')
tag_data = json.loads(raw[idx:] if idx >= 0 else raw)
tags_by_name = {t["name"]: t["id"] for t in tag_data.get("list", [])}

want = [t.strip() for t in tags.split(",") if t.strip()]
if dry_run:
    tag_ids = [tags_by_name.get(t, f"<TAG_ID:{t}>") for t in want]
else:
    missing = [t for t in want if t not in tags_by_name]
    if missing:
        sys.exit("标签不存在：%s（现有：%s）" % (",".join(missing), ",".join(tags_by_name)))
    tag_ids = [tags_by_name[t] for t in want]

SITES = [
    "https://www.browserscan.net/",
    "https://browserleaks.com/",
    "https://www.ip2location.com/demo",
    "https://ping0.cc/",
    "https://ip.net.coffee/claude/",
    "https://ipinfo.cv/claude-ai-check",
]

if kind == "mac":
    # AdsPower 对 macOS 环境统一把 UA-CH architecture 写成 x86，
    # 因此 GPU 必须匹配 Intel x86（推荐 2019 MBP 16"：8 核 + Intel UHD Graphics 630）
    kver = kernel or "153"
    fp = {
        "browser_kernel_config": {"type": "chrome", "version": kver},
        "random_ua": {"ua_version": [kver], "ua_system_version": ["Mac OS X 26"]},
        "webgl": "2",
        "webgl_config": {
            "unmasked_vendor": wglv or "Google Inc. (Intel Inc.)",
            "unmasked_renderer": wglr or "ANGLE (Intel, ANGLE Metal Renderer: Intel UHD Graphics 630, Unspecified Version)",
        },
        "hardware_concurrency": cores or "8",
    }
    extra_launch_args = None
elif kind == "ios":
    # iOS 指纹：自定义 Safari UA（userAgentData=undefined）+ Apple GPU + 物理像素 + 触控启动参数
    kver = kernel or "153"
    fp = {
        "browser_kernel_config": {"type": "chrome", "version": kver},
        "ua": ua or (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"
        ),
        "webgl": "2",
        "webgl_config": {
            "unmasked_vendor": wglv or "Apple Inc.",
            "unmasked_renderer": wglr or "Apple GPU",
        },
        "hardware_concurrency": cores or "6",
        "screen_resolution": "1206_2622",
    }
    extra_launch_args = [
        "--window-size=402,874",
        "--force-device-scale-factor=3",
        "--touch-events=enabled",
        "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
    ]
else:  # linux
    if not ua:
        sys.exit("--linux 模式必须通过 --ua 指定目标机的真实 User-Agent")
    kver = kernel or "150"
    fp = {
        "browser_kernel_config": {"type": "chrome", "version": kver},
        "ua": ua,
        "webgl": "2",
        "webgl_config": {
            "unmasked_vendor": wglv or "Google Inc. (Google)",
            "unmasked_renderer": wglr or "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)",
        },
        "hardware_concurrency": cores or "16",
    }
    extra_launch_args = None

payload = {
    "name": (name or account),
    "group_id": "0",
    "proxyid": str(proxyid),
    "platform": platform,
    "username": account,
    "profile_tag_ids": tag_ids,
    "remark": remark or (
        "5h: 0% 重置: xh:ym\n"
        "7d: 0% 重置: xh:ym\n"
        "会员到期: YYYY-MM-DD HH:MM:SS"
    ),
    "tabs": SITES,
    "fingerprint_config": fp,
}
if extra_launch_args:
    payload["launch_args"] = extra_launch_args

print(json.dumps(payload, ensure_ascii=False))
PY
) || { echo "$PAYLOAD" >&2; exit 4; }

echo "--- payload ---"
echo "$PAYLOAD" | python3 -m json.tool --no-ensure-ascii

if [ "$DRY" = 1 ]; then
  echo "(dry-run，未实际创建环境)"
  exit 0
fi

CREATE_OUT=$(ads create-browser "$PAYLOAD" 2>&1 | grep -v -E "UNDICI|trace-warnings" || true)
printf '%s\n' "$CREATE_OUT" | tail -n 6
# 必须直接提取 create 返回的 profile_id，避免按 name 反查误改同名环境
NEWID=$(printf '%s' "$CREATE_OUT" | sed -n 's/.*"profile_id"[": ]*"\([A-Za-z0-9]*\)".*/\1/p' | head -n 1)
if [ -z "$NEWID" ]; then
  echo "警告：未解析到 profile_id，后续 launch_args 补写跳过" >&2
fi

if [ "$KIND" = "ios" ] && [ -n "$NEWID" ]; then
  echo "补写 iOS 触控与视口 launch_args 到 $NEWID"
  ARGS_JSON=$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1:]))' \
    --window-size=402,874 \
    --force-device-scale-factor=3 \
    --touch-events=enabled \
    --blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4)
  ads update-browser "{\"profile_id\":\"$NEWID\",\"launch_args\":$ARGS_JSON}" 2>&1 | grep -v -E "UNDICI|trace-warnings" | tail -n 2 || true
fi

echo ""
echo "验收清单（请在打开环境后的【前台可见标签页】逐项核对）："
echo "  1. BrowserScan       真实性=100%，无 'WebGL vendors vary / hiding actual hardware'"
echo "  2. BrowserLeaks      WebGL / 字体 / 时区 / WebRTC 全部自洽"
echo "  3. IP2Location       出口 IP / 城市 / 时区与住宅代理一致"
echo "  4. ping0.cc          风控评分、原生 IP 与时区经纬度一致"
echo "  5. ip.net.coffee     Claude 专项信任分、时区一致、无 DNS/WebRTC 泄漏"
echo "  6. ipinfo.cv         通过人机验证后确认安全分与真人流量比例"

if [ "$OPENIT" = 1 ] && [ -n "${NEWID:-}" ]; then
  ads open-browser "$NEWID" 2>&1 | grep -v -E "UNDICI|trace-warnings" | tail -n 4 || true
fi
