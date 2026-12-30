# Agent Skills

Public source for agent skills authored and maintained by [Will Hampson](https://github.com/Whamp).

Each skill is an independent directory containing a `SKILL.md` manifest and any references, scripts, or assets it needs. The category directories organize discovery; they do not create runtime dependencies between skills.

## Install

List the available skills:

```bash
npx skills add Whamp/skills --full-depth --list
```

Install one skill:

```bash
npx skills add Whamp/skills --full-depth --skill testing
```

Use `--global` for a user-level installation or the installer's `--agent` option to select specific harnesses.

## Skills

### Engineering

- [`assess-new-tech`](engineering/assess-new-tech/) — user-only assessment of a new technology through a proof-of-concept draft PR, six graded criteria, and a recommendation.
- [`ban-type-assertions`](engineering/ban-type-assertions/) — bans TypeScript assertions with oxlint and replaces them safely.
- [`create-project-bot`](engineering/create-project-bot/) — user-only creation or registration of project-local bots with durable `.bot/` state and verified startup.
- [`docs-to-types`](engineering/docs-to-types/) — converts approved domain decisions into typed architecture before business behavior is implemented.
- [`engineering-rigor`](engineering/engineering-rigor/) — calibrates tests, benchmarks, stand-ins, and reproductions on hard engineering work, so each reported claim rests on a check that was seen to fail.
- [`explain-diff-html`](engineering/explain-diff-html/) — creates interactive HTML explainers for code changes.
- [`fuzzing`](engineering/fuzzing/) — designs and operates coverage-guided fuzzing campaigns for Rust, C/C++, and Go.
- [`herdr`](engineering/herdr/) — operates persistent sidecar agents and observable terminal work through Herdr.
- [`model-routing`](engineering/model-routing/) — applies caller-configured model choices with permission, capacity, and review-independence safeguards.
- [`nvidia-cuda-performance`](engineering/nvidia-cuda-performance/) — applies gated CUDA performance engineering with RTX 3090/SM86, LLM inference, and intra-host multi-GPU branches.
- [`omarchy-free-disk-space`](engineering/omarchy-free-disk-space/) — safely reclaims disk space on Omarchy and Arch Linux.
- [`perform-like-jeff-and-sanjay`](engineering/perform-like-jeff-and-sanjay/) — user-only performance engineering within a single binary, with evidence required for each proposed change.
- [`pr-description`](engineering/pr-description/) — writes short human-facing PR openers with model-attributed details-summary bodies.
- [`property-based-testing`](engineering/property-based-testing/) — designs, reviews, and operates counterexample-searching tests for broad domains, independent oracles, stateful APIs, and concurrent schedules.
- [`repo-cleanup`](engineering/repo-cleanup/) — audits and safely removes obsolete worktrees, temporary artifacts, and inactive development databases.
- [`simplify-pass`](engineering/simplify-pass/) — user-only review of all your work on a task to simplify it, share code, remove dead code and leftovers, and redo shortcuts properly.
- [`slop-audit`](engineering/slop-audit/) — user-only audit of unnecessary code and tests with independent review and no edits.
- [`testing`](engineering/testing/) — selects discriminating test evidence and routes browser, boundary, language, property, fuzzing, and maintenance branches.
- [`verify-end-to-end`](engineering/verify-end-to-end/) — user-only end-to-end proof that a change works as a user meets it, with committed tooling to start, drive, and stop the system.

### Productivity

- [`ambition`](productivity/ambition/) — user-only rewrite of a task, plan request, or subagent brief into a more ambitious, grounded version.
- [`bro`](productivity/bro/) — restates the previous response in plain, concise language for a cold reader.
- [`build-a-view`](productivity/build-a-view/) — user-only build of a view package from a question and conflicting sources: quoted claims, scored forecasts, and a checker that proves the package.
- [`clear-writing`](productivity/clear-writing/) — writes and revises durable human-facing prose with plain force.
- [`essay-editor`](productivity/essay-editor/) — coaches a writer through an essay they write themselves, with the model as thought partner and fresh-reader editor.
- [`distilling-skills`](productivity/distilling-skills/) — finds, evaluates, and combines related skills into a concentrated replacement.
- [`first-principles`](productivity/first-principles/) — separates facts, assumptions, constraints, analogies, and unknowns before rebuilding an approach.
- [`maintain-a-view`](productivity/maintain-a-view/) — user-only pass that keeps a view package true as evidence arrives, ending unchanged, updated, or blocked.
- [`paper-to-video`](productivity/paper-to-video/) — turns a research paper into a concise 3Blue1Brown-style animated explainer video with synchronized voiceover, visual math, and verified data plots.
- [`read-x-post`](productivity/read-x-post/) — reads public X/Twitter posts through unauthenticated providers and returns normalized JSON.
- [`remind-me`](productivity/remind-me/) — user-only recap of the goal, completion state, and unresolved questions.
- [`word-web`](productivity/word-web/) — downloads and reviews shared Microsoft Word documents, with verified browser and comment workflows.

### Personal

- [`agent-vault-secret`](personal/agent-vault-secret/) — adds, updates, or rotates an Agent Vault secret while the human supplies the value, so it never enters an agent's context.

## Source and installation model

This repository is the canonical source. Agent directories such as `~/.agents/skills/` are consumer-managed installation surfaces. Changes should be reviewed and merged here before consumers update through their installer; hand-editing an installed copy creates an untracked fork.

The repository contains public invocation defaults. Consumers may apply machine-specific invocation overlays without changing the canonical skill.

## Contributing

Before publishing a skill, confirm it is Will-authored or materially transformed rather than a substantially verbatim third-party copy, preserve any notices required for redistribution, remove private infrastructure and personal paths, and keep every required file inside the skill directory. Repository maintenance rules live in [`AGENTS.md`](AGENTS.md).

Run the full repository check before opening a pull request:

```bash
make validate
```

The check runs validator tests, audits manifests and local reference links, lints Markdown, and verifies that the standard skills installer discovers the collection.

## Evaluations

- [Write-discoverable-code](evals/write-discoverable-code/README.md) compares code discovery in original and skill-rewritten repositories, with fixed search replay and fresh-reader correctness checks.

## License

MIT unless a skill includes its own license or states different terms in its frontmatter.
