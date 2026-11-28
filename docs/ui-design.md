# ImageDesk four-page UI design

## Intent and direction

ImageDesk is a native desktop utility for batch image conversion and wallpaper rotation. The UI should make those two jobs easy to scan and operate while leaving settings and history quiet and predictable. Keep the established dark palette and four-tab model; refine hierarchy and component consistency without turning the app into a web dashboard.

### Directions considered

1. **Quiet dark utility (selected):** retain the current dark surfaces and labeled tabs, improve spacing and contrast, make folder selection and progress consistent, and use the image itself as the Wallpaper page's main visual. This is the smallest change and best preserves the app's recognizable identity.
2. **Image-led workspace:** give the wallpaper preview a large permanent canvas and place rotation controls beside it. This gives imagery more presence but consumes space on the narrower windows the app currently supports and visually overweights wallpaper management.
3. **Compact inspector:** compress settings and status into dense rows, with a narrow navigation rail and a single changing work surface. This is efficient for experts but replaces familiar tab navigation and makes the utility feel like a generic control dashboard.

The first direction is selected because the primary work is operational, the current four-tab structure is clear, and the brief asks for refinement rather than a new identity.

## Design system

- **Palette:** window `#171A20`; inset/control surface `#14171C`; section surface `#1E222A`; border `#303641`; primary text `#E6E9EF`; secondary text `#AEB6C4`; blue action/progress accent `#6B9FE8`; success `#53B77A`; warning `#E5AE59`; error `#E27676`.
- **Typography:** native system UI font, with Qt's platform fallback. Use 22–24 px for the app title, 15–16 px for section titles, 13–14 px for body/control text, and 12 px for secondary descriptions. Avoid shipping font dependencies.
- **Spacing:** an 8 px base rhythm: 8 px within compact controls, 12 px between related controls, 16 px within sections, and 20–24 px between major page groups. Keep page content left aligned.
- **Shape and sizing:** 5–7 px control radius, 8 px section radius, approximately 34 px standard control height, and 40 px primary actions. Use fine borders instead of shadows or decorative gradients.
- **Interaction:** selected tab, hover, disabled, keyboard focus, and validation states remain distinguishable. Keep text labels beside action icons. Do not rely on color without text or a symbol.

## Page layouts

### Converter

```text
ImageDesk                         Batch image conversion and wallpaper rotation
[Converter] [Wallpaper] [Settings] [Activity]

Input and output
Source folder      [path...................................] [Browse]
Output folder      [path...................................] [Browse]

Conversion options
Transparency background [#000000] [Choose]     JPEG quality [98 / 100]
Animated images use their first frame. Images keep their original size.

Progress
[Convert images] [Cancel]  [ ] Start wallpaper rotation after a successful conversion
Discovered 0       Completed 0       Failed 0
[progress.....................................................]
Current file: —
Ready

Ready                                               [Open output folder]
```

Use full-width folder rows and a responsive options form so a narrower window wraps fields instead of creating horizontal scrolling. Keep progress and result feedback next to the action that started the conversion.

### Wallpaper

- Source section: linked-to-output checkbox, then one full-width `FolderPicker`.
- Rotation section: interval and start mode first; Start/Pause/Resume/Stop grouped as the four state actions. Change wallpaper now sits with the current preview as a separate secondary action.
- Current wallpaper section: a bounded preview beside the filename, rotation state, and next-change countdown. The preview preserves aspect ratio and shows a calm text placeholder when absent or unreadable.

### Settings

- Two clearly titled sections: Application behavior and ImageMagick.
- Keep tray preference and its explanation together.
- Place executable selection, verification state, and installation guide together. The busy state, available state, and missing/unverified state use the same status layout.

### Activity

- Keep the three useful histories—conversion sessions, wallpaper changes, and recent errors—separate and labeled.
- Align Refresh with the page introduction. Add a plain-language empty message when there are no records; retain diagnostics and log paths below the history.
- Preserve timestamps and selectable paths. Long text should wrap or remain selectable without forcing horizontal page overflow.

## Shared components

| Component | Responsibility and API | States and behavior |
| --- | --- | --- |
| `FolderPicker` | Label, editable path, Browse button; emits browse request and path changes; exposes the existing line edit to the coordinator. The parent supplies dialog title and handles saving. | Empty is neutral. Source and wallpaper folders must already exist; a non-empty missing path shows inline feedback. The output folder may be created on demand, but an existing file is invalid. Disabling the control disables both edit and browse. |
| `SectionCard` | Titled `QWidget` with optional description and a content layout; no app-service knowledge. | Consistent heading, spacing, border, and surface across pages. |
| `SettingRow` | Title, optional description, and a caller-provided native Qt control. | Stable label/control alignment; supports longer descriptions and narrow layouts. |
| `ProgressPanel` | Progress bar, status text, current file, discovered/completed/failed counts; update methods map the existing worker signals into presentation. | Ready, scanning, converting, cancelling, cancelled, success, and error. Counts and filenames stay textual. |
| `StatusIndicator` | Text and a small state marker; caller sets a known state and label. | Running, paused, stopped, success, warning/error. Text and icon communicate state when color is unavailable. |
| `ImagePreview` | Accessible image viewport; accepts a path and a placeholder; emits load completion only for the latest request. | Loading, valid image, missing/unreadable image. Decode to a bounded size away from the UI thread; paint the `QImage`/`QPixmap` on the GUI thread. |

Keep native `QPushButton` styling and standard Qt dialogs. A custom `ActionButton`, `ConfirmationDialog`, or shared `EmptyState` class would add abstraction without enough repeated behavior; a single Activity empty message can remain local to that page.

## Proposed UI structure

```text
imagedesk/ui/
  main_window/
    window.py                    # application shell and page composition
    settings.py                  # settings and ImageMagick controls
    conversion/
      setup.py                    # validate inputs and start scans
      scan.py                     # handle scan completion and conflicts
      results.py                  # conversion progress and results
    wallpaper.py                 # wallpaper rotation coordination
    activity.py                  # activity persistence and display
    lifecycle.py                 # tray and shutdown coordination
  pages/
    converter_page.py            # converter presentation and control references
    wallpaper_page.py            # wallpaper presentation and control references
    settings_page.py             # settings presentation and control references
    activity_page.py             # activity presentation and lists
  components/
    folder_picker.py
    section_card.py
    setting_row.py
    progress_panel.py
    status_indicator.py
    image_preview.py
  styles/
    theme.py                      # tokens and application-wide QSS
  tray.py                         # unchanged tray controller
  workers/
    qt_workers.py                 # existing workflow workers; preview decode is isolated
```

No dialog module is proposed: standard Qt dialogs remain appropriate. No business logic moves into page or component widgets. Keep worker signals, timer ownership, settings model, tray API, and shutdown path intact.

## Review and implementation checks

- Validate and retain invalid typed folder paths without losing user input; empty optional paths stay neutral.
- Show explicit loading, success, paused, error, and empty states with readable labels.
- Make all controls keyboard reachable with visible focus and retain the existing default Convert action.
- Keep page layouts usable at the 620 px minimum width without horizontal overflow.
- Do not decode full-resolution wallpapers synchronously in the UI thread.
- Compare rendered screenshots at the default and minimum supported widths, and inspect status, empty, and image failure states.
