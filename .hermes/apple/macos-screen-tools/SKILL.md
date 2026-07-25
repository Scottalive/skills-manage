---
name: macos-screen-tools
description: |
  Build macOS screen overlay tools: region selection, real-time OCR, translation,
  floating windows. Covers CGDisplayCreateImage, Vision OCR, tkinter overlay
  patterns, Retina coordinate scaling, and common pitfalls.
category: apple
tags: [macOS, screen-capture, OCR, Vision, tkinter, overlay, translation, PyObjC]
version: 1.0.0
platforms: [macos]
---

# macOS Screen Tools

Build non-intrusive screen tools on macOS — region selection, real-time OCR
monitoring, floating translation overlays. Uses CoreGraphics + Vision + tkinter
for a zero-external-dependency stack (PyObjC + Pillow only).

## When to use this skill

- User wants a screen region selection tool (like screenshot tool but custom)
- User wants real-time OCR monitoring of a screen region
- User wants a floating always-on-top window that doesn't steal focus
- User wants screen translation, text extraction, or overlay display

## Architecture overview

```
┌─ Screen Capture ───────────────────────────────────┐
│  CGDisplayCreateImage()  ←  no permission dialog   │
│  CGImageCreateWithImageInRect()  ←  region crop    │
│  CGImageDestination  ←  save to PNG                │
└────────────────────────────────────────────────────┘
         ↓
┌─ OCR ──────────────────────────────────────────────┐
│  VNImageRequestHandler + VNRecognizeTextRequest    │
│  Sort results: top-to-bottom, left-to-right        │
│  Group into lines by Y-coordinate proximity        │
└────────────────────────────────────────────────────┘
         ↓
┌─ Translation ──────────────────────────────────────┐
│  translate.googleapis.com/translate_a/single       │
│  Through proxy: proxies={'http': PROXY, 'https'}   │
│  sl=auto, tl=zh-CN                                 │
└────────────────────────────────────────────────────┘
         ↓
┌─ Floating Window ──────────────────────────────────┐
│  tkinter: overrideredirect(True) + -topmost        │
│  Background thread for capture, main thread for UI │
│  Change detection (MD5 hash) to skip redundant work│
└────────────────────────────────────────────────────┘
```

## Critical patterns

### 1. Screen capture — use CG, not screencapture

```python
import Quartz

display_id = Quartz.CGMainDisplayID()
full = Quartz.CGDisplayCreateImage(display_id)  # native resolution
```

**DO NOT use `screencapture` CLI** — it requires Screen Recording permission
dialogs that may not be granted to the terminal process. `CGDisplayCreateImage`
works through PyObjC and is more reliable.

### 2. Retina coordinate scaling

