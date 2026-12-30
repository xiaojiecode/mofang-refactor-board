#!/usr/bin/env python3
"""CLI helper for reporting progress, blockers, and feasibility to mofang-refactor-board.

Zero external dependencies (Python 3.9+ stdlib + git; optional `gh` for --via-issue).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_REPO = "xiaojiecode/mofang-refactor-board"
DEFAULT_REMOTE = f"https://github.com/{DEFAULT_REPO}.git"
VALID_STATUS = {"todo", "in_progress", "blocked", "done", "cut"}
VALID_SEV = {"P0", "P1", "P2"}

SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{24,}"),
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
    return (s[:28] or "update")


def check_no_secrets(*texts: str) -> None:
    joined = "\n".join(t for t in texts if t)
    for pat in SECRET_PATTERNS:
        if pat.search(joined):
            raise SystemExit(f"安全阻断：输入内容疑似包含密钥/Token（命中 {pat.pattern}），已取消写入与推送。")


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def resolve_repo_dir() -> Path:
    env_dir = os.environ.get("MOFANG_BOARD_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    cwd = Path.cwd().resolve()
    if (cwd / "board.config.json").is_file() and (cwd / "data" / "lanes").is_dir():
        return cwd
    return Path.home() / ".cache" / "mofang-refactor-board"


def ensure_repo(repo_dir: Path, pull: bool = True) -> None:
    if not (repo_dir / ".git").exists():
        repo_dir.parent.mkdir(parents=True, exist_ok=True)
        print(f"首次使用，正在克隆 {DEFAULT_REMOTE} -> {repo_dir}")
        res = run(["git", "clone", DEFAULT_REMOTE, str(repo_dir)], check=False)
        if res.returncode != 0:
            raise SystemExit(f"克隆失败：{res.stderr.strip()}")
    if pull:
        res = run(["git", "pull", "--rebase", "origin", "main"], cwd=repo_dir, check=False)
        if res.returncode != 0:
            raise SystemExit(f"git pull --rebase 失败（请先检查本地改动）：{res.stderr.strip()}")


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
            # 并发推送时自动拉取rebase并重建一次聚合产物
            rb = run(["git", "pull", "--rebase", "origin", "main"], cwd=repo_dir, check=False)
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


def save_update(repo_dir: Path, lane_id: str, author: str, kind: str, summary: str,
                completed: list[str] | None = None, nxt: list[str] | None = None,
                feas_score: int | None = None, rationale: str = "",
                blockers_added: list[str] | None = None,
                blockers_resolved: list[str] | None = None) -> tuple[Path, dict]:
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
        # label 不存在时去掉 label 重试一次
        res2 = run(["gh", "issue", "create", "--repo", DEFAULT_REPO, "--title", title, "--body", body], check=False)
        if res2.returncode != 0:
            raise SystemExit(f"创建 Issue 失败：{res2.stderr.strip()}")
        print(res2.stdout.strip())
        return
    print(res.stdout.strip())


def cmd_init(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=True)
    rebuild(repo_dir)
    print(f"画板仓库已就绪：{repo_dir}")


def cmd_status(args: argparse.Namespace) -> None:
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_pull)
    board_path = repo_dir / "data" / "board.generated.json"
    if not board_path.is_file():
        rebuild(repo_dir)
    board = json.loads(board_path.read_text(encoding="utf-8"))
    s = board["summary"]
    print(f"项目：{board['project']}")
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
    open_blks = [b for b in board["blockers"] if b["status"] == "open" and (not args.lane or b["sourceLane"] == args.lane or args.lane in b.get("impactedLanes", []))]
    if open_blks:
        print("\n【活跃卡点】")
        for b in open_blks:
            print(f"  - [{b['severity']}] {b['id']} {b['title']}（负责：{b.get('owner', '—')}，预计解除：{b.get('eta', '—')}）")
    if board["updates"]:
        print("\n【最近 3 条上报】")
        for u in board["updates"][:3]:
            fstr = f" | 可完成 {u['feasibility']['score']}%" if u.get("feasibility") else ""
            print(f"  - {u['timestamp']} [{u['laneId']}] {u.get('author', '')}：{u['summary']}{fstr}")


def cmd_task_update(args: argparse.Namespace) -> None:
    if args.status not in VALID_STATUS:
        raise SystemExit(f"无效状态 {args.status}，可选：{sorted(VALID_STATUS)}")
    if not (0 <= args.progress <= 100):
        raise SystemExit("--progress 必须在 0~100")
    if args.feasibility is not None and not (0 <= args.feasibility <= 100):
        raise SystemExit("--feasibility 必须在 0~100")
    check_no_secrets(args.note, args.author)
    if args.via_issue:
        body = json.dumps({
            "type": "task-update",
            "lane": args.lane,
            "task": args.task,
            "status": args.status,
            "progress": args.progress,
            "feasibility": args.feasibility,
            "author": args.author,
            "note": args.note,
        }, ensure_ascii=False, indent=2)
        submit_via_issue(f"[任务更新][{args.lane}] {args.task} -> {args.status} ({args.progress}%)", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push)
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
    if args.author:
        ldata["owner"] = args.author
    ldata["updatedAt"] = now_iso()

    author = args.author or ldata.get("owner") or args.lane
    summary = f"更新任务 {args.task}：{args.status}（{args.progress}%）" + (f" - {args.note}" if args.note else "")
    upath, udata = save_update(repo_dir, args.lane, author, "task", summary,
                               completed=[f"{args.task} {target['title']} -> {args.progress}%"] if args.status == "done" else [],
                               feas_score=args.feasibility)

    if args.dry_run:
        print(json.dumps({"task": target, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(repo_dir, f"chore(board): {args.lane} 更新 {args.task} ({args.status} {args.progress}%)",
                        [lpath, upath, repo_dir / "data" / "board.generated.json"])


def cmd_report(args: argparse.Namespace) -> None:
    if not (0 <= args.feasibility <= 100):
        raise SystemExit("--feasibility 必须在 0~100")
    check_no_secrets(args.summary, args.rationale, args.author, *(args.completed or []), *(args.next or []))
    if args.via_issue:
        body = json.dumps({
            "type": "report",
            "lane": args.lane,
            "author": args.author,
            "summary": args.summary,
            "completed": args.completed or [],
            "next": args.next or [],
            "feasibility": args.feasibility,
            "rationale": args.rationale,
        }, ensure_ascii=False, indent=2)
        submit_via_issue(f"[进度上报][{args.lane}] {args.summary}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push)
    lpath, ldata = load_lane(repo_dir, args.lane)
    ldata["updatedAt"] = now_iso()
    ldata["feasibility"] = {
        "score": args.feasibility,
        "level": level_from_score(args.feasibility),
        "summary": args.rationale or args.summary,
    }
    author = args.author or ldata.get("owner") or args.lane
    upath, udata = save_update(repo_dir, args.lane, author, "report", args.summary,
                               completed=args.completed, nxt=args.next,
                               feas_score=args.feasibility, rationale=args.rationale)
    if args.dry_run:
        print(json.dumps(udata, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(repo_dir, f"chore(board): {args.lane} 上报进度（可完成 {args.feasibility}%）",
                        [lpath, upath, repo_dir / "data" / "board.generated.json"])


def cmd_blocker_add(args: argparse.Namespace) -> None:
    if args.severity not in VALID_SEV:
        raise SystemExit("--severity 仅支持 P0 / P1 / P2")
    check_no_secrets(args.title, args.detail, args.mitigation, args.owner)
    impacted = [x.strip() for x in (args.impacted or args.lane).split(",") if x.strip()]
    if args.via_issue:
        body = json.dumps({
            "type": "blocker-add",
            "lane": args.lane,
            "severity": args.severity,
            "title": args.title,
            "detail": args.detail,
            "impactedLanes": impacted,
            "owner": args.owner,
            "mitigation": args.mitigation,
            "eta": args.eta,
        }, ensure_ascii=False, indent=2)
        submit_via_issue(f"[卡点][{args.severity}][{args.lane}] {args.title}", f"```json\n{body}\n```")
        return

    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push)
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
        "owner": args.owner or ldata.get("owner") or args.lane,
        "mitigation": args.mitigation,
        "eta": args.eta,
        "createdAt": now_iso(),
    }
    ldata.setdefault("blockers", []).append(blk)
    ldata["updatedAt"] = now_iso()
    upath, udata = save_update(repo_dir, args.lane, blk["owner"], "blocker",
                               f"新增卡点 [{args.severity}] {bid}：{args.title}",
                               blockers_added=[bid])
    if args.dry_run:
        print(json.dumps({"blocker": blk, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(repo_dir, f"chore(board): {args.lane} 新增卡点 {bid} ({args.severity})",
                        [lpath, upath, repo_dir / "data" / "board.generated.json"])


def cmd_blocker_resolve(args: argparse.Namespace) -> None:
    check_no_secrets(args.note, args.author)
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push)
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
    upath, udata = save_update(repo_dir, args.lane, author, "blocker_resolved",
                               f"解除卡点 {args.id}：{target['title']}" + (f"（{args.note}）" if args.note else ""),
                               blockers_resolved=[args.id])
    if args.dry_run:
        print(json.dumps({"blocker": target, "update": udata}, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(repo_dir, f"chore(board): {args.lane} 解除卡点 {args.id}",
                        [lpath, upath, repo_dir / "data" / "board.generated.json"])


def cmd_assess(args: argparse.Namespace) -> None:
    if not (0 <= args.score <= 100):
        raise SystemExit("--score 必须在 0~100")
    check_no_secrets(args.summary, args.author)
    repo_dir = resolve_repo_dir()
    ensure_repo(repo_dir, pull=not args.no_push)
    lpath, ldata = load_lane(repo_dir, args.lane)
    ldata["feasibility"] = {
        "score": args.score,
        "level": level_from_score(args.score),
        "summary": args.summary,
    }
    ldata["updatedAt"] = now_iso()
    author = args.author or ldata.get("owner") or args.lane
    upath, udata = save_update(repo_dir, args.lane, author, "assessment",
                               f"更新可完成性评估为 {args.score}%：{args.summary}",
                               feas_score=args.score, rationale=args.summary)
    if args.dry_run:
        print(json.dumps(udata, ensure_ascii=False, indent=2))
        return
    write_json(lpath, ldata)
    write_json(upath, udata)
    rebuild(repo_dir)
    if not args.no_push:
        commit_and_push(repo_dir, f"chore(board): {args.lane} 可完成性评估 {args.score}%",
                        [lpath, upath, repo_dir / "data" / "board.generated.json"])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="魔方全域重构进度画板 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_init = sub.add_parser("init", help="克隆/拉取画板仓库并重建数据")
    s_init.set_defaults(func=cmd_init)

    s_st = sub.add_parser("status", help="查看总体进度、卡点与可完成性")
    s_st.add_argument("--lane", help="仅看指定泳道")
    s_st.add_argument("--no-pull", action="store_true", help="跳过 git pull")
    s_st.set_defaults(func=cmd_status)

    def add_common_write(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--lane", required=True, help="泳道 ID（lane-a/b/c/d）")
        sp.add_argument("--author", default="", help="上报人")
        sp.add_argument("--dry-run", action="store_true", help="仅预览不落盘不推送")
        sp.add_argument("--no-push", action="store_true", help="仅本地写入与重建，不提交推送")
        sp.add_argument("--via-issue", action="store_true", help="无 push 权限时改用 gh issue create 上报")

    s_tu = sub.add_parser("task-update", help="更新单项任务状态与进度")
    add_common_write(s_tu)
    s_tu.add_argument("--task", required=True, help="任务 ID（如 A-01 / B-02）")
    s_tu.add_argument("--status", required=True, choices=sorted(VALID_STATUS))
    s_tu.add_argument("--progress", type=int, required=True, help="0-100")
    s_tu.add_argument("--feasibility", type=int, help="0-100")
    s_tu.add_argument("--note", default="", help="进展说明")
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
    s_ba.add_argument("--owner", default="")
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
