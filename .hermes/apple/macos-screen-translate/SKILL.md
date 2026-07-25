---
name: macos-screen-translate
description: Build macOS screen region OCR + real-time translation overlay tools. Captures screen via CoreGraphics, OCRs with Vision framework, translates through Google Translate proxy, and displays result in a tkinter floating overlay window exactly over the selected region.
category: apple
tags: [macos, ocr, translation, overlay, screen-capture, vision, coregraphics, tkinter]
version: 1.0.0
platforms: [macos]
---

# macOS Screen Region OCR + Translation Overlay

Build tools that let the user select a screen region, OCR the text, translate it, and display the result in a floating overlay — either one-shot or real-time monitoring with live updates.

**Trigger**: User asks for "屏幕翻译", "划区翻译", "screen OCR translate", "实时翻译浮窗", or similar macOS overlay tools.

---

## 1. Architecture

```
User selects region (tkinter fullscreen + screenshot bg)
        ↓
CGDisplayCreateImage → crop → PNG
        ↓
Vision VNRecognizeTextRequest → OCR text
        ↓
Google Translate API (via proxy) → translated text
        ↓
tkinter floating window (overrideredirect + topmost) → display
```

Two modes:
- **One-shot**: Capture → OCR → Translate → Show overlay → User dismisses
- **Live monitor**: Persistent overlay, polls every 1.5s, shows changes in real-time

---

## 2. Screen Capture — Use CoreGraphics, NOT screencapture

**NEVER use `screencapture` CLI.** It requires Screen Recording permission per-process and Hermes' terminal context won't have it alive across sessions.

```python
import Quartz

display_id = Quartz.CGMainDisplayID()
full = Quartz.CGDisplayCreateImage(display_id)  # Always works, native API
```

**Retina scale factor trap**: `CGDisplayCreateImage` returns native pixels (e.g. 3024×1964), but `CGDisplayPixelsWide` returns logical points (1512). tkinter coordinates are in logical points. Always compute scale:

```python
img_w = Quartz.CGImageGetWidth(full)
logical_w = Quartz.CGDisplayPixelsWide(display_id)
scale = img_w / logical_w  # usually 2.0

# Crop: multiply logical coords by scale
crop_rect = Quartz.CGRectMake(x * scale, y * scale, w * scale, h * scale)
cropped = Quartz.CGImageCreateWithImageInRect(full, crop_rect)
```

Save cropped image to PNG for OCR:

```python
url = Quartz.CFURLCreateWithFileSystemPath(None, path, Quartz.kCFURLPOSIXPathStyle, False)
dest = Quartz.CGImageDestinationCreateWithURL(url, 'public.png', 1, None)
Quartz.CGImageDestinationAddImage(dest, cropped, None)
Quartz.CGImageDestinationFinalize(dest)
```

---

## 3. OCR — macOS Vision Framework

Offline, free, no API key needed. Requires `pyobjc-framework-Vision`.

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

for obs in req.results():
    text = obs.topCandidates_(1)[0].string()
    bbox = obs.boundingBox()  # normalized, origin BOTTOM-LEFT
```

**Reading order sorting**: Vision uses bottom-left origin. Sort by `-y` (top-to-bottom), then group by `y` proximity (threshold 0.015 normalized), sort within each line by `x`.

---

## 4. Translation — Google Translate via Proxy

User is in China; Google services need Clash proxy at `127.0.0.1:7897`.

```python
import requests

resp = requests.get(
    'https://translate.googleapis.com/translate_a/single',
    params={'client': 'gtx', 'sl': source_lang, 'tl': target_lang, 'dt': 't', 'q': text},
    proxies={'http': 'http://127.0.0.1:7897', 'https': 'http://127.0.0.1:7897'},
    timeout=8
)
data = resp.json()
translated = ''.join(seg[0] for seg in data[0] if seg[0])
```

Language pairs offered: auto→zh, en→zh, ja→zh, ko→zh, zh→en, fr→zh, de→zh, es→zh.

---

## 5. Region Selection UI — Screenshot as Background

**Do NOT use a black/dark fullscreen overlay.** Users cannot see through it to select content.

Instead, capture the full screen BEFORE creating the selection window, use it as the canvas background:

```python
# Before creating tkinter window:
full = Quartz.CGDisplayCreateImage(Quartz.CGMainDisplayID())
# Save as PNG, load with PIL
bg_img = Image.open('/tmp/hermes_select_bg.png')
bg_img = bg_img.resize((screen_w, screen_h), Image.LANCZOS)
bg_photo = ImageTk.PhotoImage(bg_img)

