# 0003: Depth toggle and weight slider

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 7 visualizer and filters

## Decision

The depth toggle acts as a set of presets for the weight slider:

- Level 1: Direct sets the slider to 0.75.
- Level 1 + 2: Broad sets it to 0.40.
- Dragging the slider to any other value switches the toggle to Custom.

The slider defaults to 0.75. Edge styling stays tied to the fixed 0.75 boundary regardless of slider position; the slider only controls visibility.

## Rationale

- The original spec's two defaults conflicted (toggle at 0.75, slider at 0.70), leaving it unclear which filter wins.
- One filter with shortcuts removes the conflict, keeps the first load direct-only, and defines the spec's otherwise undefined Custom option.

## Alternatives considered

- Two independent filters where the stricter wins (the slider does nothing by default)
- The slider overrides the toggle (the default view shows Level 2 edges)
