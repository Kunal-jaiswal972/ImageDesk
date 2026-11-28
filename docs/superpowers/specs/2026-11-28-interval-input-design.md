# Interval input design

## Intent

Make the wallpaper rotation interval easier to edit predictably: scrolling over the field must not change its value, and the field itself should contain only the numeric value.

## Goals and constraints

- Keep the current `QSpinBox`, its range, typing, and arrow buttons.
- Ignore mouse-wheel changes on this interval field.
- Show “minutes” outside the editable field.
- Keep the change local to the wallpaper rotation settings UI.

## Approaches

- Keep the spin box, disable its wheel-driven value changes, and place a separate “minutes” label beside it. This preserves current editing and accessibility behavior with a small change. **Chosen.**
- Replace it with a custom numeric input and separate buttons. This gives full event control but adds unnecessary widget code and risks changing existing editing behavior.

## Implementation calls

Use a small spin-box subclass or equivalent local wheel-event handling so wheel input is ignored without disabling typing or arrow buttons. Remove the spin box suffix and add a sibling label for the unit. Keep the existing value range and persistence logic unchanged.

## Success criteria

The field displays only the number; “minutes” appears alongside it; scrolling over the field leaves the value unchanged; typing and the spin buttons continue to edit it.
