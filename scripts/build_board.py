#!/usr/bin/env python3
"""Aggregate per-lane JSON files, synced docs metadata, and append-only updates into data/board.generated.json.

Also runs full-repo public security hygiene checks across JSON and Markdown files.
Zero external dependencies. Usage:
  python3 scripts/build_board.py           # validate + write data/board.generated.json
  python3 scripts/build_board.py --check   # validate only (exit non-zero on error)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "board.config.json"
LANES_DIR = ROOT / "data" / "lanes"
UPDATES_DIR = ROOT / "data" / "updates"
DOCS_DIR = ROOT / "docs"
SKILL_DIR = ROOT / "skill" / "mofang-sprint-board"
OUT_PATH = ROOT / "data" / "board.generated.json"

VALID_TASK_STATUS = {"todo", "in_progress", "blocked", "done", "cut"}
VALID_BLOCKER_STATUS = {"open", "resolved"}
VALID_BLOCKER_SEV = {"P0", "P1", "P2"}
VALID_FEASIBILITY_LEVEL = {"high", "medium", "at_risk", "blocked"}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
    ("GitHub PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("API Secret Key", re.compile(r"sk-[A-Za-z0-9_-]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Bearer Token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{24,}")),
    ("完整手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("macOS 个人绝对路径", re.compile(r"/Users/(?!<)[A-Za-z0-9._-]+/")),
    ("Windows 个人绝对路径", re.compile(r"(?i)[A-Z]:\\Users\\(?!<)[A-Za-z0-9._-]+\\")),
    ("本地 file:// 个人路径", re.compile(r"file:///Users/")),
    ("私有凭据目录", re.compile(r"\.codex/private")),
    ("生产数据库实例标识", re.compile(r"pro-ali-hz-[A-Za-z0-9_-]+")),
    ("内网敏感域名", re.compile(r"(?i)(?:bagusgo\.com|lingjianghz\.cn|beststarai\.com)")),
    ("内网私有服务器 IP", re.compile(r"(?<!\d)10\.(?:0|60)\.\d{1,3}\.\d{1,3}(?!\d)")),
]


def level_from_score(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 60:
        return "medium"
    if score >= 40:
        return "at_risk"
    return "blocked"


def scan_secrets(text: str, rel: str, errors: list[str]) -> None:
    for label, pat in SECRET_PATTERNS:
        m = pat.search(text)
        if m:
            errors.append(f"安全阻断：{rel} 疑似包含【{label}】（命中 '{m.group(0)[:28]}'）")


def load_json(path: Path, errors: list[str]) -> dict | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"无法读取 {path.relative_to(ROOT)}: {exc}")
        return None
    scan_secrets(raw, str(path.relative_to(ROOT)), errors)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        errors.append(f"JSON 语法错误 {path.relative_to(ROOT)}: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"根结构必须是对象: {path.relative_to(ROOT)}")
        return None
    return data


def scan_markdown_files(errors: list[str]) -> None:
    md_paths: list[Path] = []
    if (ROOT / "README.md").is_file():
        md_paths.append(ROOT / "README.md")
    if DOCS_DIR.is_dir():
        md_paths.extend(sorted(DOCS_DIR.rglob("*.md")))
    if SKILL_DIR.is_dir():
        md_paths.extend(sorted(SKILL_DIR.rglob("*.md")))
    for mp in md_paths:
        try:
            raw = mp.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"无法读取文档 {mp.relative_to(ROOT)}: {exc}")
            continue
        scan_secrets(raw, str(mp.relative_to(ROOT)), errors)


def build_board(check_only: bool) -> int:
    errors: list[str] = []
    scan_markdown_files(errors)

    config = load_json(CONFIG_PATH, errors)
    if config is None:
        for e in errors:
            print(e, file=sys.stderr)
        return 1

    docs_out = []
    for doc in config.get("docs", []):
        rel_p = doc.get("path", "")
        full_p = ROOT / rel_p
        if not rel_p or not full_p.is_file():
            errors.append(f"board.config.json docs 引用了不存在的文件: '{rel_p}'")
            continue
        docs_out.append(doc)

    skill_version = "1.0.0"
    manifest_p = SKILL_DIR / "manifest.json"
    if manifest_p.is_file():
        mdata = load_json(manifest_p, errors)
        if mdata:
            skill_version = str(mdata.get("version") or "1.0.0")

    lane_meta_map = {item["id"]: item for item in config.get("lanes", [])}
    milestone_ids = {item["id"] for item in config.get("milestones", [])}

    lanes_out = []
    all_tasks = []
    task_ids: set[str] = set()
    all_blockers = []
    blocker_ids: set[str] = set()

    lane_files = sorted(LANES_DIR.glob("*.json"))
    if not lane_files:
        errors.append("data/lanes/ 下没有任何泳道文件")

    for lf in lane_files:
        data = load_json(lf, errors)
        if data is None:
            continue
        lane_id = data.get("laneId", "")
        if lane_id not in lane_meta_map:
            errors.append(f"{lf.relative_to(ROOT)}: 未知 laneId '{lane_id}'")
            continue
        feas = data.get("feasibility") or {}
        f_score = feas.get("score")
        if not isinstance(f_score, int) or not (0 <= f_score <= 100):
            errors.append(f"{lf.relative_to(ROOT)}: feasibility.score 必须是 0~100 整数")
            f_score = 0
        f_level = feas.get("level") or level_from_score(f_score)
        if f_level not in VALID_FEASIBILITY_LEVEL:
            errors.append(f"{lf.relative_to(ROOT)}: 无效 feasibility.level '{f_level}'")

        lane_tasks = []
        for task in data.get("tasks", []):
            tid = task.get("id", "")
            if not tid or tid in task_ids:
                errors.append(f"{lf.relative_to(ROOT)}: 任务 ID 为空或重复 '{tid}'")
                continue
            task_ids.add(tid)
            ms = task.get("milestone", "")
            if ms not in milestone_ids:
                errors.append(f"{tid}: 未知 milestone '{ms}'")
            st = task.get("status", "")
            if st not in VALID_TASK_STATUS:
                errors.append(f"{tid}: 无效 status '{st}'")
            prog = task.get("progress", 0)
            if not isinstance(prog, int) or not (0 <= prog <= 100):
                errors.append(f"{tid}: progress 必须是 0~100 整数")
            tfeas = task.get("feasibility", f_score)
            if not isinstance(tfeas, int) or not (0 <= tfeas <= 100):
                errors.append(f"{tid}: feasibility 必须是 0~100 整数")
            enriched = dict(task)
            enriched["laneId"] = lane_id
            lane_tasks.append(enriched)
            all_tasks.append(enriched)

        for blk in data.get("blockers", []):
            bid = blk.get("id", "")
            if not bid or bid in blocker_ids:
                errors.append(f"{lf.relative_to(ROOT)}: 卡点 ID 为空或重复 '{bid}'")
                continue
            blocker_ids.add(bid)
            if blk.get("severity") not in VALID_BLOCKER_SEV:
                errors.append(f"{bid}: 无效 severity '{blk.get('severity')}'")
            if blk.get("status") not in VALID_BLOCKER_STATUS:
                errors.append(f"{bid}: 无效 status '{blk.get('status')}'")
            b_out = dict(blk)
            b_out["sourceLane"] = lane_id
            all_blockers.append(b_out)

        active_tasks = [t for t in lane_tasks if t["status"] != "cut"]
        done_count = sum(1 for t in active_tasks if t["status"] == "done")
        blocked_count = sum(1 for t in active_tasks if t["status"] == "blocked")
        in_prog_count = sum(1 for t in active_tasks if t["status"] == "in_progress")
        avg_progress = round(sum(t["progress"] for t in active_tasks) / len(active_tasks)) if active_tasks else 0
        open_blk_count = sum(1 for b in data.get("blockers", []) if b.get("status") == "open")

        meta = lane_meta_map[lane_id]
        lanes_out.append({
            "id": lane_id,
            "name": meta["name"],
            "role": meta["role"],
            "color": meta["color"],
            "owner": data.get("owner") or meta["owner"],
            "updatedAt": data.get("updatedAt", ""),
            "feasibility": {
                "score": f_score,
                "level": f_level,
                "summary": feas.get("summary", ""),
            },
            "stats": {
                "total": len(active_tasks),
                "cut": len(lane_tasks) - len(active_tasks),
                "done": done_count,
                "inProgress": in_prog_count,
                "blocked": blocked_count,
                "todo": max(0, len(active_tasks) - done_count - in_prog_count - blocked_count),
                "progress": avg_progress,
                "openBlockers": open_blk_count,
            },
        })

    for t in all_tasks:
        for dep in t.get("dependsOn", []):
            if dep not in task_ids:
                errors.append(f"{t['id']}: 依赖的任务 '{dep}' 不存在")

    lane_order = {item["id"]: i for i, item in enumerate(config.get("lanes", []))}
    lanes_out.sort(key=lambda x: lane_order.get(x["id"], 999))

    updates = []
    if UPDATES_DIR.exists():
        for uf in sorted(UPDATES_DIR.glob("*.json")):
            udata = load_json(uf, errors)
            if udata is None:
                continue
            if udata.get("laneId") not in lane_meta_map:
                errors.append(f"{uf.relative_to(ROOT)}: 未知 laneId '{udata.get('laneId')}'")
                continue
            updates.append(udata)
    updates.sort(key=lambda u: u.get("timestamp", ""), reverse=True)

    sev_order = {"P0": 0, "P1": 1, "P2": 2}
    all_blockers.sort(
        key=lambda b: (
            0 if b.get("status") == "open" else 1,
            sev_order.get(b.get("severity", "P2"), 9),
            b.get("createdAt", ""),
        )
    )

    if errors:
        print("校验失败：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    active_all = [t for t in all_tasks if t["status"] != "cut"]
    overall_progress = round(sum(t["progress"] for t in active_all) / len(active_all)) if active_all else 0
    open_blockers = [b for b in all_blockers if b.get("status") == "open"]
    p0_open = sum(1 for b in open_blockers if b.get("severity") == "P0")
    overall_feas_score = (
        round(sum(l["feasibility"]["score"] for l in lanes_out) / len(lanes_out))
        if lanes_out
        else 0
    )
    if p0_open >= 2 and overall_feas_score > 70:
        overall_feas_level = "at_risk" if overall_feas_score < 60 else "medium"
    else:
        overall_feas_level = level_from_score(overall_feas_score)

    trend_points = []
    latest_by_lane = {l["id"]: l["feasibility"]["score"] for l in lanes_out}
    seen_lanes: dict[str, int] = {}
    for u in sorted(updates, key=lambda x: x.get("timestamp", "")):
        uf = u.get("feasibility")
        if isinstance(uf, dict) and isinstance(uf.get("score"), int):
            seen_lanes[u["laneId"]] = uf["score"]
            snap = dict(latest_by_lane)
            snap.update(seen_lanes)
            trend_points.append({
                "timestamp": u.get("timestamp", ""),
                "laneId": u["laneId"],
                "score": uf["score"],
                "overall": round(sum(seen_lanes.values()) / len(seen_lanes)),
                "author": u.get("author", ""),
                "summary": u.get("summary", ""),
            })

    generated = {
        "generatedAt": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
        "project": config["project"],
        "repo": config["repo"],
        "branch": config.get("branch", "refactor/20261230-toolhub-v2"),
        "skillVersion": skill_version,
        "targetWindow": config["targetWindow"],
        "holidayNote": config.get("holidayNote", ""),
        "definitionOfDone": config.get("definitionOfDone", ""),
        "hardGates": config.get("hardGates", []),
        "milestones": config.get("milestones", []),
        "docs": docs_out,
        "feasibilityLevels": config.get("feasibilityLevels", []),
        "summary": {
            "totalTasks": len(active_all),
            "cutTasks": len(all_tasks) - len(active_all),
            "doneTasks": sum(1 for t in active_all if t["status"] == "done"),
            "inProgressTasks": sum(1 for t in active_all if t["status"] == "in_progress"),
            "blockedTasks": sum(1 for t in active_all if t["status"] == "blocked"),
            "todoTasks": sum(1 for t in active_all if t["status"] == "todo"),
            "progress": overall_progress,
            "feasibilityScore": overall_feas_score,
            "feasibilityLevel": overall_feas_level,
            "openBlockers": len(open_blockers),
            "p0Blockers": p0_open,
            "p1Blockers": sum(1 for b in open_blockers if b.get("severity") == "P1"),
            "p2Blockers": sum(1 for b in open_blockers if b.get("severity") == "P2"),
            "totalUpdates": len(updates),
        },
        "lanes": lanes_out,
        "tasks": all_tasks,
        "blockers": all_blockers,
        "updates": updates,
        "trend": trend_points,
    }

    if not check_only:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUT_PATH.write_text(json.dumps(generated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"已生成 {OUT_PATH.relative_to(ROOT)}（{len(active_all)} 任务 / {len(open_blockers)} 活跃卡点 / "
            f"{len(updates)} 条上报 / {len(docs_out)} 份方案 / skill v{skill_version}）"
        )
    else:
        print(
            f"校验通过（{len(active_all)} 任务 / {len(open_blockers)} 活跃卡点 / "
            f"{len(updates)} 条上报 / {len(docs_out)} 份方案 / skill v{skill_version}）"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="仅校验不写入产物")
    args = parser.parse_args()
    return build_board(args.check)


if __name__ == "__main__":
    raise SystemExit(main())
