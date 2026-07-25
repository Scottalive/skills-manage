---
name: macos-screen-overlay
description: Build macOS screen overlay tools — fullscreen selection, CoreGraphics capture, Vision OCR, tkinter floating windows, .app bundling.
category: apple
tags: [macos, overlay, screen-capture, tkinter, ocr, vision, coregraphics, translation]
version: 1.0.0
---

# macOS Screen Overlay Tools

Build desktop overlay applications on macOS: fullscreen region selection, screen capture, OCR, translation, and floating result windows. The pattern applies to translators, magnifiers, color pickers, measurement tools — anything that overlays information on top of existing screen content.

## When to use this skill

- User wants a tool that selects a screen region and shows results as an overlay
- User wants a floating always-on-top window that updates in real-time
- User wants an .app bundle (not CLI) for non-technical launch
- User wants minimal UI — no title bars, no buttons, just content

## Core pattern

```
1. Fullscreen tkinter window (alpha ~0.65, black bg) → signal "selection mode"
2. User drags to select → get logical coordinates
3. CoreGraphics CGDisplayCreateImage → crop to region (scale for Retina)
4. Vision framework OCR → sort top-to-bottom, left-to-right
5. Translate via API → update overlay label
6. Floating overrideredirect window at selection coordinates
7. Poll every 1.5s, skip if content unchanged (MD5 hash)
```

## Critical pitfalls

### 1. Selection overlay visibility
- **WRONG**: Screenshot as canvas background — too seamless, user thinks nothing happened
- **WRONG**: alpha=0.06 fullscreen — not visible enough
- **RIGHT**: alpha=0.55-0.70 black fullscreen window over real desktop. Clearly signals "in selection mode", still see-through enough to pick region. Canvas bg must match (`bg='#000000'`).

### 2. tkinter hex colors — NO 8-digit
Tkinter only supports 6-digit hex (`#RRGGBB`). Colors like `#000000aa` or `#58a6ff18` will throw `_tkinter.TclError: invalid color name`. Use 6-digit colors only. For transparency effects, use window-level alpha or canvas layering.

### 3. .app bundle — use shell script, NOT osacompile
`osacompile` apps with `do shell script ... &` are unreliable for GUI Python scripts. Build manually:
```
App.app/
  Contents/
    Info.plist          ← CFBundleExecutable points to script name
    MacOS/
      scriptname        ← #!/bin/bash, export PATH, exec python3
```
Register with `lsregister -f /Applications/App.app` for Spotlight discovery.

### 4. CoreGraphics vs screencapture
- `screencapture` CLI needs Screen Recording permission per-process, often fails in automation
- `Quartz.CGDisplayCreateImage()` works from Python with the same permission but more reliably
- CGDisplayCreateImage returns native Retina resolution; tkinter coordinates are logical points
- Scale factor: `CGImageGetWidth(full) / CGDisplayPixelsWide(display_id)`

### 5. OCR reading order
Vision framework returns bounding boxes with origin at bottom-left. Sort by `-y` then `x` for top-to-bottom, left-to-right reading order. Group lines when y-difference < 0.015 (normalized coordinates).

### 6. Real-time change detection
Hash OCR output with MD5. Only translate when hash changes. This avoids redundant API calls when screen content is static. Reset hash on language switch to force re-translation.

### 7. Minimal overlay UX
- No title bars, no buttons, no language selector chrome
- `overrideredirect(True)` + `attributes('-topmost', True)`
- Right-click to cycle language options
- Mouse wheel to adjust transparency (`attributes('-alpha', ...)`)
- Click-drag anywhere to move window
- Esc to close
- Minimum window size 120×30 so content is always visible

### 8. Pin-to-icon pattern (NOT click-through)
tkinter cannot reliably use `NSWindow.setIgnoresMouseEvents_(True)` because:
- Once mouse events are ignored, the pin button itself becomes unclickable
- Keyboard shortcuts (P key) require window focus, which is lost after clicking elsewhere
- The window becomes a permanent unremovable overlay

**Correct approach: collapse to icon.** When "pinned":
- Save current geometry: `self._saved_geo = self.root.geometry()`
- Hide the content label: `self.label.pack_forget()`
- Shrink window to 28×28 showing only a 📍 icon
- The tiny footprint doesn't block clicks underneath
- Click 📍 or press P to expand back to full size

```python
def _toggle_pin(self):
    self._pinned = not self._pinned
    if self._pinned:
        self._saved_geo = self.root.geometry()
        self.pin_btn.config(fg='#58a6ff', text='📍')
        self.label.pack_forget()
        self.root.geometry('28x28')
    else:
        self.pin_btn.config(fg='#555', text='📌')
        self.label.pack(fill=tk.BOTH, expand=True)
        self.root.geometry(self._saved_geo)
```

### 9. Auto-clear on empty OCR
When monitored region content disappears (user scrolls away, changes page), clear the overlay after 2 consecutive empty OCR results. This prevents stale translations from persisting. Use a counter attribute (`self._empty_count`), clear display when >= 2 AND there was previously content (`self.last_hash` is set).

## API reference

### CoreGraphics capture
```python
display_id = Quartz.CGMainDisplayID()
full = Quartz.CGDisplayCreateImage(display_id)
scale = Quartz.CGImageGetWidth(full) / Quartz.CGDisplayPixelsWide(display_id)
crop = Quartz.CGImageCreateWithImageInRect(
    full, Quartz.CGRectMake(x*scale, y*scale, w*scale, h*scale))
# Save: CGImageDestinationCreateWithURL → AddImage → Finalize
```

### Vision OCR
```python
handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
req = Vision.VNRecognizeTextRequest.alloc().init()
req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
req.setRecognitionLanguages_(['zh-Hans','zh-Hant','en','ja','ko','fr','de','es'])
handler.performRequests_error_([req], None)
for obs in req.results():
    text = obs.topCandidates_(1)[0].string()
    bbox = obs.boundingBox()  # normalized, origin bottom-left
```

### Translation via proxy
```python
requests.get('https://translate.googleapis.com/translate_a/single',
    params={'client':'gtx','sl':'auto','tl':'zh-CN','dt':'t','q':text},
    proxies={'http':PROXY,'https':PROXY}, timeout=8)
```

## User preferences (this user)

- **Minimal UI**: No language buttons, no title bars, no status bars. Just the translated text.
- **App-based launch**: .app in /Applications, launchable from Spotlight/Dock. Not CLI.
- **Real-time monitoring**: Continuous polling, not one-shot screenshot-and-done.
- **Chinese user**: Default target language is zh-CN. Accepts right-click to cycle languages.
- **Free solutions preferred**: Google Translate via existing Clash proxy, Vision OCR (built-in, offline).

## Supporting files

- `references/screen-translate-live.py` — Complete reference implementation: minimal in-place screen translator with Vision OCR, Google Translate, change detection, pin-to-icon collapse, auto-clear on empty, and language cycling via right-click.