# In canvas:
canvas.create_image(0, 0, anchor=tk.NW, image=bg_photo)
```

Then draw selection rectangle and hint text on top. The user sees their actual desktop.

**Store the PhotoImage as an instance attribute** (`self._bg_photo`) to prevent garbage collection.

---

## 6. Overlay Window — Critical Details

### Minimum size
The overlay window covers the selected region. If the region is small (e.g. one line of text, 100×25px), the window is too small to display anything. Enforce minimum: **300×90 pixels**.

```python
MIN_W, MIN_H = 300, 90
if w < MIN_W: w = MIN_W
if h < MIN_H: h = MIN_H
```

### Window attributes
```python
root.overrideredirect(True)   # No title bar
root.attributes('-topmost', True)  # Always on top
root.attributes('-alpha', 0.92)   # Slight transparency
```

### Language selector bar
Keep button names short to fit in 300px: `自动→中` `英→中` `日→中` `韩→中` `中→英` `法→中` `德→中` `西→中`. Font size 8, minimal padding.

### Drag vs click conflict
Do NOT bind drag events (`<ButtonPress-1>`, `<B1-Motion>`) on clickable buttons. Bind drag only on the bar background. Buttons get only `<Button-1>` for click.

### Positioning guard
Ensure overlay doesn't extend off-screen:
```python
screen_w = root.winfo_screenwidth()
screen_h = root.winfo_screenheight()
if x + w > screen_w: x = screen_w - w - 4
if y + h > screen_h: y = screen_h - h - 4
```

---

## 7. Live Monitoring Loop

For real-time mode, poll every 1500ms in a background thread:

```python
def _tick(self):
    t = threading.Thread(target=self._capture_cycle, daemon=True)
    t.start()
    self.root.after(POLL_MS, self._tick)
```

**Change detection**: Hash the OCR text with MD5. Only translate when hash differs from last. This saves API calls when screen content hasn't changed.

**UI updates must be thread-safe**: Use `self.root.after(0, callback)` to schedule tkinter updates from background threads.

---

## 8. Pitfalls

1. **`screencapture` CLI fails** in non-GUI contexts — always use `CGDisplayCreateImage`.
2. **Retina scale mismatch** — `CGDisplayCreateImage` returns 2x native pixels, tkinter uses 1x logical. Always compute `scale = img_w / CGDisplayPixelsWide` and multiply crop coordinates.
3. **tkinter 8-digit hex colors** (`#RRGGBBAA`) cause `TclError: invalid color name`. Use 6-digit hex only. For transparency, use `attributes('-alpha', float)` on the window.
4. **`overrideredirect` windows may not appear** if positioned off-screen. Add bounds checking.
5. **Button drag+click conflict** — `add='+'` on `<ButtonPress-1>` fires both drag and click handlers on language buttons. Remove drag from buttons.
6. **PhotoImage garbage collection** — store as `self._bg_photo` or it gets collected and the background disappears.
7. **Wrong Python environment** — conda base may lack `pyobjc-framework-Vision` and `Pillow`. Install in both system and conda Python if `env python3` resolves differently across contexts. Verify with `python3 -c "import Vision, Quartz, PIL"`.
8. **Overlay too small** — if selected region is tiny (e.g. menu item), enforce MIN_W=300, MIN_H=90. Center-adjust position so the enlarged window doesn't shift off-screen.
9. **Language bar overflow** — 8 language buttons × ~35px = 280px. Names must be ≤ 5 chars wide. Use font size 8, padx 3.
10. **First OCR/translate is slow** (pyobjc compilation). Expect 3-5 second delay on first run. Subsequent runs are fast (~50ms capture, ~1s translate).

---

## 9. Supporting Files

- `scripts/screen_translate.py` — One-shot screenshot → OCR → translate → overlay, then dismiss.
- `scripts/screen_translate_live.py` — Real-time monitoring mode with language switcher. Persistent overlay updates when content changes.
