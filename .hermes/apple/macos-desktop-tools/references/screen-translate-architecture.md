# Screen Translate Tool — Architecture & Implementation

Built in session 2026-06-21. Full code at `~/.hermes/scripts/screen_translate.py`.

## Architecture

```
User presses hotkey (or launches from terminal/Spotlight)
    │
    ▼
┌─────────────────────┐
│ Phase 1: Select     │  Fullscreen transparent tkinter overlay
│ Region              │  Crosshair cursor, rubber-band rectangle
│                     │  Output: (x, y, w, h) in logical coordinates
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Phase 2: Capture    │  Quartz.CGDisplayCreateImage() → full 3024×1964
│ & Crop              │  Scale = native_w / logical_w (2.0 on Retina)
│                     │  CGImageCreateWithImageInRect() → crop region
│                     │  CGImageDestination → save PNG to /tmp
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Phase 3: OCR        │  Vision.VNRecognizeTextRequest
│                     │  Languages: zh-Hans, zh-Hant, en, ja, ko, fr, de, es
│                     │  Line grouping by bbox.y proximity (threshold 0.015)
│                     │  In-line sorting by bbox.x
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Phase 4: Translate  │  GET translate.googleapis.com/translate_a/single
│                     │  Through proxy 127.0.0.1:7897
│                     │  sl=auto, tl=zh-CN
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Phase 5: Overlay    │  tkinter borderless, topmost window
│                     │  Positioned at original (x, y)
│                     │  Shows original text (gray, small) + translation (white, large)
│                     │  Draggable title bar, Esc/✕ to dismiss
└─────────────────────┘
```

## Key decisions

### Why CoreGraphics instead of screencapture
`screencapture -R x,y,w,h` failed with "could not create image from display" when
run from a Hermes terminal. `CGDisplayCreateImage` works consistently without
additional permissions (uses the same Screen Recording entitlement but at the API
level, not via a subprocess).

### Why Google Translate instead of macOS Translation framework
The macOS Translation framework requires `pyobjc-framework-Translation` (additional
install) and may not support all language pairs. Google Translate via proxy is
already proven in this environment and handles `sl=auto` gracefully.

### Why tkinter instead of SwiftUI/AppKit
tkinter comes with Python, has no compile step, and produces adequate overlay
windows. For a small utility, the tradeoff is worth it. The main limitation is
that tkinter windows on macOS can't easily be made "click-through" (pass clicks
to underlying windows).

## Coordinate system

| Component | Coordinates | Origin |
|-----------|-------------|--------|
| tkinter (logical) | 1512 × 982 | Top-left |
| CGDisplayCreateImage (native) | 3024 × 1964 | Top-left |
| Vision OCR bbox (normalized) | 0.0–1.0 | Bottom-left |

Conversion for cropping: `native_rect = (x*2, y*2, w*2, h*2)`

## OCR line grouping algorithm

```
1. Get all VNRecognizedTextObservation results with bbox + text
2. Sort by -y (top-to-bottom), then x (left-to-right)
3. Group into lines: if |obs[i].y - current_line[-1].y| < 0.015 → same line
4. Within each line, sort by x, join with spaces
5. Join lines with \n
```

The 0.015 threshold works well for 12-18pt text at normal reading distances.

## Test results (2026-06-21)

- **English OCR**: "System Preferences" → ✓ 1.00 confidence
- **Chinese OCR**: "资源管理器" → ✓ on real screen capture (PIL test images had font issues)
- **Mixed CJK**: Detected but with lower confidence on synthetic images
- **Translation**: "hello" → "你好" ✓, Chinese text → unchanged (correct)
- **End-to-end**: Capture (50,50,600,300) → OCR (3 lines) → Translate ✓

## File locations

| File | Purpose |
|------|---------|
| `~/.hermes/scripts/screen_translate.py` | Main script (354 lines) |
| `/usr/local/bin/screen-translate` | Symlink for terminal launch |
| `/Applications/ScreenTranslate.app` | AppleScript wrapper (Spotlight/dock) |
| `~/Library/Services/Screen Translate.workflow/` | Automator Quick Action (hotkey) |

## Triggers

1. Terminal: `screen-translate`
2. Spotlight: `Cmd+Space` → "ScreenTranslate"
3. Dock: Drag `/Applications/ScreenTranslate.app` to Dock
4. Hotkey: System Settings → Keyboard → Shortcuts → Services → "屏幕划区翻译" → assign key
