# Context Format

`CONTEXT.md` (at repo root) is a **glossary only**. It defines the domain language we use when talking about the tool and the system it manages.

## Rules

- **Glossary, not spec.** Terms and their definitions. Nothing else.
- **No implementation details.** No language choices, file paths, library names, function signatures.
- **No decisions.** Those go in ADRs.
- **No requirements.** Those go in PRDs.
- **Group terms under headings** (Hardware, Power, Games, Tool concepts, etc.).
- **Bold the term, then a short definition.** One or two sentences max.
- **Resolve conflicts inline.** If a term is overloaded or ambiguous, pick the canonical meaning and note it here.
- **Update lazily.** Add a term only when it's resolved in conversation. Don't pre-fill.

## Template

```markdown
# Context — <Repo Name>

One-line description of what this glossary covers.

## <Heading>

- **Term** — Short definition.
- **Other term** — Short definition.
```
