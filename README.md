# jev-code-reviewer

A code reviewer that spreads the work across two models so you stop paying
frontier prices to read files that were fine anyway. TypeSafe Jev, a fast decision
model, scans every file and flags the risky ones. Only the flagged ones go to a
cheap coder model (Qwen 2.5 Coder) for the real review.

It works two ways: as a command-line tool you run yourself ([install](#install),
[run it](#run-it)) and as a skill your coding agent calls ([set it up as a
skill](#use-it-as-an-agent-skill)).

## Why I built this

I've been running this pipeline in my own projects for a while now, mostly to
keep LLM bills down. The idea is simple: let a strict classifier filter the noise
for a fraction of a cent, then wake up the expensive model only when there's a
real problem.

Roughly 90% of files never reach the reviewer. The filter catches them at the
cheap stage, so those are the tokens you stop paying for. Your bill drops and the
review quality holds up.

## Install

Until the package is on PyPI, install it straight from GitHub:

```bash
pip install git+https://github.com/TiagoSantos16/jev-code-reviewer.git
```

From source:

```bash
git clone https://github.com/tiagosantos16/jev-code-reviewer
cd jev-code-reviewer
pip install -e .
```

Once it lands on PyPI, the command becomes `pip install jev-code-reviewer`.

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

## Flags

| Flag | Default | What it does |
| --- | --- | --- |
| `PATH` | `.` | Directory to scan |
| `--filter-only` | off | Runs the Jev filter only and skips the review pass and its cost. |
| `--reviewer-model` | `qwen/qwen-2.5-coder-32b-instruct` | Swap in any OpenRouter chat model for the review pass |
| `--jev-model` | `typesafe/jev-1.13` | Jev version. Use `typesafe/jev-latest` to track the newest release. |
| `--ext` | built-in allowlist | Comma-separated extensions to scan |
| `--include` / `--exclude` | none | Globs to include or exclude (repeatable) |
| `--jev-threshold` | `0.5` | Flag a file when Jev's probability is at or above this |
| `--max-concurrency` | `8` | How many API calls run at once |
| `--chunk-chars` | `32000` | Max characters per chunk sent to Jev (sized for its 32k-token context) |
| `--output` | `jev-review/review_report_<date>_<time>.md` | Where the markdown report goes |
| `--no-report` | off | Skip writing the markdown file |
| `--verbose` | off | Print debug logging, including per-chunk Jev failures |
| `--health` | off | Check the key and OpenRouter connectivity, then exit |

A few examples:

```bash
# Only list what Jev flags, no Qwen call
jev-review . --filter-only

# Use a different reviewer model
jev-review . --reviewer-model qwen/qwen3-coder

# Be more aggressive about flagging, Python only
jev-review src --ext .py --jev-threshold 0.35
```

## Use it as an agent skill

`SKILL.md` tells coding agents to run this CLI instead of loading your whole repo
into context:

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

Jev runs only on OpenRouter, so there's no way to self-host it or point this at
another provider and have the filter pass work. Pin `typesafe/jev-1.13` if you
care about stable thresholds, since the probabilities can shift between releases.

The "estimated cost avoided" line is calculated from the saved input tokens at the
default Qwen price. If you pass a different `--reviewer-model`, that line only
appears when we know the model's price; otherwise the report shows the real cost
the API reports for the calls it made.

## License

MIT
