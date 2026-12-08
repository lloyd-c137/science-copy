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
