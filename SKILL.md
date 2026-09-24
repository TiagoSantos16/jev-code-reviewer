---
name: jev-code-reviewer
description: Ultra-low-cost, model-routing code review. Run `jev-review .` to filter a repository with the TypeSafe Jev decision model, then deep-review only the flagged files with a cheap coder model. Use when asked to review a repository, codebase, or set of source files.
---

# jev-code-reviewer

Use this CLI before reading source files into your context.

When asked to review this repository, **do not read all files**. Instead:

1. Run the pre-flight health check below, then `jev-review .` in the terminal.
2. Read the generated report in `jev-review/` (a `review_report_<date>_<time>.md`
   file). It lists the flagged files and contains reviews for those that had
   findings or considerations.
3. Only load the **flagged** files into your context for further discussion. The
   unflagged files were classified as low-risk and should stay out of context.

## Why

Reading an entire repository is slow and expensive. This tool routes work:

- **System 1 (Jev)** runs a fast, strictly-typed decision model that assigns
  probabilities to five risk questions per file chunk. Cheap and parallel.
- **System 2 (Qwen 2.5 Coder)** reviews only the flagged chunks.

## Setup and pre-flight check

Install from PyPI:

```bash
pip install jev-code-reviewer
```

Set the key once (validated against OpenRouter before it is stored):

```bash
jev-review auth <your_openrouter_key>
```

Then run the health check before any review:

```bash
jev-review --health
```

If it returns a non-zero exit code, the key is missing or invalid. Do **not**
store keys in the user's repo. Instead, stop and ask the user:

> Your OpenRouter API key is missing or invalid. Please run
> `jev-review auth <your_openrouter_key>` (or set `JEV_REVIEWER_API_KEY`), then
> let me run `jev-review --health` again to confirm.

Once the health check passes with exit code 0, continue.

## Useful flags

- `jev-review . --filter-only` runs Jev only and lists flagged files without a second model.
- `jev-review . --reviewer-model qwen/qwen3-coder` swaps the deep-review model.
- `jev-review . --jev-threshold 0.35` biases toward recall (more files reviewed).
- `jev-review . --no-report` prints terminal output only.
- `jev-review path/to/pkg --ext .py` restricts to one language.
