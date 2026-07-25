---
name: macos-overlay-apps
description: |
  Build macOS desktop overlay applications with Python —
  fullscreen region-selectors, always-on-top floating windows,
  CoreGraphics screen capture, Vision OCR, and .app packaging.
  Covers tkinter pitfalls, Retina scaling, and conda vs system Python.
version: 1.0.0
platforms: [macos]
metadata:
  hermes:
    tags: [macos, overlay, tkinter, ocr, translation, screen-capture]
    category: apple
---

# macOS Overlay Apps (Python + tkinter + CoreGraphics)

Build desktop overlay tools: fullscreen region selectors, always-on-top
floating windows, screen OCR, and translation overlays. Everything stays
out of the user's way — no focus stealing, no Dock icon clutter.

## Trigger

User asks to build a macOS tool that:
- Selects a screen region (like screenshot tool)
- Shows a persistent always-on-top overlay
- Captures screen content programmatically
- Does OCR / translation / annotation on screen regions
- Packages as a double-clickable `.app`

## Architecture Pattern

```
1. Fullscreen tkinter window with screenshot background → user drags region
2. CoreGraphics capture + Vision OCR on selected area
3. Always-on-top borderless tkinter window showing results
4. Background thread for periodic capture (real-time mode)
5. osacompile → .app bundle in /Applications
```

## Core Techniques

### 1. Screen Capture (CoreGraphics, NOT screencapture)

`screencapture` CLI fails without Screen Recording permission granted to
the calling process. Use CoreGraphics instead:

```python
import Quartz

display_id = Quartz.CGMainDisplayID()
full = Quartz.CGDisplayCreateImage(display_id)  # native resolution

# Handle Retina scaling
img_w = Quartz.CGImageGetWidth(full)
logical_w = Quartz.CGDisplayPixelsWide(display_id)
scale = img_w / logical_w   # typically 2.0

# Crop (tkinter coords are logical, multiply by scale)
crop = Quartz.CGImageCreateWithImageInRect(
    full, Quartz.CGRectMake(x * scale, y * scale, w * scale, h * scale))

# Save PNG
url = Quartz.CFURLCreateWithFileSystemPath(
    None, path, Quartz.kCFURLPOSIXPathStyle, False)
dest = Quartz.CGImageDestinationCreateWithURL(url, 'public.png', 1, None)
Quartz.CGImageDestinationAddImage(dest, crop, None)
Quartz.CGImageDestinationFinalize(dest)
```

### 2. Vision OCR (offline, free, multi-language)

```python
import Vision
from Foundation import NSURL

nsurl = NSURL.fileURLWithPath_(path)
src = Quartz.CGImageSourceCreateWithURL(nsurl, None)
cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)

handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
req = Vision.VNRecognizeTextRequest.alloc().init()
req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
req.setRecognitionLanguages_(['zh-Hans', 'zh-Hant', 'en', 'ja', 'ko', 'fr', 'de', 'es'])
req.setUsesLanguageCorrection_(True)
handler.performRequests_error_([req], None)
results = req.results()

# Reading order: Vision coords are (0,0)=bottom-left, y↑
# Sort by -y (top first), then group by y-proximity into lines
```

### 3. Fullscreen Region Selector (screenshot-as-background)

The user MUST see their actual screen content during selection. Dark overlays
are invisible if too dark, blinding if too light. The correct approach:

```python
# 1. Capture full screen BEFORE creating tkinter window
full = Quartz.CGDisplayCreateImage(Quartz.CGMainDisplayID())
# Save to /tmp, load as PIL Image, resize, create PhotoImage

# 2. Fullscreen tkinter with screenshot as canvas background
root = tk.Tk()
root.attributes('-fullscreen', True)
root.attributes('-topmost', True)
canvas = tk.Canvas(root, cursor='crosshair')
canvas.create_image(0, 0, anchor=tk.NW, image=photo)

# 3. Add visible border + instructions so user knows they're in selection mode
canvas.create_rectangle(2, 2, sw-2, sh-2, outline='#58a6ff', width=4)
```

### 4. Always-On-Top Borderless Window

```python
root = tk.Tk()
root.overrideredirect(True)       # no title bar
root.attributes('-topmost', True)  # float above all windows
root.attributes('-alpha', 0.92)   # slight transparency

# Draggable via title bar
bar.bind('<ButtonPress-1>', start_move)
bar.bind('<B1-Motion>', do_move)
```

### 5. Packaging as .app

```bash
osacompile -o /Applications/MyApp.app \
  -e 'do shell script "/usr/local/bin/my-script > /dev/null 2>&1 &"'
```

The app appears in Spotlight (`Cmd+Space`), Launchpad, and Finder.

## Pitfalls

### tkinter colors: NO 8-digit hex
tkinter/Tcl does NOT support `#RRGGBBAA` (8-digit hex with alpha).
Use 6-digit colors only: `#58a6ff`, not `#58a6ff18`.
For transparency, use `root.attributes('-alpha', 0.9)` on the window level.

### conda vs system Python
`#!/usr/bin/env python3` may resolve to conda's Python which lacks packages.
Install dependencies in BOTH environments or use absolute shebang:
`#!/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`

Required packages: `pyobjc-framework-Vision`, `Pillow`, `requests`

### Minimum window size
Floating windows that match the selected region size may be too small.
If the user selects a 100×30 area, the overlay is invisible.
Always enforce minimum dimensions (e.g., 300×90).

### App "does nothing" — it's in selection mode
When the fullscreen selector uses screenshot-as-background, the user sees
their normal desktop and doesn't realize the app is active. Always add
a visible border and prominent instructions.

### Real-time monitoring: change detection
In polling loops, hash the OCR output and skip translation when unchanged:
```python
h = hashlib.md5(text.encode()).hexdigest()
if h == last_hash: return  # skip
```

### Thread safety for tkinter updates
Background threads must use `root.after(0, callback)` to update widgets.

## Support Files

- `references/google-translate-api.md` — Google Translate unofficial endpoint docs

## Scripts

- `~/.hermes/scripts/screen_translate_live.py` — Real-time in-place translation overlay
- `~/.hermes/scripts/screen_translate.py` — One-shot screenshot translate
