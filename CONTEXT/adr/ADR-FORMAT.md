# ADR Format

Short, single-decision records. One file per ADR.

## Template

```markdown
# ADR NNNN: <Title>

- **Status**: Proposed | Accepted | Superseded by ADR NNNN
- **Date**: YYYY-MM-DD
- **Tags**: <comma-separated, e.g. language, ui, storage>

## Context

Why is this decision being made now? What problem are we solving?

## Decision

What we decided. One sentence, then a short paragraph.

## Alternatives considered

List the real alternatives and why they were rejected. Don't list trivial strawmen.

## Consequences

- Positive: ...
- Negative: ...
- Neutral: ...
```

## When to write an ADR

Only when all three are true:

1. **Hard to reverse** — changing your mind later costs meaningful time.
2. **Surprising without context** — a future reader will ask "why?"
3. **A real trade-off** — genuine alternatives existed and we picked one for specific reasons.

If any is missing, skip the ADR.
