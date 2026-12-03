"""Run one (harness, model, task) trial in a Docker sandbox and grade it.

Flow per trial (mirrors Harbor): start container -> stage data -> run /harness/agent.sh
-> copy /trace out -> copy tests in and run the verifier with the gold answer -> remove container.
The agent never sees the verifier env (gold answer) or the tests.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from .tasks import CACHE, ROOT, Task

IMAGE = "mha-task:pi1.5.2"
BASE_IMAGE = "docker.io/savatar101/env-data-agent-train@sha256:7b3f7e22780b431ce0d43717dcef6875cde84baeee824cc87e968374d62d3470"
DATA_CACHE = CACHE / "data"

MODELS = {  # name -> (pi provider, pi model id); see docker/pi-agent/models.json
    "lfm3-pi": ("local-pi", "lfm3-harbor-pi"),
    "lfm3-base": ("local-base", "lfm3-base"),
}


def _docker(*args: str, timeout: float | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=check)


def _stage_data(cid: str, task: Task) -> None:
    prefix = task.env.get("BUCKET_PREFIX", "").strip("/")
    cached = DATA_CACHE / prefix
    if cached.is_dir() and any(cached.iterdir()):
        _docker("exec", cid, "mkdir", "-p", "/home/user/input")
        _docker("cp", f"{cached}/.", f"{cid}:/home/user/input/")
        return
    for attempt in range(3):
        r = _docker("exec", cid, "python3", "/opt/pull_bucket.py", timeout=300, check=False)
        if r.returncode == 0:
            break
        time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"data pull failed: {r.stdout[-500:]} {r.stderr[-500:]}")
    cached.mkdir(parents=True, exist_ok=True)
    _docker("cp", f"{cid}:/home/user/input/.", str(cached))


def summarize_trace(trace_dir: Path) -> dict:
    """Count model calls, tool calls and tokens over every pi call the harness made.

    Counts per-message `message_end` events, not the final `agent_end` summary: a pi call killed by a
    harness's time guard never emits `agent_end` (and its last line may be cut off).
    """
    s = {"pi_calls": 0, "turns": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "tools": {},
         "killed_calls": 0}
    for f in sorted(trace_dir.glob("pi-*.jsonl")):
        s["pi_calls"] += 1
        ended = False
        for line in f.read_text().splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") == "agent_end":
                ended = True
            if e.get("type") != "message_end":
                continue
            for m in [e.get("message", {})]:
                if m.get("role") != "assistant":
                    continue
                s["turns"] += 1
                if m.get("stopReason") == "error":
                    s["model_errors"] = s.get("model_errors", 0) + 1
                    s["model_error_msg"] = str(m.get("errorMessage"))[:200]
                u = m.get("usage", {})
                s["input_tokens"] += u.get("input", 0) + u.get("cacheRead", 0)
                s["output_tokens"] += u.get("output", 0)
                for c in m.get("content", []):
                    if c.get("type") == "toolCall":
                        s["tool_calls"] += 1
                        s["tools"][c.get("name", "?")] = s["tools"].get(c.get("name", "?"), 0) + 1
        s["killed_calls"] += 0 if ended else 1
    return s


def run_trial(harness_dir: Path, model: str, task: Task, out_dir: Path, timeout: float | None = None) -> dict:
    if task.image != BASE_IMAGE:
        raise RuntimeError(f"{task.id}: unexpected image {task.image}; rebuild docker/Dockerfile for it")
    provider, model_id = MODELS[model]
    timeout = timeout or task.agent_timeout
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"mha-{uuid.uuid4().hex[:10]}"
    env_args = [a for k, v in task.env.items() for a in ("-e", f"{k}={v}")]
    result = {"task": task.id, "model": model, "difficulty": task.meta.get("difficulty_tier"),
              "question": task.verifier_env.get("QUESTION"),
              "gold": task.verifier_env.get("EXPECTED_ANSWER"), "answer": None, "correctness": 0.0,
              "timed_out": False, "error": None}
    t0 = time.time()
    try:
        _docker("run", "-d", "--platform", "linux/amd64", "--name", name, "--memory", "1g", "--cpus", "1",
                "--add-host", "host.docker.internal:host-gateway",
                "-e", f"PI_PROVIDER={provider}", "-e", f"PI_MODEL={model_id}", *env_args,
                "-v", f"{ROOT / 'docker/pi-agent/models.json'}:/root/.pi/agent/models.json:ro",
                "-v", f"{ROOT / 'docker/mha-pi'}:/usr/local/bin/mha-pi:ro",
                "-v", f"{harness_dir.resolve()}:/harness:ro",
                IMAGE, "sleep", "infinity")
        _stage_data(name, task)
        _docker("exec", name, "mkdir", "-p", "/task", "/trace")
        _docker("cp", str(task.path / "instruction.md"), f"{name}:/task/instruction.md")

        t_agent = time.time()
        try:
            r = _docker("exec", "-w", "/workdir", name, "timeout", "-k", "10", str(int(timeout)),
                        "bash", "/harness/agent.sh", timeout=timeout + 60, check=False)
            agent_log = f"exit={r.returncode}\n--- stdout\n{r.stdout[-20000:]}\n--- stderr\n{r.stderr[-20000:]}"
            result["timed_out"] = r.returncode in (124, 137)
        except subprocess.TimeoutExpired:
            agent_log, result["timed_out"] = "host timeout", True
        result["agent_seconds"] = round(time.time() - t_agent, 1)
        (out_dir / "agent.log").write_text(agent_log)

        trace = out_dir / "trace"
        shutil.rmtree(trace, ignore_errors=True)
        _docker("cp", f"{name}:/trace", str(trace), check=False)
        result.update(summarize_trace(trace) if trace.exists() else {})
        if result.get("model_errors"):  # model server failed: infra error, not a model failure
            result["error"] = f"model server error: {result.get('model_error_msg')}"

        # Verify: tests and gold answer enter the container only now, after the agent is done.
        _docker("cp", str(task.path / "tests"), f"{name}:/tests")
        v_env = [a for k, v in task.verifier_env.items() for a in ("-e", f"{k}={v}")]
        v = _docker("exec", *v_env, name, "bash", "/tests/test.sh", timeout=180, check=False)
        ans = _docker("exec", name, "cat", "/workdir/answer.txt", check=False)
        result["answer"] = ans.stdout[:500] if ans.returncode == 0 else None
        reward = _docker("exec", name, "sh", "-c", "cat /logs/verifier/reward.json /logs/verifier/reward.txt 2>/dev/null", check=False).stdout.strip()
        try:
            last = [l for l in reward.splitlines() if l.strip()][-1]
            parsed = json.loads(last)
            result["correctness"] = float(parsed["correctness"] if isinstance(parsed, dict) else parsed)
        except (IndexError, ValueError, KeyError, TypeError):
            result["error"] = f"bad reward: {reward[:200]!r} {v.stderr[-300:]}"
        result["verifier_log"] = v.stderr[-1000:]
    except Exception as e:  # infra failure, not a model failure
        result["error"] = f"{type(e).__name__}: {e}"
    finally:
        _docker("rm", "-f", name, check=False)
    result["seconds"] = round(time.time() - t0, 1)
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    return result
