"""Fleet runner: turn one automation run into one agent conversation.

The automation service unpacks this plugin, runs ``runner/setup.sh`` and then
this entrypoint inside the agent-server sandbox. The runner decides *what* the
agent is asked to do — the prompt lives in ``prompts/<task>.md`` in this
repository, so the repository is the source of truth for the fleet and no
prompt is ever copied into a tarball.

``config.task`` selects the prompt. Triase additionally claims the dispatch
target the issue-triage bridge queued, because ``POST /{id}/dispatch`` carries
no body; Gerbang reads its target from the pull-request list itself (the
``SASARAN`` rule in its prompt).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import traceback
import urllib.error
import urllib.request

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SUPPORTED_TASKS = ("triase", "gerbang")


def get_secret(name: str) -> str:
    """Read one account secret: agent server locally, OpenHands API on cloud."""
    url = os.environ.get("AGENT_SERVER_URL", "").rstrip("/")
    key = os.environ.get("SESSION_API_KEY") or os.environ.get("OH_SESSION_API_KEYS_0", "")
    if url:
        url = f"{url}/api/settings/secrets/{name}"
    else:
        api = os.environ["OPENHANDS_CLOUD_API_URL"].rstrip("/")
        url = f"{api}/api/v1/sandboxes/{os.environ['SANDBOX_ID']}/settings/secrets/{name}"
    with urllib.request.urlopen(
        urllib.request.Request(url, headers={"X-Session-API-Key": key}), timeout=30
    ) as response:
        return response.read().decode().strip()


def fire_callback(status: str = "COMPLETED", error: str | None = None) -> None:
    """Report the run result; the service marks a silent run as failed."""
    url = os.environ.get("AUTOMATION_CALLBACK_URL", "")
    if not url:
        return
    body = {"status": status, "run_id": os.environ.get("AUTOMATION_RUN_ID", "")}
    if error:
        body["error"] = error
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30):
            pass
    except Exception:  # the callback must never mask the real failure
        print("[runner] callback failed", flush=True)


def load_config() -> dict:
    path = os.environ.get("AUTOMATION_CONFIG_PATH", "")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    return {}


def load_prompt(task: str) -> str:
    path = os.path.join(PLUGIN_ROOT, "prompts", f"{task}.md")
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def find_repository(repository: str) -> str | None:
    """Return an existing clone of ``owner/repo`` below the sandbox root."""
    name = repository.rsplit("/", 1)[-1]
    candidates = [
        os.path.join(os.getcwd(), name),
        os.path.join(os.path.dirname(os.getcwd()), name),
        os.path.join("/workspace/project", name),
    ]
    for candidate in candidates:
        if os.path.isdir(os.path.join(candidate, ".git")):
            return candidate
    return None


def ensure_repository(repository: str) -> str | None:
    """Use the platform clone when present, else clone it ourselves."""
    found = find_repository(repository)
    if found:
        print(f"[runner] repository already cloned at {found}", flush=True)
        return found
    token = ""
    try:
        token = get_secret("GITHUB_TOKEN")
    except Exception as exc:  # a public repo clones without a token
        print(f"[runner] no GITHUB_TOKEN for the clone: {exc}", flush=True)
    target = os.path.join(os.getcwd(), repository.rsplit("/", 1)[-1])
    auth = f"x-access-token:{token}@" if token else ""
    url = f"https://{auth}github.com/{repository}.git"
    try:
        subprocess.run(
            ["git", "clone", "--depth=50", url, target],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
        print(f"[runner] cloned {repository} into {target}", flush=True)
        return target
    except subprocess.CalledProcessError as exc:
        print(f"[runner] clone failed: {exc.stderr[-400:]}", flush=True)
        return None


def claim_target(task: str, config: dict) -> str:
    """Append the claimed dispatch target block for the triage prompt."""
    if task != "triase":
        return ""
    api_key = ""
    for name in ("AUTOMATION_API_KEY", "OPENHANDS_API_KEY"):
        try:
            api_key = get_secret(name)
            if api_key:
                break
        except Exception:
            continue
    if not api_key:
        raise RuntimeError("no AUTOMATION_API_KEY / OPENHANDS_API_KEY secret for the KV claim")
    os.environ["OPENHANDS_API_KEY"] = api_key
    automation_id = os.environ.get("AUTOMATION_ID") or config.get("automation_id") or ""
    if not automation_id:
        raise RuntimeError("AUTOMATION_ID is unknown; cannot bind a dispatch target")
    from dispatch_target import claim_dispatch_target, render_dispatch_target  # noqa: PLC0415

    target = claim_dispatch_target(wait_seconds=30, automation_id=automation_id)
    if not target:
        raise RuntimeError("tak ada target dispatch untuk run ini (fail closed)")
    return render_dispatch_target(target)


def run_conversation(prompt: str) -> None:
    from openhands.sdk import Conversation  # noqa: PLC0415
    from openhands.sdk.automation import automation_conversation_kwargs  # noqa: PLC0415
    from openhands.tools.preset.default import get_default_agent  # noqa: PLC0415
    from openhands.workspace import OpenHandsCloudWorkspace  # noqa: PLC0415

    api_key = os.environ.get("SESSION_API_KEY") or os.environ.get("OH_SESSION_API_KEYS_0", "")
    api_url = os.environ.get("AGENT_SERVER_URL", "")
    profile = os.environ.get("AUTOMATION_MODEL") or None

    with OpenHandsCloudWorkspace(
        local_agent_server_mode=True,
        cloud_api_url=api_url,
        cloud_api_key=api_key,
    ) as workspace:
        try:
            llm = workspace.get_llm(profile_name=profile)
        except FileNotFoundError:
            if not profile:
                raise
            print(f"[runner] profile {profile!r} is gone; using the default", flush=True)
            llm = workspace.get_llm()
        agent = get_default_agent(llm=llm, cli_mode=True)
        conversation = Conversation(
            agent=agent,
            workspace=workspace,
            **automation_conversation_kwargs(),
        )
        conversation.send_message(prompt)
        conversation.run()
        conversation.close()


def main() -> int:
    config = load_config()
    task = config.get("task", "")
    if task not in SUPPORTED_TASKS:
        raise SystemExit(f"config.task must be one of {SUPPORTED_TASKS}, got {task!r}")
    repository = config.get("repository") or "cipansor/cipansor"
    prompt = load_prompt(task)
    prompt += claim_target(task, config)
    clone = ensure_repository(repository)
    location = clone or "(clone gagal — clone sendiri sebelum membaca kode)"
    prompt += (
        "\n\n## Repositori\n\n"
        f"Repo `{repository}` tersedia di `{location}`. Bekerja dari direktori itu.\n"
    )
    print(f"[runner] task={task} prompt={len(prompt)} chars repository={location}", flush=True)
    run_conversation(prompt)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:
        traceback.print_exc()
        fire_callback("ERROR", error=f"{type(exc).__name__}: {exc}")
        sys.exit(1)
