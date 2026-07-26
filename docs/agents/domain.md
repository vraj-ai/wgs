# Domain docs

How engineering skills and agents consume this repository's project context.

## Before exploring or changing code

Read the context that applies to the ticket:

1. `CONTEXT/CONTEXT.md` — canonical domain glossary.
2. `CONTEXT/CONTEXT-MAP.md` — authoritative context layout.
3. `CONTEXT/INDEX.md` — current phase index and status.
4. The relevant file under `CONTEXT/prd/` and `CONTEXT/issues/`.
5. Every relevant decision under `CONTEXT/adr/`.
6. The newest relevant document under `CONTEXT/handoff/`.

For diagnosis-first phase-2 work, the minimum set is:

- `CONTEXT/prd/0002-diagnosis-first-completion.md`
- `CONTEXT/issues/0002-diagnosis-first-slices.md`
- `CONTEXT/adr/0006-diagnosis-first-with-safe-fix-auto-apply.md`
- `CONTEXT/handoff/2026-06-26__slices-12-13.md`

If a referenced file does not exist, proceed with the available authoritative context rather than inventing a replacement.

## File structure

This is a single bounded context whose artifacts intentionally live under `CONTEXT/`:

```text
CONTEXT/
├── CONTEXT.md
├── CONTEXT-MAP.md
├── INDEX.md
├── adr/
├── prd/
├── issues/
├── sessions/
└── handoff/
```

Do not move or duplicate these files into root-level `CONTEXT.md` or `docs/adr/`; this repository's layout is an explicit project convention.

## Vocabulary and decisions

Use glossary terms exactly in code, tests, tickets, commits, and user-facing output. If a required concept is absent, either reconsider the new term or record the domain gap before standardizing it.

If proposed work conflicts with an ADR, surface the conflict explicitly. Do not silently override a recorded decision.

## Tracker relationship

Project context explains the product, invariants, slice design, and historical decisions. Linear owns live workflow state. Keep stable requirements in `CONTEXT/`; keep assignment, status, evidence, and closure in Linear. Record a compact `WIN-###` mapping beside existing historical GitHub issue mappings, but do not copy full tracker conversations into the repository.