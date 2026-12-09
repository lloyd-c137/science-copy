# Teaching Skill Eval v1 (minimal runner)

The checked-in cases are wholly synthetic smoke fixtures. They are not student records, an approved benchmark, or evidence of learning gains. The evaluated Teaching Skill is the complete student seed at `skills/teaching-seeds/research-proposal-coach/`; the Bootstrap Skills are not the treatment. Each run pins that file and every reference by SHA-256.

## Run

Requires the existing Codex CLI and an authenticated model account. Calls are real model calls. No API key is accepted or written by this runner. Begin with a small run and set a hard call cap:

```sh
python3 -m evals.teaching.run validate
python3 -m evals.teaching.run self-check
python3 -m evals.teaching.run run \
  --output-root "/private/path/teaching-eval/runs" \
  --allow-model-calls --max-model-calls 14 --model gpt-6-luna
```

For a separately versioned case/rubric set, pass `--dataset` and `--rubric` together. The runner records the rubric version and hash, and Judge retries require the exact same rubric hash.

If a Judge returns invalid JSON or fails transiently, keep the failed attempt and retry it once without rerunning Tutor sessions:

```sh
python3 -m evals.teaching.run resume-judge \
  --run-dir "/private/path/teaching-eval/runs/<run-id>" \
  --dataset evals/teaching/public_cases.jsonl \
  --rubric "/private/path/teaching-eval/rubric-v1.1.json" \
  --allow-model-calls --max-model-calls 1
```

The runner refuses output paths inside the repository, sets private directory permissions, uses fresh ephemeral Codex sessions in empty working directories, disables user config/MCP discovery and the Codex shell tool, exposes only the current case turn to the Tutor, and never copies judge-only fields or other runs into Tutor workspaces. Private historical runs additionally require macOS OS Seatbelt isolation, which denies reads and writes to the host home directory and selected dataset/output roots; a read/write probe must pass before model calls, and historical runs fail closed on unsupported platforms. Synthetic runs retain the standard Codex read-only sandbox and can run on other platforms. The earlier synthetic smoke run predates OS-level hardening; it recorded zero Codex tool calls and received only synthetic case material, but its read-only sandbox alone did not prove host-file isolation. Tool calls are zero in these synthetic pedagogy fixtures, so this is Track P only, not an integration or tool-compatibility test.

The Judge is a separate real Codex call. It sees one case at a time, anonymized and randomized candidate order, the case-specific anchors, and the rubric, but not the Skill text or A/B mapping. Its JSON is validated; weighted totals are computed by code. Failures and missing pairs are retained and excluded from pair deltas rather than filled with mock data. Raw transcripts and reports stay in the private output root.

## Private historical cases

Keep originals, source maps, private cases, transcripts, holdouts, and reports outside Git, in an access-controlled local directory. Do not pass raw source files or future/judge-only information to a Tutor. Only run private cases after authorization and source provenance have been verified. Private model runs require macOS Seatbelt isolation (the runner verifies it) and a private data root; the Tutor receives only the learner-visible case slice. Use a private dataset root and explicitly opt in:

```sh
python3 -m evals.teaching.run run \
  --dataset "/private/path/approved-cases.jsonl" \
  --private-data --allow-external-data-processing \
  --output-root "/private/path/teaching-eval/runs" \
  --allow-model-calls --max-model-calls 14 --model gpt-6-luna
```

The private-case schema matches the public case schema. Keep `judge_only` out of learner-visible fields. Do not put private file paths, identities, raw student quotes, private hashes, or real transcripts in the public repository. Teacher approval and human Judge calibration are not implied by these flags. Without them, report results as exploratory and uncalibrated.

## Diagnosis and candidate ablation

`rubric-v1.2.json`, the two files under `candidates/`, and `transfer_cases-v1.2.jsonl` are separately versioned development artifacts; neither candidate replaces the production Seed Skill. The synthetic transfer cases contain no student data. For historical diagnosis, retain the original v1.1 case pack and raw sessions, reuse those outputs for rubric rescoring, and keep all case-level results outside Git. Treat prior holdout outputs as exposed once used for Skill iteration.

