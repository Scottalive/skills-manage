---
name: macos-desktop-tools
description: Build macOS-native desktop tools in Python — screen capture (CoreGraphics), OCR (Vision), translation, tkinter overlays, global hotkey binding, and app bundling. Load when the user asks for a macOS utility that involves screen capture, OCR, overlay windows, or keyboard shortcuts.
category: apple
tags: [macOS, desktop, screen-capture, OCR, Vision, CoreGraphics, tkinter, hotkey, translation, overlay]
platforms: [macos]
version: 1.0.0
---

# macOS Desktop Tools

Build self-contained macOS GUI tools in Python using only native frameworks — no
Homebrew dependencies, no paid APIs, no Electron. Everything runs on stock macOS
with Python 3 and PyObjC.

## When to use this skill

- User wants a screen-capture tool (region selector, screenshot annotator)
- User wants OCR from screen regions (text extraction from apps/pages)
- User wants a floating overlay / HUD window that stays on top
- User wants a global keyboard shortcut to trigger a custom action
- User wants to bundle a Python script as a double-clickable `.app`

## Core building blocks

### 1. Screen capture — CoreGraphics

**Don't use `screencapture` CLI.** It requires Screen Recording permission for
the calling process and often fails in automation contexts. Use the CoreGraphics
(CG) API instead:

```python
import Quartz

display_id = Quartz.CGMainDisplayID()
full_image = Quartz.CGDisplayCreateImage(display_id)

# Crop to region (x, y, w, h in logical coordinates)
img_w = Quartz.CGImageGetWidth(full_image)
logical_w = Quartz.CGDisplayPixelsWide(display_id)
scale = img_w / logical_w  # 2.0 on Retina

crop_rect = Quartz.CGRectMake(x * scale, y * scale, w * scale, h * scale)
cropped = Quartz.CGImageCreateWithImageInRect(full_image, crop_rect)

# Save as PNG
url = Quartz.CFURLCreateWithFileSystemPath(None, path, Quartz.kCFURLPOSIXPathStyle, False)
dest = Quartz.CGImageDestinationCreateWithURL(url, 'public.png', 1, None)
Quartz.CGImageDestinationAddImage(dest, cropped, None)
Quartz.CGImageDestinationFinalize(dest)
```

