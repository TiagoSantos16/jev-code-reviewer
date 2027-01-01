# jev-code-reviewer

[![CI](https://github.com/TiagoSantos16/jev-code-reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/TiagoSantos16/jev-code-reviewer/actions/workflows/ci.yml)

A code reviewer that spreads the work across two models so you stop paying
frontier prices to read files that were fine anyway. TypeSafe Jev, a fast decision
model, scans every file and flags the risky ones. Only the flagged ones go to a
cheap coder model (Qwen 2.5 Coder) for the real review.

It runs in the cloud through OpenRouter for a fraction of a cent, or fully
offline on your machine for free.

## Quick start

With an [OpenRouter](https://openrouter.ai) key:

```bash
pip install jev-code-reviewer
jev-review auth sk-or-...
jev-review .
```

Offline, with [Ollama](https://ollama.com) installed and running:

```bash
pip install jev-code-reviewer
jev-review . --local
```

The first offline run pulls the model into Ollama (about 5 GB). After that it
just runs.

It also comes as:

| Form | Setup |
| --- | --- |
| Claude Code plugin | `/plugin marketplace add TiagoSantos16/jev-code-reviewer`, then `/plugin install jev-code-reviewer@jev-code-reviewer` |
| Skill for Cursor, Copilot, Codex and others | `npx skills add tiagosantos16/jev-code-reviewer` |
| GitHub Action | [a short workflow file](#use-it-in-github-actions) |

## Why I built this

I've been running this pipeline in my own projects for a while now, mostly to
keep LLM bills down. The idea is simple: let a strict classifier filter the noise
for a fraction of a cent, then wake up the expensive model only when there's a
real problem.

On ordinary code most files never reach the reviewer. In requests and flask, Jev
passed 6 of 43 files on, so about 86% were filtered out at the cheap stage, and
those are the tokens you stop paying for. Reviewing all four repos from the
[benchmark](#benchmark) cost $0.07 in total.

## Install

```bash
pip install jev-code-reviewer
```

If pip fails with an SSL error (some antivirus tools intercept HTTPS), upgrade
it first with `python -m pip install --upgrade pip`.

From source:

```bash
git clone https://github.com/tiagosantos16/jev-code-reviewer
cd jev-code-reviewer
pip install -e .
```

## Set up the key

Both models go through OpenRouter, so one key covers everything. Store it once
with the auth command. It is validated against OpenRouter first, so a typo or a
dead key is never saved:

```bash
jev-review auth sk-or-...
```

The key lives outside your repo, in a tool-specific config directory:

- Windows: `%APPDATA%/jev-reviewer/config.json`
- Unix/macOS: `~/.config/jev-reviewer/config.json` (or `$XDG_CONFIG_HOME`)

To replace the key, run `auth` again with a new one. To remove it:

```bash
jev-review auth --clear
```

When a command runs, the key is resolved in this order, stopping at the first hit:

1. The global config file written by `auth`.
2. The `JEV_REVIEWER_API_KEY` environment variable.
3. A local `.env` file, via `python-dotenv`, for per-project overrides. The tool
   reads an existing `.env` but never creates one.

Verify everything before a real run:

```bash
jev-review --health
```

This checks that a key is present and that OpenRouter accepts it. Exit code is 0
when things look good, 2 when they don't.

## Run it

```bash
jev-review .
```

The summary shows how many files were scanned, how many Jev flagged, roughly how
many tokens you saved, what Jev cost, what the review cost, and the Qwen review
for flagged files that had findings or considerations (clean chunks are omitted).
Jev finishes first and prints its timing, then the review pass runs. Everything
lands in `jev-review/review_report_<date>_<time>.md`.

## Benchmark

Default settings, Jev plus `qwen/qwen-2.5-coder-32b-instruct`, on four public repos:

| Repo | Files scanned | Sent to review | Time | Cost |
| --- | --- | --- | --- | --- |
| [requests](https://github.com/psf/requests) (`src`) | 19 | 4 | 22s | $0.028 |
| [flask](https://github.com/pallets/flask) (`src/flask`) | 24 | 2 | 12s | $0.016 |
| [dvpwa](https://github.com/anxolerd/dvpwa), vulnerable on purpose | 37 | 19 | 28s | $0.019 |
| [Vulnerable-Flask-App](https://github.com/we45/Vulnerable-Flask-App) | 10 | 6 | 21s | $0.008 |

In the two libraries 37 of 43 files stopped at Jev. The vulnerable apps are full
of holes on purpose, so much more of them went through. There the review caught
8 of dvpwa's 9 vulnerable files and 7 of the 11 known issues in
Vulnerable-Flask-App, including the SQL injection, MD5 passwords, hardcoded keys,
the unsafe `yaml.load` and the XXE. Expect a fair number of smaller notes around
the real findings too.

## Run it offline

Both passes can run on your machine through [Ollama](https://ollama.com), with
no key and no bill. Jev itself is cloud only, so offline both passes use
`qwen2.5-coder:7b`. As the filter it lists the concrete risks it sees in each
file, quoting the code, and only files with at least one go on to the full
review. I tried the 3b first, since it's faster, but it either let everything
through or flagged everything.

Install Ollama, then:

```bash
pip install jev-code-reviewer
jev-review . --local
```

That's it. The first run pulls the model into Ollama (about 5 GB), so give it
a few minutes. Without a GPU, Ollama runs on the CPU, just slower.

### How well it does offline

I ran it on four public repos on my laptop (16 GB of RAM, an RTX 4050 with 6 GB):

| Repo | Files scanned | Sent to review | Time |
| --- | --- | --- | --- |
| [requests](https://github.com/psf/requests) (`src`) | 19 | 0 | about 7 min |
| [flask](https://github.com/pallets/flask) (`src/flask`) | 24 | 1 | about 11 min |
| [dvpwa](https://github.com/anxolerd/dvpwa), vulnerable on purpose | 37 | 9 | about 8 min |
| [Vulnerable-Flask-App](https://github.com/we45/Vulnerable-Flask-App) | 10 | 3 | about 10 min |

About 86% of the files never reached the review pass. In dvpwa it found real
problems in 7 of the 9 vulnerable files. In Vulnerable-Flask-App it got 4 of the
11 known issues (SQL injection, MD5 passwords, an unsafe `yaml.load` and a
template injection) and missed the hardcoded keys, the XXE and the broken access
checks. Across all four repos, 16 of its 27 findings were worth reading, and 22
pointed at the right line, give or take one.

I tuned the prompts on files from those two vulnerable apps, so expect it to do a
bit worse on your code, and the numbers move a little between runs. Offline mode
is a quick first pass, not a security audit.

`--local-jev` runs only the filter locally and still sends flagged chunks to
OpenRouter. That keeps the review quality of a bigger model while the filter,
which reads every file, costs nothing.

Different ports or models? Set `JEV_DECISIONS_URL`, `JEV_MODEL`, `REVIEWER_URL`
or `REVIEWER_MODEL`. Any OpenAI-compatible server works for both passes
(llama.cpp, LM Studio, vLLM).

## Flags

| Flag | Default | What it does |
| --- | --- | --- |
| `PATH` | `.` | Directory to scan |
| `--filter-only` | off | Runs the Jev filter only and skips the review pass and its cost. |
| `--reviewer-model` | `qwen/qwen-2.5-coder-32b-instruct` (`qwen2.5-coder:7b` offline) | Swap in any OpenRouter chat model for the review pass |
| `--local` | off | Run both passes through Ollama, no key needed |
| `--local-jev` | off | Run only the Jev filter locally |
| `--jev-model` | `typesafe/jev-1.13` (`qwen2.5-coder:7b` offline) | Jev version. Use `typesafe/jev-latest` to track the newest release. |
| `--since` | none | Only scan files changed since a git ref, including uncommitted and new files |
| `--ext` | built-in allowlist | Comma-separated extensions to scan |
| `--include` / `--exclude` | none | Globs to include or exclude (repeatable) |
| `--jev-threshold` | `0.5` | Flag a file when Jev's probability is at or above this |
| `--max-concurrency` | `8` | How many API calls run at once |
| `--chunk-chars` | `32000` (`8000` offline) | Max characters per chunk sent to Jev (sized for its 32k-token context; Ollama keeps 4k by default) |
| `--output` | `jev-review/review_report_<date>_<time>.md` | Where the markdown report goes |
| `--no-report` | off | Skip writing the markdown file |
| `--fail-on-findings` | off | Exit with code 1 when the review reports anything |
| `--sarif` | none | Also write the findings as a SARIF file, for GitHub code scanning or your editor |
| `--verbose` | off | Print debug logging, including per-chunk Jev failures |
| `--health` | off | Check the key and that the model servers are reachable, then exit |

A few examples:

```bash
# Only list what Jev flags, no Qwen call
jev-review . --filter-only

# Use a different reviewer model
jev-review . --reviewer-model qwen/qwen3-coder

# Review only what changed on this branch
jev-review . --since main

# Be more aggressive about flagging, Python only
jev-review src --ext .py --jev-threshold 0.35
```

## Use it in GitHub Actions

Add your OpenRouter key as a repository secret named `OPENROUTER_API_KEY`, then
create `.github/workflows/jev-review.yml`:

```yaml
name: jev-review

on: pull_request

permissions:
  contents: read
  pull-requests: write
  security-events: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: TiagoSantos16/jev-code-reviewer@v1
        with:
          openrouter-key: ${{ secrets.OPENROUTER_API_KEY }}
```

Only the files the pull request changes are scanned. The report goes to the job
summary and to a pull request comment, which is updated on each push instead of
stacking up. Set `comment: false` to skip the comment, or `fail-on-findings: true`
to block the merge when the review finds something. `reviewer-model`,
`jev-threshold`, `path` and `base` work like the CLI flags.

Each finding is also uploaded to code scanning, so it shows up right on the
changed line in the pull request and stays in the Security tab. That needs the
`security-events: write` permission above, and on private repos GitHub only
allows it with Advanced Security. Without it the upload is skipped and
everything else still runs. Set `code-scanning: false` to turn it off.

The CLI has the same switch for other CI systems: `--fail-on-findings` exits with
code 1 when the review reports anything.

## Use it as an agent skill

The skill in `skills/jev-code-reviewer/SKILL.md` tells coding agents to run this
CLI instead of loading your whole repo into context.

In Claude Code, install it as a plugin:

```
/plugin marketplace add TiagoSantos16/jev-code-reviewer
/plugin install jev-code-reviewer@jev-code-reviewer
```

For Cursor, Copilot, Codex and other agents that read `SKILL.md`:

```bash
npx skills add tiagosantos16/jev-code-reviewer
```

## How it works

1. It walks the repo, reads code files, respects `.gitignore`, and skips junk like
   `node_modules`, virtualenvs, build folders, binaries, lockfiles, and minified
   files. Large files are split into line-aligned chunks that always stay under
   the Jev input limit, so nothing is dropped or truncated.
2. Each file chunk goes to Jev through OpenRouter's Decisions API as five typed
   questions: one overall, plus security, performance, robustness, and
   architecture. Jev returns probabilities, not text.
3. Chunks whose `needs_review` probability crosses the threshold go to Qwen for a
   real review. Everything else stays out of context. A flag is only a hint that a
   chunk is worth a look, not a verdict: the reviewer reports confirmed findings
   or specific considerations to verify, and chunks with nothing to add are left
   out of the output entirely. If Jev cannot classify a chunk, that chunk is
   escalated to the reviewer rather than skipped, so the review never silently
   misses code.
4. You get a colored terminal summary and a markdown report.

## Caveats

Jev runs only on OpenRouter, so there's no way to self-host it. Offline mode
swaps in a local model instead, which is slower and misses more. Pin
`typesafe/jev-1.13` if you care about stable thresholds, since the probabilities
can shift between releases.

The "estimated cost avoided" line is calculated from the saved input tokens at the
default Qwen price. If you pass a different `--reviewer-model`, that line only
appears when we know the model's price; otherwise the report shows the real cost
the API reports for the calls it made.

## License

MIT
