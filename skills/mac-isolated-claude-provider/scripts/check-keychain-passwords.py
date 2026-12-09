#!/usr/bin/env python3
"""只读核对隔离账号的专用钥匙串口令是否与口令文件一致，并可选检查备份库的可恢复性。

核心特性：
- 严格只读：把钥匙串复制到 /tmp 临时目录中再以目标用户解锁副本；原钥匙串绝不解锁、绝不修改。
- 负向对照：先用随机错误口令试解副本；若错误口令也“成功”（说明系统把副本视作已解锁），直接判为无法判定。
- --inspect-backups：一并只读检查活跃库与备份库中是否存在未过期的 Claude OAuth refreshToken 和 GitHub 凭据元数据，
  绝不输出任何明文口令或令牌，也不修改备份文件名。

典型用法（需以 root 运行）：
  sudo python3 -I check-keychain-passwords.py \\
    --cred-glob "/Users/<admin_user>/.paseo/*/local-user-credential.json" \\
    --inspect-backups

退出码：
  0 = 全部活跃钥匙串一致
  1 = 存在不一致、缺失或无法判定项
  2 = 运行条件不满足（非 root 或未找到口令文件）

已知限制：security unlock-keychain -p 会使口令短暂出现在进程参数中，请在受控单机环境运行。
"""
import argparse
import datetime
import glob
import json
import os
import pwd
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_CRED_GLOB = os.path.expanduser("~/.paseo/*/local-user-credential.json")
DEFAULT_KEYCHAIN_GLOB = "claude-*.keychain-db"

FIX = {
    "keychain-mismatch": (
        "钥匙串口令与口令文件不一致。知道旧口令时，以目标用户执行 security set-keychain-password 同步；"
        "不知道旧口令时，先用 --inspect-backups 检查备份库是否有可迁移凭据，再决定是否重建并重登。"
    ),
    "user-mismatch": (
        "本机用户口令与口令文件不一致。请确认用户口令是否被修改并同步口令文件；"
        "注意：修改 macOS 用户口令不会自动同步专用钥匙串口令。"
    ),
    "missing": "未找到专用钥匙串，Provider 无法保存或读取登录令牌，请按手册重建专用钥匙串。",
}


