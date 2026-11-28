# Interval Input Implementation Plan

> **For agentic workers:** Native implementation in this session.

**Goal:** Prevent wheel scrolling from changing the wallpaper interval and keep the input text numeric only.

**Architecture:** Keep the existing `QSpinBox` range and behavior for typing and arrow buttons. Ignore wheel events through a small interval-specific subclass, remove the suffix, and add a separate “minutes” label beside the field.

**Tech Stack:** Python, PySide6.

**Spec:** `docs/superpowers/specs/2026-11-28-interval-input-design.md`

## Global Constraints

- Keep the existing interval range, persistence, and apply/cancel behavior unchanged.
- Limit implementation to the wallpaper rotation settings UI.

## Review Focus

- Wheel input over the field does not change its value.
- Typing and the spin buttons still change the value.
- The field displays only the number, with “minutes” beside it.

---

### Task 1: Update the wallpaper interval control

**Files:**
- Modify: `imagedesk/ui/pages/wallpaper_page.py`

**Interfaces:**
- Consumes: Existing scheduler constants `MIN_INTERVAL_MINUTES` and `MAX_INTERVAL_MINUTES`.
- Produces: An interval-specific spin box that ignores wheel input, plus a separate unit label.

- [ ] Add a small `QSpinBox` subclass whose `wheelEvent` ignores the event.
- [ ] Use that class for `interval_spin`, retain its current range and accessible name, and remove its suffix.
- [ ] Place a “minutes” label beside the spin box in the existing rotation settings grid.
- [ ] Review the diff to confirm no persistence, range, or apply/cancel logic changed.
