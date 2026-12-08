#!/usr/bin/env python3
"""拼接被终端折行的 `claude auth login` 手动授权链接，并校验 PKCE 参数完整性。

用法：
  # 直接粘贴终端输出（支持原始多行文本，或包含 lines 数组的 JSON）
  python3 -I join_login_url.py <<'EOF'
  ...终端里的折行输出...
  EOF

成功时输出完整单行 URL 并返回 0；若未找到链接或 code_challenge/state 长度不为 43，则报错并返回 1。
"""
import json
import sys
from urllib.parse import parse_qs, urlparse


def extract_url(raw: str) -> str:
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and isinstance(parsed.get("lines"), list):
            lines = parsed["lines"]
        elif isinstance(parsed, list):
            lines = parsed
        else:
            lines = raw.splitlines()
    except json.JSONDecodeError:
        lines = raw.splitlines()

    text = "".join(str(line).rstrip("\r\n") for line in lines)
    start = -1
    for prefix in ("https://claude.ai/", "https://claude.com/"):
        idx = text.find(prefix)
        if idx >= 0 and (start < 0 or idx < start):
            start = idx
    if start < 0:
        sys.exit("没有找到 Claude 登录链接（期望 https://claude.ai/ 或 https://claude.com/）")

    end = text.find("Paste code here", start)
    url = text[start:end if end >= 0 else None].strip()
    url = "".join(url.split())
    return url


def main() -> None:
    raw = sys.stdin.read().strip()
    if not raw:
        sys.exit("标准输入为空：请传入包含折行登录链接的终端输出")

    url = extract_url(raw)
    query = parse_qs(urlparse(url).query)
    print(url)

    for key in ("code_challenge", "state"):
        value = query.get(key, [""])[0]
        if len(value) != 43:
            sys.exit(f"{key} 长度是 {len(value)}，应为 43：链接拼接有误，请重新复制终端原文")


if __name__ == "__main__":
    main()