**Pitfall**: `CGDisplayCreateImage` returns native pixels (3024px on 14" MBP), but
tkinter/window coordinates are logical (1512px). Always compute `scale` and multiply.

### 2. OCR — Vision framework

macOS has a built-in, offline, free OCR engine via the Vision framework. It
supports Chinese, Japanese, Korean, English, and most Latin-script languages.

```python
import Vision, Quartz
from Foundation import NSURL

url = NSURL.fileURLWithPath_(image_path)
source = Quartz.CGImageSourceCreateWithURL(url, None)
cg_image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)

handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg_image, None)
request = Vision.VNRecognizeTextRequest.alloc().init()
request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
request.setRecognitionLanguages_(['zh-Hans', 'zh-Hant', 'en', 'ja', 'ko', 'fr', 'de', 'es'])
request.setUsesLanguageCorrection_(True)

handler.performRequests_error_([request], None)

for obs in request.results():
    text = obs.topCandidates_(1)[0].string()
    confidence = obs.topCandidates_(1)[0].confidence()
    bbox = obs.boundingBox()  # normalized, origin bottom-left
```

**Reading-order sorting**: Vision coordinates have (0,0) at bottom-left. Sort by
`-y` descending (top-to-bottom), then group into lines by y-proximity (threshold
~0.015 in normalized coords), then sort within lines by x ascending.

**Dependencies**: `pip3 install pyobjc-framework-Vision` — pulls in
pyobjc-core, pyobjc-framework-Cocoa, pyobjc-framework-CoreML, and
pyobjc-framework-Quartz as dependencies.

### 3. Free translation — Google Translate endpoint

Through a proxy (Clash at `127.0.0.1:7897`), use the unofficial Google Translate
API. No API key required.

```python
import requests

resp = requests.get(
    'https://translate.googleapis.com/translate_a/single',
    params={'client': 'gtx', 'sl': 'auto', 'tl': 'zh-CN', 'dt': 't', 'q': text},
    proxies={'http': 'http://127.0.0.1:7897', 'https': 'http://127.0.0.1:7897'},
    timeout=10
)
data = resp.json()
translated = ''.join(seg[0] for seg in data[0] if seg[0])
```

**Pitfall**: `sl=auto` + `tl=zh-CN` returns input unchanged if already Chinese.
This is correct behavior — no double-translation.

### 4. Floating overlay — tkinter

Create borderless, always-on-top windows with tkinter:

```python
root = tk.Tk()
root.overrideredirect(True)        # no title bar
root.attributes('-topmost', True)   # always on top
root.attributes('-alpha', 0.94)     # slight transparency
root.geometry(f'{w}x{h}+{x}+{y}')   # position

# Draggable: bind title bar to move
title_bar.bind('<ButtonPress-1>', lambda e: setattr(root, '_dx', e.x))
title_bar.bind('<B1-Motion>', lambda e: root.geometry(
    f'+{root.winfo_x()+e.x-root._dx}+{root.winfo_y()+e.y-root._dy}'))

# Dismiss
root.bind('<Escape>', lambda e: root.destroy())
```

**Pitfall**: tkinter fullscreen windows (`attributes('-fullscreen', True)`) on
macOS may cover the menu bar and Dock in unexpected ways. Test on target
resolution.

### 5. Region selection — fullscreen transparent canvas

Create a fullscreen tkinter window with low alpha, crosshair cursor, and rubber-band
rectangle for region selection:

```python
root.attributes('-fullscreen', True)
root.attributes('-alpha', 0.22)
canvas = tk.Canvas(root, cursor='crosshair', bg='#000000')
# Track mouse down/drag/up, draw rectangle
```

### 6. App bundling — osacompile

Package a Python script as a double-clickable `.app`:

```bash
osacompile -o /Applications/MyTool.app \
  -e 'do shell script "/usr/local/bin/my-tool > /dev/null 2>&1 &"'
```

This creates a minimal `.app` bundle that launches the script in the background
without opening Terminal. The app can be found via Spotlight.

### 7. Global hotkey — Automator Quick Action

Create a Service that appears in System Settings → Keyboard → Shortcuts → Services:

1. Create `~/Library/Services/MyTool.workflow/Contents/` with `document.wflow`
   (XML plist containing a `com.apple.RunShellScript` action) and `Info.plist`
   (defining NSServices).
2. User binds shortcut in System Settings → Keyboard → Keyboard Shortcuts →
   Services → General.

See `references/automator-workflow.md` for the exact XML template.

## Pitfalls

1. **`screencapture` permission issues**: The CLI tool requires Screen Recording
   permission for the calling process. When running inside a terminal that lacks
   it, it silently fails. Always use CoreGraphics CGDisplayCreateImage instead.
2. **Retina coordinate mismatch**: tkinter returns logical points. CGDisplayCreateImage
   returns native pixels. Always compute `scale = native_w / logical_w` and
   multiply crop coordinates.
3. **Vision confidence quirks**: On PIL-generated test images, all confidences
   may report as exactly 0.50. On real screen captures, they're normally distributed
   with clear text at 1.00. Test with actual screen captures.
4. **PingFang font path**: The font file path varies by macOS version. Use system
   font family names in tkinter (e.g., `'Helvetica'` — macOS automatically
   falls back to CJK fonts for non-Latin glyphs).
5. **Google Translate proxy dependency**: The script requires the Clash proxy at
   `127.0.0.1:7897`. Without it, translation fails. The script handles this
   gracefully with timeout and error messages.
6. **CGImageDestination API**: `CGImageDestinationCreateWithURL` needs
   `Quartz.kCFURLPOSIXPathStyle` for local file paths (not `None`).

## Supporting files

- `references/screen-translate-architecture.md` — Full architecture and code walkthrough of the screen-translate tool built in this session. Includes coordinate handling, OCR line grouping, and the end-to-end test script.
- `references/automator-workflow.md` — XML templates for creating an Automator Quick Action (Service) that can be bound to a global keyboard shortcut.

## Related skills

- `macos-computer-use` — Agent-driven desktop automation (capture, click, type)
- `macos-system-admin` — App installation and system configuration