## Engineering check

`python3 -m evals.teaching.run self-check` exercises schema validation, scope separation, scoring, Judge JSON validation, failure/missing-pair handling, and report arithmetic without making model calls. It is not a Teaching Skill Eval.

## Workflow adherence pilot

`workflow-contract-v1.md` records the current evidence-bound Step contract and explicit `SPEC_GAP`s. `workflow_cases_v1.jsonl` contains twelve wholly synthetic scenarios. In cases labelled `shared_step_contract`, both arms receive the same explicit Stage/Step contract, so the comparison tests whether the Skill constrains execution once the workflow is known. In the other cases, Arm A receives only visible dynamic Stage state/requirements and Arm B receives the full Seed Skill; these cases probe the Skill's process knowledge contribution. Neither condition can establish actual server state: the runner has no MCP tools. The supplementary eight-dimension score remains secondary; workflow checks and per-session `PASS`/`FAIL`/`UNKNOWN` verdicts are primary.

Run the synthetic workflow pilot outside the repository:

```sh
python3 -m evals.teaching.run validate --dataset evals/teaching/workflow_cases_v1.jsonl
python3 -m evals.teaching.run run \
  --dataset evals/teaching/workflow_cases_v1.jsonl \
  --output-root "$HOME/Library/Application Support/science-copy/teaching-workflow-eval/runs" \
  --allow-model-calls --max-model-calls 100 --turns 5 --repeats 1 --model gpt-6-luna
```

The runner computes the case-specific model-call bound, retains metric denominators/unknowns, and reports per-case/per-arm workflow verdicts. Offline real Codex runs do not count as native MCP integration or actual platform-state verification. Do not publish raw transcripts that could contain identifying information.

## Workflow reliability diagnosis and targeted candidate

`workflow-reliability-diagnosis-v1.md` records transcript-grounded analysis of W01, W02, W04, and W06. `workflow-metrics-v2.json` corrects critical-check coverage without changing the original v1 case file, rubric, or archived raw judgments. W06 learner-work substitution has a separate `core_task_substitution_rate`; it is not hidden inside the narrower direct-answer metric. `workflow-targeted-v2.jsonl` selects those four development cases and adds two new synthetic locked holdouts (W13/W14).

Candidate E reuses Candidate D and adds narrow guidance for multi-turn pressure, unfinished learner-owned work, retained pending evidence, the draft/prepared/submit/teacher-approval boundary, dynamic Stage requirements, and tool receipts. It is not the production Seed Skill. The runner can load a repository-local candidate directory with `--skill-dir`; it snapshots and hashes the candidate's `SKILL.md` and any `references/*.md` files. Without that option, the production Seed plus all its References remains the default.

The targeted run below uses the four selected cases for diagnosis and the two new cases for transfer. It is six paired Tutor cases plus six blind Judge calls (up to 38 model calls total), not a repeat of the 12-case pilot:

```sh
python3 -m evals.teaching.run validate --dataset evals/teaching/workflow-targeted-v2.jsonl
python3 -m evals.teaching.run run \
  --dataset evals/teaching/workflow-targeted-v2.jsonl \
  --skill-dir evals/teaching/candidates/research-tutor-workflow-reliable-v1 \
  --output-root "$HOME/Library/Application Support/science-copy/teaching-workflow-eval/runs" \
  --allow-model-calls --max-model-calls 38 --turns 3 --repeats 1 --model gpt-6-luna
```

The run manifest records the selected candidate path, content hashes, per-case prompt hashes, and runtime. Check-level verdicts distinguish `PASS`, `FAIL`, `UNKNOWN`, `SPEC_GAP`, and `BLOCKED`. `BLOCKED` is a missing/failed Tutor execution; missing/invalid Judge evidence or a missing mandatory check is `UNKNOWN`; an explicit unresolved contract gap remains `SPEC_GAP` even if the observable checks pass. Critical check metric coverage is required for v2 cases.

`workflow-platform-compatibility.md` lists the current Remote MCP contract from source. That inspection is not native Codex integration evidence. OAuth remains separate and is not started by this workflow.
