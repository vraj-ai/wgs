# ADR 0006: Diagnosis-first, with auto-apply limited to the safe-fix set

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: ux, scope, diagnosis, apply, safety

## Context

PRD 0001 framed `wgo apply` as the headline feature and `wgo diagnose` as a supporting act, with rich per-game profiles authored up front and applied wholesale. In practice slices 1–11 shipped, but a profile is created empty (`nvidia_settings={}`, `frame_cap=None`, `power_plan=None`), so `apply` had nothing meaningful to apply, and `apply_optimizations()` was never extended past the power plan.

When grilled on where apply's settings should come from, the user reframed the tool: it is **not an everyday automation tool** — it is a **diagnostic aid** run occasionally to figure out *why* a game feels wrong (fps drops, stutter, wasted power/heat, GPU barely used) and then help fix it. Nobody wants to hand-author optimization profiles. The fix step should auto-apply only the changes that are low-risk and fully reversible, and merely advise on the rest.

## Decision

**Diagnosis is the product; applying fixes is the optional follow-through, and auto-apply is limited to the safe-fix set.** A diagnosis is entered via a user **symptom** (fps-low / stutter / wasted-power / gpu-underused), runs against a **live sample** taken while the game is running, and produces findings plus a saved **diagnosis report**. Findings split into **safe fixes** — power plan, RTSS frame cap, NVIDIA DRS settings (Power Management Mode, VSync, Max Frame Rate), and per-app GPU preference (DRS + `HKCU` registry) — which the tool may apply itself behind a confirm prompt and a before-snapshot for `wgo revert`; and **risky fixes** — CPU undervolt, fan cleaning/repaste, closing a background process, editing in-game settings — which the tool only advises on with a WHY and manual steps. Per-game targets that feed apply come from the diagnosis recommendations, not from hand-authored profiles.

## Alternatives considered

- **Keep apply as the headline (PRD 0001 as written)** — Would require a profile-authoring UX (`wgo set`, presets) so apply has settings to apply. Rejected: the user explicitly does not want to author profiles and does not run the tool daily; automation-first contradicts how they'll actually use it.
- **Recommend-only (never mutate)** — Simplest and zero blast radius. Rejected: the user wants the tool to *do* the easy, safe fixes, not just narrate them. Power-plan and frame-cap changes are trivially reversible and tedious to do by hand.
- **Auto-apply everything possible (incl. in-game config edits)** — Maximal "fix it for me." Rejected: largest blast radius, in-game config formats are fragile (Fortnite cloud-sync reverts, Hollow Knight binary PlayerPrefs, Forza binary blob), and a revert gap there could corrupt game settings. Out of proportion for an occasional diagnostic tool.

## Consequences

- Positive: The "empty profile" problem disappears — apply consumes diagnosis output instead of pre-authored config. Blast radius is bounded to four reversible setting types, all snapshotted. Read-only diagnosis stays UAC-free, so the user can run it freely. Matches the user's actual usage ("not everyday, just help me figure out my performance issues").
- Negative: The diagnosis engine becomes the critical path and must grow beyond CPU/thermal/power/background to cover wrong-GPU and VSync, plus symptom-tailored ranking. In-game config tweaks (`framecap.ingame`) are deferred indefinitely.
- Neutral: Supersedes the *emphasis* of PRD 0001 (apply-centric) without contradicting its module breakdown; PRD 0002 captures the diagnosis-first scope. ADR 0005's per-subcommand elevation model still holds — diagnosis is read-only, apply elevates once.
