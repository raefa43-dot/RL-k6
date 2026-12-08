#!/usr/bin/env python3
"""Restricted RL-k6 Termux bridge: runs predefined diagnostics only."""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

API = "https://api.github.com"
OWNER, REPO, DEFAULT_ISSUE = "raefa43-dot", "RL-k6", 15
MARKER = "<!-- RLK6_TASK -->"
STATE_PATH = Path.home() / ".rlk6_bridge_state.json"
TOKEN_PATH = Path.home() / ".config" / "rlk6" / "bridge_token"
USER_AGENT = "RL-k6-Termux-Bridge/1.0"

# Fixed allowlist: never execute text supplied in an issue comment.
TASKS = {
    "full_tests": ([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], 1200, "Full unittest suite"),
    "pipeline_tests": ([sys.executable, "-m", "unittest", "tests.test_pipeline", "tests.test_incremental_empty_response", "tests.test_pipeline_restart", "tests.test_pipeline_closed_catchup", "-v"], 600, "Pipeline regression tests"),
    "compile_check": ([sys.executable, "-m", "compileall", "-q", "data", "engines", "features", "tests"], 300, "Python compile check"),
    "diff_check": (["git", "diff", "--check"], 120, "Git whitespace check"),
    "git_status": (["git", "status", "--short", "--branch"], 60, "Git working-tree status"),
}

def api_request(token, path, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": USER_AGENT,
        "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8")) if raw else {}

def load_state():
    try:
        return int(json.loads(STATE_PATH.read_text()).get("last_comment_id", 0))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return 0

def save_state(comment_id):
    temp = STATE_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps({"last_comment_id": comment_id}))
    temp.replace(STATE_PATH)
    try: temp.chmod(0o600)
    except OSError: pass

def verify_worktree(root):
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True).stdout.strip()
    top, branch, remote = git("rev-parse", "--show-toplevel"), git("branch", "--show-current"), git("remote", "get-url", "origin")
    if Path(top).resolve() != root.resolve(): raise RuntimeError("Run from the RL-k6 repository root.")
    if branch == "main": raise RuntimeError("Safety stop: bridge refuses to run on main.")
    if "RL-k6" not in remote: raise RuntimeError("origin does not look like RL-k6.")
    return branch

def run_task(root, name):
    command, timeout, description = TASKS[name]
    started = time.time()
    try:
        p = subprocess.run(command, cwd=root, text=True, capture_output=True, timeout=timeout, check=False)
        output, code = (p.stdout or "") + (p.stderr or ""), p.returncode
        status = "success" if code == 0 else "failed"
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes): stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr, bytes): stderr = stderr.decode("utf-8", errors="replace")
        output, code, status = stdout + stderr + "\nTASK TIMED OUT", 124, "timeout"
    return {"task": name, "description": description, "status": status, "exit_code": code,
            "duration_seconds": round(time.time()-started, 2), "output": output[-12000:]}

def parse_task(comment):
    if comment.get("user", {}).get("login") != OWNER: return None
    body = comment.get("body") or ""
    if not body.startswith(MARKER): return None
    try: payload = json.loads(body[len(MARKER):].strip())
    except json.JSONDecodeError: return None
    if not isinstance(payload, dict): return None
    task_id, task = payload.get("task_id"), payload.get("task")
    if not isinstance(task_id, str) or not (1 <= len(task_id) <= 80): return None
    if not isinstance(task, str) or task not in TASKS: return None
    return task_id, task

def post_result(token, issue, task_id, source_id, result, branch):
    report = {"bridge": "RL-k6 Termux Bridge", "task_id": task_id,
              "source_comment_id": source_id, "branch": branch, **result}
    body = "RL-k6 Termux Bridge result\n\n~~~json\n" + json.dumps(report, ensure_ascii=False, indent=2) + "\n~~~"
    api_request(token, f"/repos/{OWNER}/{REPO}/issues/{issue}/comments", "POST", {"body": body})

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", type=int, default=DEFAULT_ISSUE)
    parser.add_argument("--interval", type=int, default=45)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--repo", default=".")
    args = parser.parse_args()
    token = os.environ.get("RLK6_BRIDGE_TOKEN", "").strip()
    if not token:
        try:
            token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        except OSError:
            token = ""
    if not token:
        raise SystemExit(f"No token found. Set RLK6_BRIDGE_TOKEN or save it at {TOKEN_PATH}.")
    if TOKEN_PATH.exists():
        try:
            mode = TOKEN_PATH.stat().st_mode & 0o777
            if mode & 0o077:
                raise SystemExit(f"Unsafe token-file permissions {mode:o}; run chmod 600 {TOKEN_PATH}")
        except OSError as exc:
            raise SystemExit(f"Cannot verify token-file permissions: {exc}")
    root = Path(args.repo).resolve()
    branch = verify_worktree(root)
    print(f"Bridge ready | branch={branch} | issue=#{args.issue}", flush=True)
    last_id = load_state()
    while True:
        try:
            comments = api_request(token, f"/repos/{OWNER}/{REPO}/issues/{args.issue}/comments?per_page=100")
            for comment in comments:
                comment_id = int(comment.get("id", 0))
                if comment_id <= last_id: continue
                parsed = parse_task(comment)
                if not parsed:
                    last_id = max(last_id, comment_id); save_state(last_id); continue
                task_id, task_name = parsed
                print(f"Running approved task: {task_name} ({task_id})", flush=True)
                result = run_task(root, task_name)
                post_result(token, args.issue, task_id, comment_id, result, branch)
                last_id = max(last_id, comment_id); save_state(last_id)
                print(f"Finished: {result['status']} (exit={result['exit_code']})", flush=True)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"Network/API error: {exc}", file=sys.stderr, flush=True)
        except Exception as exc:
            print(f"Bridge error: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        if args.once: break
        time.sleep(max(20, args.interval))

if __name__ == "__main__":
    main()
