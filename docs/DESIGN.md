# Meta-Harness-Adapter: co-optimizing harness code and model adapters

Status: draft · 2026-12-02

## 1. Summary

Two recent results improve an LLM agent from opposite sides:

- **Meta-Harness** (Lee et al., arXiv 2603.28052) freezes the model and searches over **harness code**.
  A coding-agent proposer reads every past candidate's source, scores and raw execution traces from a
  filesystem, then writes a new harness. On TerminalBench-2 it beat every hand-written Haiku 4.5 harness.
- **Harness adapters** (Hugging Face blog, "Introducing harness adapters") freeze the harness and train a
  **LoRA adapter** with GRPO *inside* the unmodified harness, using a proxy that records the exact tokens.
  Qwen3.8-27B under pi went from 39% to 55% on Terminal-Bench 2.1 while using about half the tokens.

Meta-Harness-Adapter (MHA) optimizes both halves together. It alternates between harness search with the
model fixed and adapter RL with the harness fixed. Both loops use one task pipeline, one objective and one
experience store.

## 2. Objective

For a frozen base model `M`, LoRA adapter `θ`, harness `H` and task distribution `X`:

```
(H*, θ*) = argmax_{H, θ}  E_{x~X, τ~p_{M+θ}(H, x)} [ r(τ, x) ]
r(τ, x)  = verifier_pass(τ, x) + λ · efficiency(τ)        # λ = 0.1, from the adapters post
```

Final candidates are compared on a Pareto front of **pass rate** against **cost** (tokens and tool calls
per task), as in Meta-Harness. Every result is stored under the pair `(harness_id, adapter_id)`. A score
recorded for a harness on its own means nothing in MHA, because the harness and the adapter affect each
other.

## 3. Architecture

```
                  ┌──────────────────────── Task pipeline ────────────────────────┐
                  │ Harbor tasks → openenv validate → difficulty filter → splits │
                  └──────────┬──────────────────────┬──────────────────┬──────────┘
                         search set            RL train set        held-out test
                             │                      │                    │
   ┌─────────────────────────▼───────┐   ┌──────────▼──────────────┐     │
   │ Phase H: Meta-Harness search    │   │ Phase A: Adapter RL     │     │
   │ proposer edits harness code     │──►│ AsyncGRPO inside H*     │     │
   │ model = M + θ_k (frozen)        │◄──│ harness = H* (frozen)   │     │
   └───────────────┬─────────────────┘   └──────────┬──────────────┘     │
                   │      writes                    │ writes             │
                   ▼                                ▼                    │
           ┌─────────────────── Experience store (filesystem) ───────────┐
           │ harnesses/, adapters/, evals/(H,θ)/, rollouts/, frontier     │
           └──────────────────────────────────────────────────────────────┘
                                                                         ▼
                                                         final eval of the Pareto front
```

### 3.1 Task pipeline (shared)

Reuse the recipe from the adapters post:

1. **Sources.** Harbor-format tasks from the Hub (SWE-smith, SWE-Gym/TaskTrove) plus Tasksmith tasks
   generated from merged PRs to cover skill gaps.
2. **Metadata screen.** Keep permissive licenses and training splits only. Drop duplicates, anything marked
   not-for-training, every target-benchmark task, and any repo those benchmarks use.
3. **Semantic validation.** Run `openenv validate` with these checks: `oracle_max`, `floor_gap`,
   `canary_floor` and `episode_determinism`. Keep rejected tasks, with the reason, in a separate split.
4. **Difficulty filter.** Run k attempts per task with the *current* `(H, θ)`. Keep tasks where
   `0 < pass_rate < 1`. This one filter covers both loops: GRPO gets no signal from tasks that always pass
   or always fail, and Meta-Harness needs a search set that is hard for the baseline.
5. **Splits.** Separate tasks by repo family so no repo appears in two splits:
   - `search` (~50–100 tasks): small and fast, so a run can afford about 50 full evaluations
   - `rl_train` (hundreds of tasks), capped at 40 per repo
   - `test`: held out and never shown to either loop

Re-run the difficulty filter at the start of each round, because tasks that were hard can become easy.

### 3.2 Phase H: harness search

This follows Meta-Harness Algorithm 1, with three changes:

- **Model under test** is `M + θ_k`, the latest adapter, merged into the weights and served by vLLM.
- **Seed population:** the frontier from the previous round, plus the harness the adapter was trained in.
  In round 0 the seeds are stock harnesses (for example pi, OpenCode, Terminus-KIRA).
- **Proposer context:** besides harness code, scores and traces, the proposer can read adapter metadata
  (training curves, tool-call trends, safeagents block counts) and the RL rollouts from §3.4.

Settings, per the paper's tips: k = 2–3 proposals per iteration, 10–20 iterations, a cheap interface
validation test before any full eval, and evaluation run outside the proposer.

The proposer gets its instructions from a **skill file** (`skills/meta-harness-adapter.md`). It specifies:

- the directory layout and the CLI commands
- the objective (pass rate against cost)
- what the proposer must never do: edit verifiers, test paths, the task pipeline or adapter weights,
  or hard-code task-specific strings

The skill should not tell the proposer how to diagnose failures.

### 3.3 Phase A: adapter RL

Train a LoRA for the best harness on the front, `H*`, with the adapters recipe:

- TRL `AsyncGRPOTrainer`, OpenEnv/Harbor rollouts, and the proxy recording exact tokens. The harness runs
  exactly as it ships; nothing re-implements its agent loop.
- LoRA `all-linear` at rank 32, LR 2e-5 (5e-5 is fast but unstable; 1e-4 collapses the rollouts),
  thinking off during rollouts, and the `--token-budget` setting raised as high as the hardware allows.
