# Context Map

This repo uses a single bounded context for the game-optimizer tool. **All context artifacts live inside `CONTEXT/`** — nothing context-related sits at the repo root.

## Where things live

All under `CONTEXT/`:

- `CONTEXT/CONTEXT.md` — glossary of domain terms (hardware, software, optimizer concepts)
- `CONTEXT/CONTEXT-MAP.md` — this file
- `CONTEXT/CONTEXT-FORMAT.md` — rules for the glossary
- `CONTEXT/adr/` — Architecture Decision Records (hard-to-reverse choices)
- `CONTEXT/prd/` — Product Requirements Documents
- `CONTEXT/issues/` — Issue breakdowns (tracer-bullet slices)
- `CONTEXT/sessions/` — Per-session logs
- `CONTEXT/handoff/` — Handoff documents

## Conventions

- All session artifacts go under `CONTEXT/`.
- One PRD per feature, named `CONTEXT/prd/<slug>.md`.
- One ADR per decision, numbered `CONTEXT/adr/NNNN-<slug>.md`.
- Handoff docs named `CONTEXT/handoff/<YYYY-MM-DD>__<slug>.md`.
- Session handoffs named `CONTEXT/sessions/<YYYY-MM-DD>__<slug>/handoff.md`.