def run_as(user: str, *args: str, timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["/usr/bin/sudo", "-n", "-u", user, *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def unlock(user: str, password: str, path: str):
    try:
        res = run_as(user, "/usr/bin/security", "unlock-keychain", "-p", password, path)
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        return None


def user_password_ok(user: str, password: str) -> bool:
    res = subprocess.run(
        ["/usr/bin/dscl", ".", "-authonly", user, password],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return res.returncode == 0


def fmt_ms(ms):
    if not isinstance(ms, (int, float)) or ms <= 0:
        return None
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def inspect_unlocked_copy(user: str, copy_path: str) -> dict:
    meta = {
        "hasClaudeCredentials": False,
        "hasGithubCredentials": False,
        "claudeService": None,
        "accessTokenExpiresAt": None,
        "refreshTokenExpiresAt": None,
        "refreshTokenValid": False,
        "subscriptionType": None,
    }
    try:
        dump = run_as(user, "/usr/bin/security", "dump-keychain", copy_path)
    except subprocess.TimeoutExpired:
        return meta
    if dump.returncode != 0:
        return meta

    entries = []
    cur_svce, cur_acct = None, None
    for line in dump.stdout.splitlines():
        if line.startswith("class:"):
            if cur_svce:
                entries.append((cur_svce, cur_acct))
            cur_svce, cur_acct = None, None
        m_svce = re.search(r'"svce"<blob>="([^"]+)"', line)
        if m_svce:
            cur_svce = m_svce.group(1)
        m_acct = re.search(r'"acct"<blob>="([^"]+)"', line)
        if m_acct:
            cur_acct = m_acct.group(1)
    if cur_svce:
        entries.append((cur_svce, cur_acct))

    meta["hasGithubCredentials"] = any(s == "gh:github.com" for s, _ in entries)
    claude_entries = [(s, a) for s, a in entries if s.startswith("Claude Code-credentials")]
    if not claude_entries:
        return meta

    svce, acct = claude_entries[0]
    meta["hasClaudeCredentials"] = True
    meta["claudeService"] = svce
    cmd = ["/usr/bin/security", "find-generic-password", "-s", svce]
    if acct:
        cmd.extend(["-a", acct])
    cmd.extend(["-w", copy_path])
    try:
        found = run_as(user, *cmd)
    except subprocess.TimeoutExpired:
        return meta
    if found.returncode != 0:
        return meta
    try:
        oauth = (json.loads(found.stdout.strip()) or {}).get("claudeAiOauth") or {}
    except json.JSONDecodeError:
        return meta

    meta["accessTokenExpiresAt"] = fmt_ms(oauth.get("expiresAt"))
    rt_ms = oauth.get("refreshTokenExpiresAt")
    meta["refreshTokenExpiresAt"] = fmt_ms(rt_ms)
    meta["refreshTokenValid"] = bool(oauth.get("refreshToken")) and (
        isinstance(rt_ms, (int, float)) and rt_ms / 1000 > time.time()
    )
    meta["subscriptionType"] = oauth.get("subscriptionType")
    return meta


def probe_keychain_file(user: str, pw, password: str, path: str, inspect_meta: bool = False):
    tmp = tempfile.mkdtemp(prefix="kc-check-")
    meta = None
    try:
        os.chown(tmp, pw.pw_uid, pw.pw_gid)
        os.chmod(tmp, 0o700)
        copy_path = os.path.join(tmp, "copy.keychain-db")
        shutil.copy2(path, copy_path)
        os.chown(copy_path, pw.pw_uid, pw.pw_gid)
        os.chmod(copy_path, 0o600)
        # 负向对照：随机错口令必须失败
        wrong = unlock(user, secrets.token_urlsafe(24), copy_path)
        if wrong is not False:
            return "undetermined", None
        right = unlock(user, password, copy_path)
        if right and inspect_meta:
            meta = inspect_unlocked_copy(user, copy_path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if right is None:
        return "timeout", None
    return ("ok" if right else "keychain-mismatch"), meta


def list_backup_keychains(pw_dir: str, keychain_glob: str):
    candidates = sorted(glob.glob(os.path.join(pw_dir, "Library", "Keychains", f"{keychain_glob}.*")))
    return [
        p for p in candidates
        if os.path.isfile(p) and not p.endswith(("-shm", "-wal", "-journal"))
    ]


def check_one(path: str, keychain_glob: str, inspect_backups: bool = False):
    provider = os.path.basename(os.path.dirname(path))
    with open(path, encoding="utf-8") as fh:
        cred = json.load(fh)
    user, password = cred.get("username"), cred.get("password")
    if not user or not password:
        return [{
            "provider": provider,
            "user": user,
            "status": "unreadable",
            "detail": "口令文件缺少 username 或 password 字段",
            "is_active": True,
        }]
    try:
        pw = pwd.getpwnam(user)
    except KeyError:
        return [{
            "provider": provider,
            "user": user,
            "status": "no-user",
            "detail": "本机不存在该系统用户（如确定用户存在，先排查 opendirectoryd 是否卡死）",
            "is_active": True,
        }]

    results = []
    keychains = sorted(glob.glob(os.path.join(pw.pw_dir, "Library", "Keychains", keychain_glob)))
    if not keychains:
        results.append({
            "provider": provider,
            "user": user,
            "status": "missing",
            "detail": FIX["missing"],
            "is_active": True,
            **({"kind": "active"} if inspect_backups else {}),
        })
    else:
        keychain = keychains[0]
        user_ok = user_password_ok(user, password)
        probe_status, meta = probe_keychain_file(user, pw, password, keychain, inspect_meta=inspect_backups)
        if probe_status == "undetermined":
            status = "undetermined"
            detail = "错误口令对照未失败，无法判定（副本可能被系统视作已解锁）"
        elif probe_status == "timeout":
            status = "undetermined"
            detail = "解锁副本超时"
        elif probe_status == "ok":
            status = "ok" if user_ok else "user-mismatch"
            note = "" if user_ok else "；但" + FIX["user-mismatch"]
            detail = "钥匙串口令与口令文件一致" + note
        else:
            status = "keychain-mismatch"
            detail = FIX["keychain-mismatch"]
            if not user_ok:
                detail += " 另外，" + FIX["user-mismatch"]

        entry = {"provider": provider, "user": user, "status": status, "detail": detail, "is_active": True}
        if inspect_backups:
            entry.update({"kind": "active", "path": keychain})
            if meta:
                entry.update(meta)
                entry["recoverable"] = status in ("ok", "user-mismatch") and bool(meta.get("refreshTokenValid"))
            else:
                entry["recoverable"] = False
        results.append(entry)

    if inspect_backups:
        for bpath in list_backup_keychains(pw.pw_dir, keychain_glob):
            b_status, b_meta = probe_keychain_file(user, pw, password, bpath, inspect_meta=True)
            norm_status = "undetermined" if b_status == "timeout" else b_status
            if b_status == "ok":
                b_detail = "备份可用口令文件解锁"
            elif b_status == "timeout":
                b_detail = "解锁备份副本超时"
            elif b_status == "undetermined":
                b_detail = "错误口令对照未失败，无法判定"
            else:
                b_detail = "备份口令与口令文件不一致"
            b_entry = {
                "provider": provider,
                "user": user,
                "kind": "backup",
                "path": bpath,
                "status": norm_status,
                "detail": b_detail,
                "is_active": False,
            }
            if b_meta:
                b_entry.update(b_meta)
                b_entry["recoverable"] = b_status == "ok" and bool(b_meta.get("refreshTokenValid"))
            else:
                b_entry["recoverable"] = False
            results.append(b_entry)

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="只读核对隔离账号专用钥匙串口令与口令文件是否一致。")
    parser.add_argument(
        "--cred-glob",
        default=os.environ.get("ISOLATED_CRED_GLOB", DEFAULT_CRED_GLOB),
        help="本地口令文件匹配路径（默认：~/.paseo/*/local-user-credential.json）",
    )
    parser.add_argument(
        "--keychain-glob",
        default=os.environ.get("ISOLATED_KEYCHAIN_GLOB", DEFAULT_KEYCHAIN_GLOB),
        help="目标用户 ~/Library/Keychains/ 下的专用钥匙串文件名匹配模式（默认：claude-*.keychain-db）",
    )
    parser.add_argument(
        "--inspect-backups",
        action="store_true",
        help="一并只读检查活跃库与备份钥匙串中的凭据元数据与 refreshToken 可恢复性。",
    )
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("需要以 root 权限运行本脚本（sudo python3 -I ...）", file=sys.stderr)
        return 2
    files = sorted(glob.glob(args.cred_glob))
    if not files:
        print(f"未找到口令文件（匹配模式：{args.cred_glob}）", file=sys.stderr)
        return 2

    bad = 0
    for path in files:
        for item in check_one(path, args.keychain_glob, inspect_backups=args.inspect_backups):
            is_active = item.pop("is_active")
            if is_active and item["status"] != "ok":
                bad += 1
            print(json.dumps(item, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
