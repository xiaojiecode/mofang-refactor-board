#!/usr/bin/env python3
"""CLI for mofang-refactor-board: self-update, plan query, task lookup, and progress/blocker/feasibility reporting.

Zero external dependencies (Python 3.9+ stdlib + git; optional `gh` for --via-issue, HTTPS fallback for self-update).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

SKILL_VERSION = "2.1.0"
DEFAULT_REPO = "xiaojiecode/mofang-refactor-board"
DEFAULT_REMOTE = f"https://github.com/{DEFAULT_REPO}.git"
PAGES_URL = "https://xiaojiecode.github.io/mofang-refactor-board/"
RAW_BASE_URL = f"https://raw.githubusercontent.com/{DEFAULT_REPO}/main"
SKILL_REL_FILES = ("manifest.json", "SKILL.md", "scripts/board_cli.py")

VALID_STATUS = {"todo", "in_progress", "blocked", "done", "cut"}
VALID_SEV = {"P0", "P1", "P2"}

SELF_SCRIPT_PATH = Path(__file__).resolve()
SELF_SKILL_DIR = SELF_SCRIPT_PATH.parent.parent

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
    ("GitHub PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("API Secret Key", re.compile(r"sk-[A-Za-z0-9_-]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Bearer Token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{24,}")),
    ("完整手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("macOS 个人绝对路径", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("Windows 个人绝对路径", re.compile(r"(?i)[A-Z]:\\Users\\[A-Za-z0-9._-]+\\")),
    ("本地 file:// 个人路径", re.compile(r"file:///Users/")),
    ("私有凭据目录", re.compile(r"\.codex/private")),
    ("生产数据库实例标识", re.compile(r"pro-ali-hz-[A-Za-z0-9_-]+")),
    ("内网敏感域名", re.compile(r"(?i)(?:bagusgo\.com|lingjianghz\.cn|beststarai\.com)")),
    ("内网私有服务器 IP", re.compile(r"(?<!\d)10\.(?:0|60)\.\d{1,3}\.\d{1,3}(?!\d)")),
]


def now_cst() -> dt.datetime:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))


def now_iso() -> str:
    return now_cst().isoformat(timespec="seconds")


def level_from_score(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 60:
        return "medium"
    if score >= 40:
        return "at_risk"
    return "blocked"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return s[:28] or "update"


def check_no_secrets(*texts: str) -> None:
    joined = "\n".join(t for t in texts if t)
    for label, pat in SECRET_PATTERNS:
        m = pat.search(joined)
        if m:
            snippet = m.group(0)[:24]
            raise SystemExit(f"安全阻断：输入内容疑似包含【{label}】（命中片段 '{snippet}'），已取消写入与推送。")


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    # Normalize CRLF -> LF so Windows and macOS compare identically
    return sha256_bytes(path.read_bytes().replace(b"\r\n", b"\n"))


def read_skill_version(skill_dir: Path) -> str:
    mf = skill_dir / "manifest.json"
    if mf.is_file():
        try:
            return str(json.loads(mf.read_text(encoding="utf-8")).get("version") or "1.0.0")
        except (OSError, json.JSONDecodeError):
            pass
    return "1.0.0"


def resolve_repo_dir() -> Path:
    env_dir = os.environ.get("MOFANG_BOARD_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    # If running directly inside a cloned mofang-refactor-board repo
    repo_candidate = SELF_SKILL_DIR.parent.parent
    if (repo_candidate / "board.config.json").is_file() and (repo_candidate / "data" / "lanes").is_dir():
        cwd = Path.cwd().resolve()
        if cwd == repo_candidate or repo_candidate in cwd.parents:
            return repo_candidate
    cwd = Path.cwd().resolve()
    if (cwd / "board.config.json").is_file() and (cwd / "data" / "lanes").is_dir():
        return cwd
    return Path.home() / ".cache" / "mofang-refactor-board"


def ensure_repo(repo_dir: Path, pull: bool = True, auto_update_skill: bool = True) -> None:
    if not (repo_dir / ".git").exists():
        if repo_dir.exists() and any(repo_dir.iterdir()):
            raise SystemExit(f"本地目录 {repo_dir} 已存在但不是 Git 仓库，请清理或设置 MOFANG_BOARD_DIR。")
        repo_dir.parent.mkdir(parents=True, exist_ok=True)
        print(f"首次使用，正在克隆 {DEFAULT_REMOTE} -> {repo_dir}")
        res = run(["git", "clone", DEFAULT_REMOTE, str(repo_dir)], check=False)
        if res.returncode != 0:
            raise SystemExit(f"克隆失败：{res.stderr.strip()}")
    elif pull:
        res = run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=repo_dir, check=False)
        if res.returncode != 0:
            raise SystemExit(f"git pull --rebase 失败（请检查网络或本地冲突）：{res.stderr.strip()}")
    if pull and auto_update_skill:
        sync_installed_skills_from_repo(repo_dir, install=False, target_scope="auto", quiet_if_current=True)


def find_workspace_root(exclude_repo: Path) -> Path | None:
    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if candidate == Path.home() or candidate == candidate.parent:
            break
        if candidate == exclude_repo:
            return None
        if (candidate / ".agents" / "skills").is_dir() or (candidate / "AGENTS.md").is_file() or (candidate / ".git").exists():
            return candidate
    return None


def ensure_claude_link_or_copy(agents_skill_dir: Path, claude_skills_parent: Path) -> str | None:
    """Keep .claude/skills/mofang-sprint-board linked (or copied on Windows fallback) to .agents/skills/mofang-sprint-board."""
    claude_skills_parent.mkdir(parents=True, exist_ok=True)
    link_path = claude_skills_parent / "mofang-sprint-board"
    rel_target = Path("..") / ".." / ".agents" / "skills" / "mofang-sprint-board"
    if link_path.is_symlink():
        try:
            if link_path.resolve() == agents_skill_dir.resolve():
                return None
        except OSError:
            pass
        link_path.unlink()
    elif link_path.exists():
        # Already a real directory; caller will sync files directly into it
        return None
    try:
        link_path.symlink_to(rel_target, target_is_directory=True)
        return f"{link_path} -> {rel_target} (symlink)"
    except OSError:
        copy_skill_files(agents_skill_dir, link_path)
        return f"{link_path} (copied)"


def copy_skill_files(src_dir: Path, dst_dir: Path) -> list[str]:
    changed: list[str] = []
    for rel in SKILL_REL_FILES:
        sp = src_dir / rel
        if not sp.is_file():
            continue
        dp = dst_dir / rel
        if sha256_file(sp) == sha256_file(dp):
            continue
        dp.parent.mkdir(parents=True, exist_ok=True)
        tmp = dp.with_suffix(dp.suffix + ".tmp")
        shutil.copy2(sp, tmp)
        if rel.endswith(".py"):
            try:
                tmp.chmod(0o755)
            except OSError:
                pass
        try:
            os.replace(tmp, dp)
        except OSError:
            # Windows fallback if file handle is briefly open
            dp.write_bytes(sp.read_bytes())
            tmp.unlink(missing_ok=True)
        changed.append(rel)
    return changed


def discover_sync_targets(repo_dir: Path, install: bool, target_scope: str) -> tuple[list[Path], list[tuple[Path, Path]]]:
    """Return (real_dirs_to_sync, claude_symlink_pairs_to_ensure)."""
    repo_src = (repo_dir / "skill" / "mofang-sprint-board").resolve()
    candidates: list[Path] = []
    claude_pairs: list[tuple[Path, Path]] = []

    home = Path.home()
    ws = find_workspace_root(repo_dir.resolve())

    if not install:
        # Auto / regular self-update: update all ALREADY installed copies
        check_paths = [
            SELF_SKILL_DIR,
            home / ".agents" / "skills" / "mofang-sprint-board",
            home / ".claude" / "skills" / "mofang-sprint-board",
            home / ".codex" / "skills" / "mofang-sprint-board",
        ]
        if ws:
            check_paths.extend([
                ws / ".agents" / "skills" / "mofang-sprint-board",
                ws / ".claude" / "skills" / "mofang-sprint-board",
            ])
        for p in check_paths:
            if p.exists() or p.is_symlink():
                candidates.append(p)
    else:
        want_ws = target_scope in ("workspace", "all")
        want_global = target_scope in ("global", "all")
        if target_scope not in ("workspace", "global", "all"):
            # Custom explicit target path
            candidates.append(Path(target_scope).expanduser())
        if want_ws:
            if ws is None:
                if target_scope == "workspace":
                    ws = Path.cwd().resolve()
            if ws is not None and ws != repo_dir.resolve():
                ws_agents = ws / ".agents" / "skills" / "mofang-sprint-board"
                candidates.append(ws_agents)
                if (ws / ".claude").exists() or (ws / ".claude" / "skills").exists() or os.name != "nt":
                    claude_pairs.append((ws_agents, ws / ".claude" / "skills"))
        if want_global:
            g_agents = home / ".agents" / "skills" / "mofang-sprint-board"
            candidates.append(g_agents)
            if (home / ".claude").exists() or os.name != "nt":
                claude_pairs.append((g_agents, home / ".claude" / "skills"))
            if (home / ".codex").exists():
                candidates.append(home / ".codex" / "skills" / "mofang-sprint-board")

    # Deduplicate by resolved destination so symlinks pointing to repo_src or sibling .agents aren't clobbered
    real_targets: list[Path] = []
    seen_resolved: set[Path] = {repo_src}
    # Process non-symlinks first so symlinks pointing to them get skipped cleanly
    ordered = sorted(candidates, key=lambda p: 1 if p.is_symlink() else 0)
    for p in ordered:
        try:
            res = p.resolve()
        except OSError:
            res = p
        if res in seen_resolved:
            continue
        if p.is_symlink() and not p.exists():
            # Broken symlink: remove and recreate directory
            p.unlink(missing_ok=True)
            res = p.resolve()
        seen_resolved.add(res)
        real_targets.append(p)

    return real_targets, claude_pairs


def fetch_skill_via_https(fallback_dir: Path) -> Path:
    fallback_dir.mkdir(parents=True, exist_ok=True)
    for rel in SKILL_REL_FILES:
        url = f"{RAW_BASE_URL}/skill/mofang-sprint-board/{rel}"
        req = urllib.request.Request(url, headers={"User-Agent": f"mofang-sprint-board/{SKILL_VERSION}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        dp = fallback_dir / rel
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_bytes(data)
    return fallback_dir


def sync_installed_skills_from_repo(
    repo_dir: Path,
    install: bool = False,
    target_scope: str = "all",
    check_only: bool = False,
    quiet_if_current: bool = False,
) -> int:
    repo_src = repo_dir / "skill" / "mofang-sprint-board"
    if not (repo_src / "SKILL.md").is_file():
        return 0
    remote_ver = read_skill_version(repo_src)
    targets, claude_pairs = discover_sync_targets(repo_dir, install=install, target_scope=target_scope)

    outdated: list[tuple[Path, str, list[str]]] = []
    for tgt in targets:
        old_ver = read_skill_version(tgt) if tgt.exists() else "未安装"
        diffs = [rel for rel in SKILL_REL_FILES if (repo_src / rel).is_file() and sha256_file(repo_src / rel) != sha256_file(tgt / rel)]
        if diffs or not tgt.exists():
            outdated.append((tgt, old_ver, diffs))

    if check_only:
        head = run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, check=False).stdout.strip()
        print(f"远端仓库技能版本：v{remote_ver}（commit {head or 'unknown'}） | 方案目录：{repo_dir / 'docs'}")
        if not targets:
            print(f"当前直接运行在画板缓存仓内（{repo_src}），已是最新。")
            return 0
        if not outdated:
            print(f"本机已安装的 {len(targets)} 处技能副本均已是最新（v{remote_ver}）：")
            for t in targets:
                print(f"  - [最新] {t}")
            return 0
        print(f"检测到 {len(outdated)} 处技能副本可更新至 v{remote_ver}：")
        for t, ov, dfs in outdated:
            print(f"  - [待更新 {ov} -> v{remote_ver}] {t}（变更文件：{', '.join(dfs)}）")
        return 0

    updated_msgs: list[str] = []
    for tgt, old_ver, _ in outdated:
        changed = copy_skill_files(repo_src, tgt)
        if changed:
            updated_msgs.append(f"{tgt} ({old_ver} -> v{remote_ver}: {', '.join(changed)})")

    for agents_dir, claude_parent in claude_pairs:
        if agents_dir.exists():
            link_msg = ensure_claude_link_or_copy(agents_dir, claude_parent)
            if link_msg:
                updated_msgs.append(link_msg)

    if updated_msgs:
        prefix = "[技能安装/同步]" if install else "[技能自更新]"
        print(f"{prefix} 已同步 mofang-sprint-board 至 v{remote_ver}：")
        for m in updated_msgs:
            print(f"  - {m}")
        if not install:
            print("  提示：技能文件已自动热更新，请重新阅读最新 SKILL.md 获取最新指令与红线。")
    elif not quiet_if_current:
        head = run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, check=False).stdout.strip()
        if targets:
            print(f"已是最新版本 v{remote_ver}（commit {head}），已核验 {len(targets)} 处技能目录与方案目录 {repo_dir / 'docs'}。")
        else:
            print(f"已是最新版本 v{remote_ver}（commit {head}），当前直接链接至缓存仓 {repo_src}，方案目录：{repo_dir / 'docs'}。")
    return len(updated_msgs)


def rebuild(repo_dir: Path) -> None:
    res = run([sys.executable, str(repo_dir / "scripts" / "build_board.py")], cwd=repo_dir, check=False)
    if res.returncode != 0:
        raise SystemExit(f"看板校验/构建失败：\n{res.stderr or res.stdout}")
    print(res.stdout.strip())


def commit_and_push(repo_dir: Path, message: str, paths: list[Path]) -> None:
    rel_paths = [str(p.relative_to(repo_dir)) for p in paths]
    run(["git", "add", "--", *rel_paths], cwd=repo_dir)
    status = run(["git", "status", "--porcelain"], cwd=repo_dir)
    if not status.stdout.strip():
        print("没有产生新变更，跳过提交。")
        return
    run(["git", "commit", "-m", message], cwd=repo_dir)
    for attempt in range(2):
        push = run(["git", "push", "origin", "main"], cwd=repo_dir, check=False)
        if push.returncode == 0:
            print(f"已提交并推送：{message}")
            return
        if attempt == 0:
            rb = run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=repo_dir, check=False)
            if rb.returncode != 0:
                raise SystemExit(f"推送冲突且自动 rebase 失败：{rb.stderr.strip()}")
            rebuild(repo_dir)
            run(["git", "add", "data/board.generated.json"], cwd=repo_dir)
            run(["git", "commit", "--amend", "--no-edit"], cwd=repo_dir, check=False)
        else:
            raise SystemExit(f"推送失败（请确认协作者权限或改用 --via-issue）：{push.stderr.strip()}")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_lane(repo_dir: Path, lane_id: str) -> tuple[Path, dict]:
    path = repo_dir / "data" / "lanes" / f"{lane_id}.json"
    if not path.is_file():
        raise SystemExit(f"未找到泳道文件：{path}")
    return path, json.loads(path.read_text(encoding="utf-8"))


def save_update(
    repo_dir: Path,
    lane_id: str,
    author: str,
    kind: str,
    summary: str,
    completed: list[str] | None = None,
    nxt: list[str] | None = None,
    feas_score: int | None = None,
    rationale: str = "",
    blockers_added: list[str] | None = None,
    blockers_resolved: list[str] | None = None,
) -> tuple[Path, dict]:
    ts = now_cst()
    uid = f"{ts.strftime('%Y%m%d-%H%M%S')}-{lane_id}-{slugify(kind)}"
    payload: dict = {
        "id": uid,
        "timestamp": ts.isoformat(timespec="seconds"),
        "laneId": lane_id,
        "author": author,
        "kind": kind,
        "summary": summary,
        "completed": completed or [],
        "next": nxt or [],
        "blockersAdded": blockers_added or [],
        "blockersResolved": blockers_resolved or [],
    }
    if feas_score is not None:
        payload["feasibility"] = {
            "score": feas_score,
            "level": level_from_score(feas_score),
            "rationale": rationale,
        }
    path = repo_dir / "data" / "updates" / f"{uid}.json"
    return path, payload


def submit_via_issue(title: str, body: str) -> None:
    check_no_secrets(title, body)
    res = run(
        ["gh", "issue", "create", "--repo", DEFAULT_REPO, "--title", title, "--body", body, "--label", "progress-report"],
        check=False,
    )
    if res.returncode != 0:
        res2 = run(["gh", "issue", "create", "--repo", DEFAULT_REPO, "--title", title, "--body", body], check=False)
        if res2.returncode != 0:
            raise SystemExit(f"创建 Issue 失败：{res2.stderr.strip()}")
        print(res2.stdout.strip())
        return
    print(res2.stdout.strip())


def cmd_init(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=True, auto_update_skill=True)
    rebuild(repo_dir)
    print(f"画板与方案仓库已就绪：{repo_dir}（技能版本 v{SKILL_VERSION}）")


def cmd_self_update(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    git_ok = True
    try:
        ensure_repo(repo_dir, pull=True, auto_update_skill=False)
    except SystemExit as exc:
        git_ok = False
        if args.check:
            raise
        print(f"Git 拉取不可用（{exc}），尝试通过 GitHub HTTPS 直拉最新技能文件...")
        tmp_src = Path.home() / ".cache" / "mofang-sprint-board-https"
        try:
            fetch_skill_via_https(tmp_src)
        except urllib.error.URLError as net_exc:
            raise SystemExit(f"HTTPS 自更新失败：{net_exc}") from net_exc
        changed = copy_skill_files(tmp_src, SELF_SKILL_DIR)
        ver = read_skill_version(SELF_SKILL_DIR)
        print(f"已通过 HTTPS 更新技能目录 {SELF_SKILL_DIR} 至 v{ver}（变更：{changed or '无'}）")
        return

    if git_ok:
        scope = args.target or ("all" if args.install else "auto")
        sync_installed_skills_from_repo(
            repo_dir,
            install=args.install,
            target_scope=scope,
            check_only=args.check,
            quiet_if_current=False,
        )


def cmd_status(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_pull, auto_update_skill=not args.no_self_update)
    board_path = repo_dir / "data" / "board.generated.json"
    if not board_path.is_file():
        rebuild(repo_dir)
    board = json.loads(board_path.read_text(encoding="utf-8"))
    s = board["summary"]
    print(f"项目：{board['project']}")
    if board.get("branch"):
        print(f"统一开发分支：{board['branch']}  |  在线看板：{PAGES_URL}")
    print(f"窗口：{board['targetWindow']}  |  总体进度：{s['progress']}%（{s['doneTasks']}/{s['totalTasks']} 完成，进行中 {s['inProgressTasks']}，阻塞 {s['blockedTasks']}）")
    print(f"整体可完成性：{s['feasibilityScore']}%（{s['feasibilityLevel']}）  |  活跃卡点：{s['openBlockers']}（P0: {s['p0Blockers']}, P1: {s['p1Blockers']}, P2: {s['p2Blockers']}）")
    print("\n【各泳道】")
    for l in board["lanes"]:
        if args.lane and l["id"] != args.lane:
            continue
        st = l["stats"]
        f = l["feasibility"]
        print(f"  - {l['id']}（{l['owner']}）：进度 {st['progress']}% | 可完成 {f['score']}% ({f['level']}) | 卡点 {st['openBlockers']} | 最近 {l['updatedAt']}")
        if f.get("summary"):
            print(f"    评估：{f['summary']}")
    open_blks = [
        b
        for b in board["blockers"]
        if b["status"] == "open" and (not args.lane or b["sourceLane"] == args.lane or args.lane in b.get("impactedLanes", []))
    ]
    if open_blks:
        print("\n【活跃卡点】")
        for b in open_blks:
            print(f"  - [{b['severity']}] {b['id']} {b['title']}（负责：{b.get('owner', '—')}，预计解除：{b.get('eta', '—')}）")
    if board["updates"]:
        print("\n【最近 3 条上报】")
        for u in board["updates"][:3]:
            fstr = f" | 可完成 {u['feasibility']['score']}%" if u.get("feasibility") else ""
            print(f"  - {u['timestamp']} [{u['laneId']}] {u.get('author', '')}：{u['summary']}{fstr}")


def cmd_tasks(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_pull, auto_update_skill=not args.no_self_update)
    board_path = repo_dir / "data" / "board.generated.json"
    if not board_path.is_file():
        rebuild(repo_dir)
    board = json.loads(board_path.read_text(encoding="utf-8"))
    lanes_by_id = {l["id"]: l for l in board["lanes"]}
    status_filter = {x.strip() for x in (args.status or "").split(",") if x.strip()}

    matched_lanes: set[str] = set()
    items = []
    for t in board["tasks"]:
        lane = lanes_by_id.get(t["laneId"], {})
        if args.lane and t["laneId"] != args.lane:
            continue
        if args.owner and args.owner not in lane.get("owner", "") and args.owner not in lane.get("name", ""):
            continue
        if args.milestone and t.get("milestone") != args.milestone:
            continue
        if status_filter and t.get("status") not in status_filter:
            continue
        matched_lanes.add(t["laneId"])
        items.append((t, lane))

    if not items:
        print("未匹配到符合筛选条件的任务。")
        return

    print(f"共匹配 {len(items)} 项任务（三仓统一分支：{board.get('branch', 'refactor/20261230-toolhub-v2')}）：\n")
    for t, lane in items:
        deps = f" | 依赖: {','.join(t['dependsOn'])}" if t.get("dependsOn") else ""
        print(f"[{t['id']}][{t['milestone']}][{t['status']} {t['progress']}% | 可完 {t.get('feasibility', '—')}%] {t['title']}")
        print(f"  泳道：{t['laneId']}（{lane.get('owner', '')}）{deps}")
        print(f"  验收：{t.get('acceptance', '—')}")
        if t.get("note"):
            print(f"  备注：{t['note']}")
        print()

    rel_blks = [
        b
        for b in board["blockers"]
        if b["status"] == "open" and (b["sourceLane"] in matched_lanes or bool(matched_lanes.intersection(b.get("impactedLanes", []))))
    ]
    if rel_blks:
        print("【关联活跃卡点】")
        for b in rel_blks:
            print(f"  - [{b['severity']}] {b['id']} {b['title']}（负责：{b.get('owner', '—')} | 缓解：{b.get('mitigation', '—')}）")


def cmd_plan(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_pull, auto_update_skill=not args.no_self_update)
    cfg = json.loads((repo_dir / "board.config.json").read_text(encoding="utf-8"))
    docs = cfg.get("docs") or []

    if args.redlines:
        readme_p = repo_dir / "docs" / "README.md"
        sched_p = repo_dir / "docs" / "sprint-schedule.md"
        if readme_p.is_file():
            txt = readme_p.read_text(encoding="utf-8")
            sec = txt.split("## 二、", 1)
            print("## 二、" + sec[1].strip() if len(sec) > 1 else txt)
        if sched_p.is_file():
            stxt = sched_p.read_text(encoding="utf-8")
            ssec = stxt.split("### 2. 三仓核心自动化验收命令速查", 1)
            if len(ssec) > 1:
                print("\n### 三仓核心自动化验收命令速查" + ssec[1].strip())
        return

    if args.show:
        key = args.show.strip().lower()
        hit = next((d for d in docs if d["id"] == key or key in d["path"].lower() or key in d["title"].lower()), None)
        if not hit:
            avail = ", ".join(d["id"] for d in docs)
            raise SystemExit(f"未找到文档 '{args.show}'，可选代号：{avail}")
        p = repo_dir / hit["path"]
        print(f"# 本地路径：{p}\n")
        print(p.read_text(encoding="utf-8"))
        return

    if args.search:
        kw = args.search.lower()
        hits = 0
        for d in docs:
            p = repo_dir / d["path"]
            if not p.is_file():
                continue
            for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if kw in line.lower():
                    print(f"{d['path']}:{idx}: {line}")
                    hits += 1
        if hits == 0:
            print(f"未在 docs/ 中检索到 '{args.search}'。")
        else:
            print(f"\n共命中 {hits} 行（本地文档根目录：{repo_dir / 'docs'}）。")
        return

    print(f"全套重构方案已同步至本地：{repo_dir / 'docs'}")
    print(f"双线并行路线图：{repo_dir / 'docs' / 'assets' / 'team-parallel-route.drawio.png'}")
    print(f"在线查阅：{PAGES_URL}#docs\n")
    for d in docs:
        lp = repo_dir / d["path"]
        exists_tag = "OK" if lp.is_file() else "MISSING"
        print(f"  - [{d['id']:10s}] {d['title']}（{d.get('audience', '')}） [{exists_tag}]")
        print(f"    本地路径：{lp}")
    print("\n快捷用法：")
    print("  - 查看 10 条高危防坑红线与门禁命令：board_cli.py plan --redlines")
    print("  - 打印指定文档全文：board_cli.py plan --show master")
    print("  - 跨文档检索关键词：board_cli.py plan --search SettleReservation")


def cmd_task_update(args: argparse.Namespace) -> None:
    if args.status not in VALID_STATUS:
        raise SystemExit(f"无效状态 {args.status}，可选：{sorted(VALID_STATUS)}")
    if not (0 <= args.progress <= 100):
        raise SystemExit("--progress 必须在 0~100")
    if args.feasibility is not None and not (0 <= args.feasibility <= 100):
        raise SystemExit("--feasibility 必须在 0~100")
    check_no_secrets(args.note, args.author, getattr(args, "set_lane_owner", ""))
    if args.via_issue:
        body = json.dumps(
            {
                "type": "task-update",
                "lane": args.lane,
                "task": args.task,
                "status": args.status,
                "progress": args.progress,
                "feasibility": args.feasibility,
                "author": args.author,
                "note": args.note,
            },
            ensure_ascii=False,
            indent=2,
        )
        submit_via_issue(f"[任务更新][{args.lane}] {args.task} -> {args.status} ({args.progress}%)", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push, auto_update_skill=not args.no_self_update)
    lpath, ldata = load_lane(repo_dir, args.lane)
    target = next((t for t in ldata["tasks"] if t["id"] == args.task), None)
    if target is None:
        raise SystemExit(f"泳道 {args.lane} 下未找到任务 {args.task}")
    target["status"] = args.status
    target["progress"] = args.progress
    if args.feasibility is not None:
        target["feasibility"] = args.feasibility
    if args.note:
        target["note"] = args.note
    if args.set_lane_owner:
        ldata["owner"] = args.set_lane_owner
    ldata["updatedAt"] = now_iso()

    author = args.author or ldata.get("owner") or args.lane
    summary = f"更新任务 {args.task}：{args.status}（{args.progress}%）" + (f" - {args.note}" if args.note else "")
    upath, udata = save_update(
        repo_dir,
        args.lane,
        author,
        "task",
        summary,
        completed=[f"{args.task} {target['title']} -> {args.progress}%"] if args.status == "done" else [],
        feas_score=args.feasibility,
    )

    if args.dry_run:
        print(json.dumps({"task": target, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(
            repo_dir,
            f"chore(board): {args.lane} 更新 {args.task} ({args.status} {args.progress}%)",
            [lpath, upath, repo_dir / "data" / "board.generated.json"],
        )


def cmd_report(args: argparse.Namespace) -> None:
    if not (0 <= args.feasibility <= 100):
        raise SystemExit("--feasibility 必须在 0~100")
    check_no_secrets(args.summary, args.rationale, args.author, *(args.completed or []), *(args.next or []))
    if args.via_issue:
        body = json.dumps(
            {
                "type": "report",
                "lane": args.lane,
                "author": args.author,
                "summary": args.summary,
                "completed": args.completed or [],
                "next": args.next or [],
                "feasibility": args.feasibility,
                "rationale": args.rationale,
            },
            ensure_ascii=False,
            indent=2,
        )
        submit_via_issue(f"[进度上报][{args.lane}] {args.summary}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push, auto_update_skill=not args.no_self_update)
    lpath, ldata = load_lane(repo_dir, args.lane)
    ldata["updatedAt"] = now_iso()
    ldata["feasibility"] = {
        "score": args.feasibility,
        "level": level_from_score(args.feasibility),
        "summary": args.rationale or args.summary,
    }
    author = args.author or ldata.get("owner") or args.lane
    upath, udata = save_update(
        repo_dir,
        args.lane,
        author,
        "report",
        args.summary,
        completed=args.completed,
        nxt=args.next,
        feas_score=args.feasibility,
        rationale=args.rationale,
    )
    if args.dry_run:
        print(json.dumps(udata, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(
            repo_dir,
            f"chore(board): {args.lane} 上报进度（可完成 {args.feasibility}%）",
            [lpath, upath, repo_dir / "data" / "board.generated.json"],
        )


def cmd_blocker_add(args: argparse.Namespace) -> None:
    if args.severity not in VALID_SEV:
        raise SystemExit("--severity 仅支持 P0 / P1 / P2")
    check_no_secrets(args.title, args.detail, args.mitigation, args.owner, args.author)
    impacted = [x.strip() for x in (args.impacted or args.lane).split(",") if x.strip()]
    if args.via_issue:
        body = json.dumps(
            {
                "type": "blocker-add",
                "lane": args.lane,
                "id": args.id,
                "severity": args.severity,
                "title": args.title,
                "detail": args.detail,
                "impactedLanes": impacted,
                "owner": args.owner or args.author,
                "mitigation": args.mitigation,
                "eta": args.eta,
            },
            ensure_ascii=False,
            indent=2,
        )
        submit_via_issue(f"[卡点][{args.severity}][{args.lane}] {args.title}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push, auto_update_skill=not args.no_self_update)
    lpath, ldata = load_lane(repo_dir, args.lane)
    prefix = f"BLK-{args.lane.split('-')[-1].upper()}"
    seq = len(ldata.get("blockers", [])) + 1
    bid = args.id or f"{prefix}{seq}"
    blk = {
        "id": bid,
        "severity": args.severity,
        "status": "open",
        "title": args.title,
        "detail": args.detail,
        "impactedLanes": impacted,
        "owner": args.owner or args.author or ldata.get("owner") or args.lane,
        "mitigation": args.mitigation,
        "eta": args.eta,
        "createdAt": now_iso(),
    }
    ldata.setdefault("blockers", []).append(blk)
    ldata["updatedAt"] = now_iso()
    upath, udata = save_update(
        repo_dir,
        args.lane,
        blk["owner"],
        "blocker",
        f"新增卡点 [{args.severity}] {bid}：{args.title}",
        blockers_added=[bid],
    )
    if args.dry_run:
        print(json.dumps({"blocker": blk, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(
            repo_dir,
            f"chore(board): {args.lane} 新增卡点 {bid} ({args.severity})",
            [lpath, upath, repo_dir / "data" / "board.generated.json"],
        )


def cmd_blocker_resolve(args: argparse.Namespace) -> None:
    check_no_secrets(args.note, args.author)
    if args.via_issue:
        body = json.dumps(
            {
                "type": "blocker-resolve",
                "lane": args.lane,
                "id": args.id,
                "author": args.author,
                "note": args.note,
            },
            ensure_ascii=False,
            indent=2,
        )
        submit_via_issue(f"[解除卡点][{args.lane}] {args.id}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push, auto_update_skill=not args.no_self_update)
    lpath, ldata = load_lane(repo_dir, args.lane)
    target = next((b for b in ldata.get("blockers", []) if b["id"] == args.id), None)
    if target is None:
        raise SystemExit(f"泳道 {args.lane} 下未找到卡点 {args.id}")
    target["status"] = "resolved"
    target["resolvedAt"] = now_iso()
    if args.note:
        target["mitigation"] = f"{target.get('mitigation', '')} | 已解除：{args.note}".strip(" |")
    ldata["updatedAt"] = now_iso()
    author = args.author or ldata.get("owner") or args.lane
    upath, udata = save_update(
        repo_dir,
        args.lane,
        author,
        "blocker_resolved",
        f"解除卡点 {args.id}：{target['title']}" + (f"（{args.note}）" if args.note else ""),
        blockers_resolved=[args.id],
    )
    if args.dry_run:
        print(json.dumps({"blocker": target, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(
            repo_dir,
            f"chore(board): {args.lane} 解除卡点 {args.id}",
            [lpath, upath, repo_dir / "data" / "board.generated.json"],
        )


def cmd_assess(args: argparse.Namespace) -> None:
    if not (0 <= args.score <= 100):
        raise SystemExit("--score 必须在 0~100")
    check_no_secrets(args.summary, args.author)
    if args.via_issue:
        body = json.dumps(
            {
                "type": "assess",
                "lane": args.lane,
                "author": args.author,
                "score": args.score,
                "summary": args.summary,
            },
            ensure_ascii=False,
            indent=2,
        )
        submit_via_issue(f"[可完成性评估][{args.lane}] {args.score}% - {args.summary[:40]}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push, auto_update_skill=not args.no_self_update)
    lpath, ldata = load_lane(repo_dir, args.lane)
    ldata["feasibility"] = {
        "score": args.score,
        "level": level_from_score(args.score),
        "summary": args.summary,
    }
    ldata["updatedAt"] = now_iso()
    author = args.author or ldata.get("owner") or args.lane
    upath, udata = save_update(
        repo_dir,
        args.lane,
        author,
        "assessment",
        f"更新可完成性评估为 {args.score}%：{args.summary}",
        feas_score=args.score,
        rationale=args.summary,
    )
    if args.dry_run:
        print(json.dumps(udata, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(
            repo_dir,
            f"chore(board): {args.lane} 可完成性评估 {args.score}%",
            [lpath, upath, repo_dir / "data" / "board.generated.json"],
        )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=f"魔方全域重构进度画板与方案协同 CLI (v{SKILL_VERSION})")
    p.add_argument("--version", action="version", version=f"mofang-sprint-board {SKILL_VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_init = sub.add_parser("init", help="克隆/拉取画板与方案仓库并自检同步技能")
    s_init.set_defaults(func=cmd_init)

    s_up = sub.add_parser("self-update", aliases=["sync-skill"], help="拉取仓库最新技能与方案并自动同步到本机技能目录")
    s_up.add_argument("--check", action="store_true", help="仅检查是否有新版技能，不修改本地文件")
    s_up.add_argument("--install", action="store_true", help="将技能安装/同步到工作区和/或全局技能目录")
    s_up.add_argument("--target", default="", help="安装范围：workspace | global | all | 自定义目录路径")
    s_up.set_defaults(func=cmd_self_update)

    s_st = sub.add_parser("status", help="查看总体进度、卡点与可完成性")
    s_st.add_argument("--lane", help="仅看指定泳道")
    s_st.add_argument("--no-pull", action="store_true", help="跳过 git pull")
    s_st.add_argument("--no-self-update", action="store_true", help="跳过技能自动自更新")
    s_st.set_defaults(func=cmd_status)

    s_tk = sub.add_parser("tasks", help="按负责人/泳道/里程碑查询任务清单与验收门禁")
    s_tk.add_argument("--lane", help="泳道 ID（lane-a/b/c/d）")
    s_tk.add_argument("--owner", help="按负责人姓名筛选（如 熊文杰 / 王炜 / 时忻序）")
    s_tk.add_argument("--milestone", help="按里程碑筛选（D0~D6）")
    s_tk.add_argument("--status", help="按状态筛选，逗号分隔（如 todo,in_progress）")
    s_tk.add_argument("--no-pull", action="store_true", help="跳过 git pull")
    s_tk.add_argument("--no-self-update", action="store_true", help="跳过技能自动自更新")
    s_tk.set_defaults(func=cmd_tasks)

    s_pl = sub.add_parser("plan", help="查看或检索已同步入库的全套重构方案与 10 条深扫高危红线")
    s_pl.add_argument("--redlines", action="store_true", help="打印源码深扫 10 条高危防坑红线与三仓验收命令")
    s_pl.add_argument("--show", help="打印指定方案全文（readme|master|migration|risks|assessment|schedule|chat-v2）")
    s_pl.add_argument("--search", help="在全套方案文档中按关键词搜索")
    s_pl.add_argument("--no-pull", action="store_true", help="跳过 git pull")
    s_pl.add_argument("--no-self-update", action="store_true", help="跳过技能自动自更新")
    s_pl.set_defaults(func=cmd_plan)

    def add_common_write(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--lane", required=True, help="泳道 ID（lane-a/b/c/d）")
        sp.add_argument("--author", default="", help="本次上报/操作人")
        sp.add_argument("--dry-run", action="store_true", help="仅预览不落盘不推送")
        sp.add_argument("--no-push", action="store_true", help="仅本地写入与重建，不提交推送")
        sp.add_argument("--no-self-update", action="store_true", help="跳过技能自动自更新")
        sp.add_argument("--via-issue", action="store_true", help="无 push 权限时通过 gh issue create 上报（Actions 自动合入）")

    s_tu = sub.add_parser("task-update", help="更新单项任务状态与进度")
    add_common_write(s_tu)
    s_tu.add_argument("--task", required=True, help="任务 ID（如 A-01 / B-02 / C-01 / D-03）")
    s_tu.add_argument("--status", required=True, choices=sorted(VALID_STATUS))
    s_tu.add_argument("--progress", type=int, required=True, help="0-100")
    s_tu.add_argument("--feasibility", type=int, help="0-100")
    s_tu.add_argument("--note", default="", help="进展说明或验证证据")
    s_tu.add_argument("--set-lane-owner", default="", help="仅在正式变更泳道负责人时传入")
    s_tu.set_defaults(func=cmd_task_update)

    s_rp = sub.add_parser("report", help="主动上报阶段进展与可完成性")
    add_common_write(s_rp)
    s_rp.add_argument("--summary", required=True, help="一句话进展摘要")
    s_rp.add_argument("--completed", action="append", help="已完成事项（可重复）")
    s_rp.add_argument("--next", action="append", help="下一步计划（可重复）")
    s_rp.add_argument("--feasibility", type=int, required=True, help="当前泳道可完成性 0-100")
    s_rp.add_argument("--rationale", default="", help="可完成性判断理由")
    s_rp.set_defaults(func=cmd_report)

    s_ba = sub.add_parser("blocker-add", help="新增卡点")
    add_common_write(s_ba)
    s_ba.add_argument("--id", help="可选自定义卡点 ID")
    s_ba.add_argument("--severity", default="P1", choices=sorted(VALID_SEV))
    s_ba.add_argument("--title", required=True)
    s_ba.add_argument("--detail", default="")
    s_ba.add_argument("--impacted", default="", help="受影响泳道，逗号分隔")
    s_ba.add_argument("--owner", default="", help="卡点跟进人")
    s_ba.add_argument("--mitigation", default="")
    s_ba.add_argument("--eta", default="")
    s_ba.set_defaults(func=cmd_blocker_add)

    s_br = sub.add_parser("blocker-resolve", help="解除卡点")
    add_common_write(s_br)
    s_br.add_argument("--id", required=True, help="卡点 ID")
    s_br.add_argument("--note", default="", help="解除说明")
    s_br.set_defaults(func=cmd_blocker_resolve)

    s_as = sub.add_parser("assess", help="更新泳道可完成性评分")
    add_common_write(s_as)
    s_as.add_argument("--score", type=int, required=True, help="0-100")
    s_as.add_argument("--summary", required=True, help="评估理由")
    s_as.set_defaults(func=cmd_assess)

    return p


def main() -> int:
    args = build_parser().parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
