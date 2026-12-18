---
name: jev-code-reviewer
description: Low-cost, model-routing code review. Run `jev-review` to filter a repository with the Jev decision model, then deep-review only the flagged files with a cheap coder model. Use when asked to review a repository, a branch, uncommitted changes, or a set of source files.
---

# jev-code-reviewer

Use this CLI before reading source files into your context.

When asked to review code, **do not read all files**. Instead:

1. Run the pre-flight check below.
2. Pick the scope:
   - whole repository: `jev-review .`
   - current branch or uncommitted work: `jev-review . --since main` (use the
     repository's base branch)
3. Read the generated report in `jev-review/` (a `review_report_<date>_<time>.md`
   file). It lists the flagged files and has reviews for those with findings or
   considerations.
4. Only load the **flagged** files into your context for further discussion. The
   unflagged files were classified as low-risk and should stay out of context.

## Why

Reading an entire repository is slow and expensive. This tool routes work:

- **Jev** is a fast decision model that scores five risk questions per file
  chunk. Cheap and parallel.
- **A coder model** (Qwen 2.5 Coder by default) reviews only the flagged chunks.

## Pre-flight check

If `jev-review` is not installed, install it:

```bash
pip install jev-code-reviewer
```

Then check that it can reach its models:

```bash
jev-review --health
```

Exit code 0 means you can continue. Otherwise:

- If Ollama is installed (`ollama --version` works), use offline mode: add
  `--local` to every command.
  The first run downloads the models, so tell the user it can take a while.
- If not, stop and ask the user. Do **not** store keys in the user's repo:

> Your OpenRouter API key is missing or invalid. Please run
> `jev-review auth <your_openrouter_key>` (or set `JEV_REVIEWER_API_KEY`), then
> let me run `jev-review --health` again to confirm. Or install Ollama
> (https://ollama.com) to review offline for free.

## Useful flags

- `--filter-only` runs Jev only and lists flagged files without a second model.
- `--local` runs both passes offline; `--local-jev` runs only the filter offline.
- `--since main` reviews only what changed against a branch.
- `--reviewer-model qwen/qwen3-coder` swaps the deep-review model.
- `--jev-threshold 0.35` biases toward recall (more files reviewed).
- `--no-report` prints terminal output only.
- `--ext .py` restricts the scan to one language.
