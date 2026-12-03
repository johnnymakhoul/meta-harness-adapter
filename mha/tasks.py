"""Fetch SmolDataEnvs Harbor tasks and build task sets."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

import pandas as pd
from huggingface_hub import hf_hub_download, snapshot_download

REPO = "FineEnvs/SmolDataEnvs-harbor-train"
REVISION = "main"  # v1.1+: no HF_TOKEN in task.toml
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
TASKS_DIR = CACHE / "tasks"
TASKSETS = ROOT / "tasksets"

# The LFM3-1.7B-pi adapter trained on early tasks; its card evaluates on "tasks 1,000 and up".
HELD_OUT_FROM = 1000


@dataclass
class Task:
    id: str
    path: Path
    instruction: str
    image: str
    env: dict[str, str]          # agent-visible environment (data bucket only)
    verifier_env: dict[str, str]  # gold answer etc. -- never given to the agent
    agent_timeout: float
    meta: dict

    @classmethod
    def load(cls, task_id: str) -> "Task":
        path = fetch(task_id)
        cfg = tomllib.loads((path / "task.toml").read_text())
        return cls(
            id=task_id,
            path=path,
            instruction=(path / "instruction.md").read_text(),
            image=cfg["environment"]["docker_image"],
            env=dict(cfg["environment"].get("env", {})),
            verifier_env=dict(cfg.get("verifier", {}).get("env", {})),
            agent_timeout=float(cfg.get("agent", {}).get("timeout_sec", 600)),
            meta=dict(cfg.get("metadata", {})),
        )


def manifest() -> pd.DataFrame:
    p = hf_hub_download(REPO, "manifest.parquet", repo_type="dataset", revision=REVISION, cache_dir=CACHE / "hf")
    df = pd.read_parquet(p)
    df["row"] = range(len(df))
    return df


def fetch(task_id: str) -> Path:
    dest = TASKS_DIR / task_id
    if not (dest / "task.toml").exists():
        snapshot_download(REPO, repo_type="dataset", revision=REVISION, allow_patterns=[f"tasks/{task_id}/*"],
                          local_dir=CACHE, cache_dir=CACHE / "hf")
    return dest


def read_set(name: str) -> list[str]:
    return [l.strip() for l in (TASKSETS / f"{name}.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]


def make_sets(n_search: int = 30, n_test: int = 40, seed: int = 0) -> None:
    """Held-out tasks only, split by Kaggle dataset so no dataset is in both sets.

    The search set leans toward medium/hard: the base adapter already solves most easy tasks.
    """
    df = manifest()
    df = df[df.row >= HELD_OUT_FROM]
    kaggles = df.kaggle.drop_duplicates().sample(frac=1, random_state=seed).tolist()
    half = len(kaggles) // 2
    search_pool = df[df.kaggle.isin(kaggles[:half])]
    test_pool = df[df.kaggle.isin(kaggles[half:])]

    def pick(pool: pd.DataFrame, n: int, mix: dict[str, float]) -> list[str]:
        out = []
        for tier, frac in mix.items():
            sub = pool[pool.difficulty_tier == tier].drop_duplicates("kaggle")
            out += sub.sample(min(len(sub), round(n * frac)), random_state=seed).task_dir.tolist()
        return sorted(out)

    TASKSETS.mkdir(exist_ok=True)
    for name, pool, n, mix in [("search", search_pool, n_search, {"easy": 0.2, "medium": 0.5, "hard": 0.3}),
                               ("test", test_pool, n_test, {"easy": 0.3, "medium": 0.5, "hard": 0.2})]:
        ids = pick(pool, n, mix)
        (TASKSETS / f"{name}.txt").write_text(
            f"# {name}: {len(ids)} held-out SmolDataEnvs tasks (rows >= {HELD_OUT_FROM}), seed {seed}\n" + "\n".join(ids) + "\n")
        print(f"{name}: {len(ids)} tasks")
