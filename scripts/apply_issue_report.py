#!/usr/bin/env python3
"""Parse structured JSON progress report from a GitHub Issue (--via-issue) and apply it via board_cli.py."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "skill" / "mofang-sprint-board" / "scripts" / "board_cli.py"


def set_output(key: str, val: str) -> None:
    out_file = os.environ.get("GITHUB_OUTPUT", "")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(f"{key}={val}\n")


def main() -> int:
    body = os.environ.get("ISSUE_BODY", "")
    gh_user = os.environ.get("ISSUE_AUTHOR", "github-issue")
    m = re.search(r"```json\s*(\{.*?\})\s*```", body, flags=re.S)
    if not m:
        print("Issue 未包含 ```json ... ``` 结构化上报载荷，保留人工查看。")
        set_output("applied", "false")
        return 0

    payload = json.loads(m.group(1))
    ptype = payload.get("type", "")
    lane = payload.get("lane", "")
    author = payload.get("author") or gh_user

    cmd = [sys.executable, str(CLI)]
    if ptype == "task-update":
        cmd += [
            "task-update", "--no-push", "--no-self-update",
            "--lane", lane, "--author", author,
            "--task", str(payload["task"]),
            "--status", str(payload["status"]),
            "--progress", str(int(payload["progress"])),
            "--note", str(payload.get("note") or ""),
        ]
        if payload.get("feasibility") is not None:
            cmd += ["--feasibility", str(int(payload["feasibility"]))]
    elif ptype == "report":
        cmd += [
            "report", "--no-push", "--no-self-update",
            "--lane", lane, "--author", author,
            "--summary", str(payload["summary"]),
            "--feasibility", str(int(payload["feasibility"])),
            "--rationale", str(payload.get("rationale") or ""),
        ]
        for c in payload.get("completed") or []:
            cmd += ["--completed", str(c)]
        for n in payload.get("next") or []:
            cmd += ["--next", str(n)]
    elif ptype == "blocker-add":
        cmd += [
            "blocker-add", "--no-push", "--no-self-update",
            "--lane", lane, "--author", author,
            "--severity", str(payload.get("severity") or "P1"),
            "--title", str(payload["title"]),
            "--detail", str(payload.get("detail") or ""),
            "--impacted", ",".join(payload.get("impactedLanes") or [lane]),
            "--owner", str(payload.get("owner") or author),
            "--mitigation", str(payload.get("mitigation") or ""),
            "--eta", str(payload.get("eta") or ""),
        ]
        if payload.get("id"):
            cmd += ["--id", str(payload["id"])]
    elif ptype == "blocker-resolve":
        cmd += [
            "blocker-resolve", "--no-push", "--no-self-update",
            "--lane", lane, "--author", author,
            "--id", str(payload["id"]),
            "--note", str(payload.get("note") or ""),
        ]
    elif ptype == "assess":
        cmd += [
            "assess", "--no-push", "--no-self-update",
            "--lane", lane, "--author", author,
            "--score", str(int(payload["score"])),
            "--summary", str(payload["summary"]),
        ]
    else:
        print(f"未知上报类型 '{ptype}'，跳过自动应用。")
        set_output("applied", "false")
        return 0

    res = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    if res.returncode != 0:
        print(res.stderr or res.stdout, file=sys.stderr)
        return res.returncode
    print(res.stdout)
    set_output("applied", "true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
