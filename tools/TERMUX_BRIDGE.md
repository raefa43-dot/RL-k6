# RL-k6 Termux Bridge (restricted v1)

This optional helper lets the repository owner request a small set of local diagnostics and receive the output as a comment on GitHub issue #15.

## Safety boundaries

- Runs only fixed task names: `full_tests`, `pipeline_tests`, `compile_check`, `diff_check`, `git_status`.
- Never runs arbitrary shell commands or executes code supplied in comments.
- Accepts task requests only from GitHub user `raefa43-dot`, on issue #15.
- Refuses to run when the local Git branch is `main`.
- Does not pull, checkout, edit source files, commit, push, merge, access exchange credentials, or place orders.
- The GitHub token is read from the Termux process environment and is never written to the repository or state file.

The repository is public. The control issue is public too. The bridge ignores comments from everyone except the repository owner. Do not post secrets or personal information in that issue.

## 1. Create a narrowly scoped GitHub token

Create a **fine-grained personal access token** in GitHub:
1. Select only the repository `RL-k6`.
2. Set **Issues: Read and write**.
3. Do not grant Contents, Actions, Administration, or other permissions.
4. Choose a short expiry (for example, 7 days).

The token is used only to read comments from issue #15 and post diagnostic results. Never send the token to ChatGPT or commit it.

## 2. Install/run from Termux

The bridge script is `tools/termux_bridge.py`. From the existing local RL-k6 checkout, fetch the development branch containing this file without switching branches or discarding local work:

```bash
cd ~/RL-k6 || exit 1
git fetch origin tools/termux-bridge-v1
```

If you want to run the bridge from your current development branch, copy only this new helper file from the fetched branch (this does not overwrite project source files):

```bash
git show FETCH_HEAD:tools/termux_bridge.py > tools/termux_bridge.py
```

Check the active branch first; it must not be `main`:

```bash
git branch --show-current
```

Enter the token without placing it in shell history:

```bash
read -s -p "GitHub bridge token: " RLK6_BRIDGE_TOKEN
echo
export RLK6_BRIDGE_TOKEN
python tools/termux_bridge.py --once
```

If the one-time check succeeds, keep the same Termux session open and start continuous polling:

```bash
python tools/termux_bridge.py
```

Stop it with Ctrl+C. The phone must remain online and Termux must remain running for requests to be processed.

## 3. Available tasks

A task request is a comment on https://github.com/raefa43-dot/RL-k6/issues/15 in this exact format:

```
<!-- RLK6_TASK -->
{"task_id":"unique-id","task":"full_tests"}
```

Allowed task values: `full_tests`, `pipeline_tests`, `compile_check`, `diff_check`, `git_status`.

The bridge posts the result back to issue #15. It runs tests against the local checkout as it exists; it does not synchronize code automatically. Review the reported branch before interpreting results.

## Limitations

This is a diagnostic bridge, not a remote shell or autonomous coding agent. Source changes are prepared separately on a development branch and must be fetched/reviewed locally. It does not keep running when Android stops Termux or the device loses connectivity.
