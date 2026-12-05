# T3 Code model routing

Use these project defaults for vskills and pstack. T3 sets the reasoning level separately from the model ID.

| Work | T3 provider | Model ID | T3 option |
| --- | --- | --- | --- |
| Coordination, architecture synthesis, difficult implementation and final integration | Codex | `gpt-6.2-astra` | `reasoningEffort=xhigh` |
| Implementation, bug fixes, refactors, performance and benchmarks | Devin | `swe-2-1-medium` (SWE-2.1) | `thought_level=high` for contained work or `xhigh` for complex fixes |
| Design review, independent verdicts, explanations and writing | Claude | `claude-opus-5-5` | `effort=medium` for prose or `high` for design and review |
| Code exploration, history, tooling checks and independent bounded investigations | OpenCode Go via OpenCode | `opencode-go/deepseek-v4.1-flash` | `variant=high` |

For pstack, route `how explorer`, `why investigators` and `reflect tooling` to DeepSeek. Route explainers, synthesizers and judgment to Claude or the coordinating Codex agent. Use Devin for swarm implementation. For architect, arena and interrogate panels, choose independent contexts from the listed models. Record the actual provider, model and effort when requesting a review. Check T3 capabilities before dispatching and report an unavailable route to the user.