`CGDisplayCreateImage` returns native pixels (e.g. 3024×1964 on a 14" MBP).
`CGDisplayPixelsWide()` and tkinter return logical points (e.g. 1512×982).

**Always compute the scale factor:**

```python
img_w = Quartz.CGImageGetWidth(full)
logical_w = Quartz.CGDisplayPixelsWide(display_id)
scale = img_w / logical_w  # typically 2.0 on Retina

# Crop in native pixels:
crop_rect = Quartz.CGRectMake(x * scale, y * scale, w * scale, h * scale)
cropped = Quartz.CGImageCreateWithImageInRect(full, crop_rect)
```

Use **logical coordinates** for tkinter window positioning and **native
coordinates** for CGImage operations.

### 3. Save CGImage as PNG

```python
url = Quartz.CFURLCreateWithFileSystemPath(
    None, '/tmp/capture.png', Quartz.kCFURLPOSIXPathStyle, False)
dest = Quartz.CGImageDestinationCreateWithURL(url, 'public.png', 1, None)
Quartz.CGImageDestinationAddImage(dest, cg_image, None)
Quartz.CGImageDestinationFinalize(dest)
```

### 4. Vision OCR setup

```python
import Vision
from Foundation import NSURL

url = NSURL.fileURLWithPath_(path)
source = Quartz.CGImageSourceCreateWithURL(url, None)
cg = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)

handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
req = Vision.VNRecognizeTextRequest.alloc().init()
req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
req.setRecognitionLanguages_(['zh-Hans', 'zh-Hant', 'en', 'ja', 'ko'])
req.setUsesLanguageCorrection_(True)

handler.performRequests_error_([req], None)
results = req.results()
```

**Reading order sorting:** Vision coordinates have (0,0) at bottom-left, y↑.
Sort by `-y` then `x` to get top-to-bottom, left-to-right. Group into lines
by Y-proximity (threshold ~0.015 in normalized coords).

### 5. Region selection UI — screenshot as background

**DO NOT use a fullscreen dark overlay** — users can't see what they're
selecting. Instead, capture the full screen as a PNG and use it as the
tkinter canvas background:

```python
from PIL import Image, ImageTk

# Capture full screen BEFORE creating the tkinter window
full_img = Quartz.CGDisplayCreateImage(display_id)
# ... save to /tmp/bg.png ...

pil_img = Image.open('/tmp/bg.png')
pil_img = pil_img.resize((screen_w, screen_h), Image.LANCZOS)
photo = ImageTk.PhotoImage(pil_img)
canvas.create_image(0, 0, anchor=tk.NW, image=photo)
# Keep a reference to prevent GC: self._bg_photo = photo
```

This gives the user their actual screen content with just a selection
rectangle and hint text overlaid. The experience matches macOS screenshot.

### 6. Real-time monitoring loop

Use tkinter's `after()` for periodic ticks, and a background thread for
the heavy lifting (capture + OCR + translate) to avoid UI freezes:

```python
def tick(self):
    if not self.paused and self.running:
        threading.Thread(target=self._capture_and_process, daemon=True).start()
    self.root.after(POLL_INTERVAL_MS, self.tick)
```

**Change detection:** Hash the OCR text with MD5. Skip translation if
the hash matches the previous tick. This avoids unnecessary API calls.

### 7. Floating always-on-top window

```python
root = tk.Tk()
root.overrideredirect(True)       # borderless
root.attributes('-topmost', True)  # always on top
# Title bar drag-to-move via <ButtonPress-1> + <B1-Motion> bindings
# Esc to close
```

The window doesn't steal keyboard focus by default with `overrideredirect`.

## Dependencies

All in the active Python environment (conda or system):

```bash
pip install pyobjc-framework-Vision Pillow
```

- `pyobjc-framework-Vision` — pulls in pyobjc-core, -Cocoa, -CoreML, -Quartz
- `Pillow` — for loading screenshots into tkinter PhotoImage
- `tkinter` — included with Python on macOS
- `requests` — usually pre-installed

**Pitfall:** The user may have multiple Python environments (conda, system).
Always check `which python3` and install in the environment that will run
the script. The `#!/usr/bin/env python3` shebang picks up whichever python3
is first in PATH.

## Common pitfalls

1. **`ModuleNotFoundError: No module named 'Vision'`** — pyobjc-framework-Vision
   not installed in the active Python environment. Install with the correct pip.

2. **`ModuleNotFoundError: No module named 'PIL'`** — Pillow not installed.

3. **`_tkinter.TclError: invalid color name "#00000008"`** — tkinter does NOT
   support 8-digit hex colors (with alpha channel). Use 6-digit (`#000000`) or
   named colors only.

4. **Fullscreen dark overlay blocks view** — do not use
   `attributes('-alpha', 0.2)` with black background. Use the
   screenshot-as-background pattern instead (Pattern 5 above).

5. **`CGDisplayCreateImage` returns None** — this typically means the process
   lacks Screen Recording permission. On macOS 26+, grant permission in
   System Settings → Privacy → Screen Recording. First launch triggers the
   system dialog.

6. **Slow first launch** — pyobjc compiles/caches on first import. Takes 3-8
   seconds. Subsequent launches are fast.

7. **Translation not working in China** — Google Translate is blocked without
   proxy. Configure `PROXY = 'http://127.0.0.1:7897'` (Clash/V2Ray local).

8. **Vision OCR misses CJK text in test images** — PIL font rendering may not
   use proper CJK fonts. Real screen captures (rendered by macOS) work fine.
   Test with actual `CGDisplayCreateImage` captures, not PIL-generated images.

## Reference scripts

- `scripts/screen_translate.py` — One-shot: select region → OCR → translate → overlay → dismiss
- `scripts/screen_translate_live.py` — Real-time: persistent floating window with live monitoring

Both are symlinked to `/usr/local/bin/` for terminal launch:
```
screen-translate       # one-shot
screen-translate-live  # real-time monitoring
```