- Interleave tasks by repo family so each step mixes as many repos as possible.
- Run safeagents in the loop. A rising block rate is a stop signal.
- Pick the checkpoint on the search set only.

**Warm start.** Round k+1 continues from `θ_k` (a new LoRA on top of the merged `M + θ_k` also works). If
several harnesses on the front are worth keeping, train one specialist adapter per harness. They can then
be merged along the rank dimension (PEFT `cat`) at weight ½ into a super-adapter. The post found specialist
adapters were close to orthogonal, with cosine similarity of about 0.01.

### 3.4 Experience store

This is the key piece. The paper's ablation found that access to raw traces matters most: scores alone
reached 41.3 best accuracy, scores plus summaries 38.7, and full traces 56.7.

```
store/
  harnesses/<harness_id>/        source.py, parent_ids.json, proposer_reasoning.md
  adapters/<adapter_id>/         config.json, train_curves.jsonl, safeagents.jsonl, base_harness_id
  evals/<harness_id>__<adapter_id>/
      summary.json               pass@1, tokens, tool_calls, turns, per-task results
      traces/<task_id>.jsonl     prompts, tool calls, outputs, verifier result
  rollouts/<adapter_id>/         RL rollouts from the proxy, converted to the same trace schema
  frontier.json                  current Pareto front over (H, θ) pairs
```

A small CLI (`mha ls-frontier`, `mha top-k`, `mha diff A B`, `mha traces --task X --fail`) saves the
proposer from wasting tokens on navigation.

## 4. Round schedule

```
round 0: θ_0 = none
  H-phase(θ_0)                 → frontier F_0, pick H*_0
loop k = 1..K (K = 2–3):
  A-phase(H*_{k-1}, from θ_{k-1})  → θ_k
  re-score F_{k-1} under θ_k   (scores from θ_{k-1} are stale)
  re-run difficulty filter
  H-phase(θ_k, seeds = F_{k-1}) → F_k, pick H*_k
final: evaluate F_K on the held-out test set
```

**Stop** when a round improves the test-proxy (search set) Pareto front by less than ε, or when compute
runs out.

**Cheaper single-pass variant (MVP):** H-phase, then A-phase, then one short H-phase to re-tune. This alone
answers the main question: does a harness tuned for the base model stay best once the model is adapted?

## 5. Evaluation

- **Benchmarks:** Terminal-Bench 2.1 (all 89 tasks) and SWE-bench Pro (hard 51), all excluded from
  training and search. Add AutomationBench, run with its own agent loop, as an out-of-distribution check.
- **Settings:** one attempt per task at temperature 0.8, thinking off, plus a thinking-on pass. Caps:
  100 steps and 131k tokens per task.
- **Metrics:** pass@1, tokens and tool calls per task (over all tasks and over solved tasks), and paired
  significance (count newly solved vs. lost tasks, then McNemar).
- **Ablation grid:**

  |                      | base model `M` | `M + θ` (adapter trained in stock H) | `M + θ` (adapter trained in H*) |
  |----------------------|----------------|--------------------------------------|---------------------------------|
  | stock harness        | baseline       | harness-adapters result              | adapter transfer                |
  | Meta-Harness `H*`    | Meta-Harness result | harness transfer                | **MHA**                         |

  This shows whether the gains add up, overlap or interfere.
- **Overfitting audit:** a regex scan of evolved harnesses for task-specific strings, as the paper did.

## 6. Risks and mitigations

| Risk | Mitigation |
|---|---|
| **Both sides keep moving:** a new adapter makes harness scores stale, and harness changes shift the adapter's training distribution | Store results under `(H, θ)` pairs, re-score the front after every A-phase, and keep rounds few and long |
| **The harness hides the problem instead of the model learning to solve it** | Forbid edits to verifiers and test paths in the skill file and in validation; run safeagents during evals as well as during RL |
| **Overfitting to the search set** | Keep test separate from search and rl_train, run the regex audit, and evaluate on out-of-distribution tasks |
| **Harnesses can't be compared directly** (defaults such as compaction differ) | Only compare pairs on the fixed test set with identical caps |
| **Adapter overspecializes** to one harness's quirks | Merge specialists into a super-adapter at ½ and check cross-harness transfer (the post saw pi→OpenCode transfer) |
| **Cost** | Start with the MVP, keep the search set small, use a cheap validation test before any full eval |

## 7. Compute estimate (MVP)

- **H-phase:** about 40–60 candidates × ~80 search tasks, with one GPU serving vLLM and sandboxed rollouts
  as HF Jobs. The proposer is Claude Code on an Opus-class model.
- **A-phase:** about 150–200 GRPO steps on 2×B200 (one GPU for vLLM, one for training), roughly a third
  of one run from the post.
- **Re-score and the short H-phase:** about 30% of the first H-phase.

## 8. Open questions

1. Should the proposer also edit the **RL training settings**, such as λ, the task mix or the merge
   weight? That would turn the training recipe into another harness to search. It is a likely phase 2,
   but much more expensive per evaluation.
2. Is a joint step better than alternating? For example, the proposer could propose (harness, short RL
   run) pairs. This is probably too expensive at 27B.
3. Which base model? The default is Qwen3.8-27B, so results can be compared with the post. A smaller model
   would allow faster iteration.
4. Can one MHA harness plus a super-adapter beat per-harness specialists across multiple harnesses?

## References

- Lee, Nair, Zhang, Lee, Khattab, Finn. *Meta-Harness: End-to-End Optimization of Model Harnesses.*
  arXiv 2603.28052 (2026). `docs/2603.28052v1.pdf`
- Hugging Face. *Introducing harness adapters: adapt your favorite model to your harness to improve
  performance and cost.* `docs/Introducing harness adapters…pdf`
