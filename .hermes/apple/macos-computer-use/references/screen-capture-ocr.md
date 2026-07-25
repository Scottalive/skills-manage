# macOS Screen Capture & OCR Techniques

Techniques and pitfalls discovered while building screen-region OCR tools with CoreGraphics and Vision framework.

---

## CoreGraphics Screen Capture (preferred over screencapture)

`screencapture` CLI requires Screen Recording permission on macOS 26+ and fails in non-GUI contexts. Use CoreGraphics (`Quartz` via PyObjC) instead:

```python
import Quartz

display_id = Quartz.CGMainDisplayID()
full_image = Quartz.CGDisplayCreateImage(display_id)
```

### Retina Coordinate Handling

Critical pitfall: tkinter and `CGDisplayPixelsWide()` return LOGICAL points, but `CGDisplayCreateImage()` returns NATIVE pixels (2x on Retina). Must calculate scale:

```python
img_w = Quartz.CGImageGetWidth(full_image)       # native pixels (e.g. 3024)
logical_w = Quartz.CGDisplayPixelsWide(display_id) # logical points (e.g. 1512)
scale = img_w / logical_w                          # 2.0 on Retina

# Crop using native coordinates
crop_rect = Quartz.CGRectMake(x * scale, y * scale, w * scale, h * scale)
cropped = Quartz.CGImageCreateWithImageInRect(full_image, crop_rect)
```

### Save CGImage to PNG

```python
url = Quartz.CFURLCreateWithFileSystemPath(
    None, '/tmp/capture.png', Quartz.kCFURLPOSIXPathStyle, False)
dest = Quartz.CGImageDestinationCreateWithURL(url, 'public.png', 1, None)
Quartz.CGImageDestinationAddImage(dest, cropped, None)
Quartz.CGImageDestinationFinalize(dest)
```

---

## Vision Framework OCR

macOS built-in Vision framework provides free, offline, high-accuracy OCR. Requires `pyobjc-framework-Vision`:

```python
import Vision
from Foundation import NSURL

nsurl = NSURL.fileURLWithPath_('/tmp/capture.png')
source = Quartz.CGImageSourceCreateWithURL(nsurl, None)
cg_image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)

handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg_image, None)
request = Vision.VNRecognizeTextRequest.alloc().init()
request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
request.setRecognitionLanguages_(['zh-Hans', 'zh-Hant', 'en', 'ja', 'ko'])
request.setUsesLanguageCorrection_(True)

handler.performRequests_error_([request], None)
results = request.results()
```

### Reading Order

Vision uses normalized coordinates with origin at bottom-left (y↑). For reading order (top→bottom, left→right), sort by `-y` then `x`:

```python
observations = []
for obs in results:
    bbox = obs.boundingBox()
    text = obs.topCandidates_(1)[0].string()
    observations.append((bbox.origin.y, bbox.origin.x, text))

observations.sort(key=lambda o: (-o[0], o[1]))
```

### Line Grouping

Group observations into lines by y-proximity. Threshold ~0.015 works for most text sizes:

```python
lines = []
current = [observations[0]]
for obs in observations[1:]:
    if abs(obs[0] - current[-1][0]) < 0.015:
        current.append(obs)
    else:
        current.sort(key=lambda o: o[1])  # left-to-right within line
        lines.append(' '.join(t for _, _, t in current))
        current = [obs]
```

---

## Real-Time Monitoring Pattern

For continuous screen monitoring (e.g. live translation overlay):

### Architecture
```
Main Thread (tkinter UI)
  ├── Floating window: always-on-top, borderless, draggable
  └── after(1500ms) → tick()

Background Thread (per tick)
  ├── CGDisplayCreateImage → crop
  ├── Vision OCR
  ├── MD5 hash → skip if unchanged
  └── Google Translate → update UI via root.after()
```

### Change Detection

Use MD5 hash of OCR text to avoid redundant API calls:

```python
import hashlib

text_hash = hashlib.md5(text.encode()).hexdigest()
if text_hash == last_hash:
    return  # skip translation
last_hash = text_hash
```

### Thread-Safe UI Updates

All UI updates from background threads must go through `root.after()`:

```python
self.root.after(0, lambda: self.label_var.set(new_text))
```

### Non-Intrusive Floating Window

```python
root.overrideredirect(True)       # borderless
root.attributes('-topmost', True)  # always on top
root.attributes('-alpha', 0.93)    # slight transparency
```

---

## Tkinter Font Pitfall on macOS

`font=('PingFang SC', 14)` does NOT work as a named font in tkinter on macOS, even though the font exists on the system. Use `font=('Helvetica', 14)` instead — macOS font fallback handles CJK characters correctly through Helvetica.

The PingFang `.ttc` file lives at:
```
/System/Library/AssetsV2/com_apple_MobileAsset_Font8/<hash>.asset/AssetData/PingFang.ttc
```
But this path contains a hash that changes, making it unusable for hardcoded paths. STHeiti at `/System/Library/Fonts/STHeiti Light.ttc` is a stable alternative for PIL ImageFont.

---

## pyobjc Import Slowness

First import of pyobjc modules (`Vision`, `Quartz`) takes 3-5 seconds due to compilation/caching. Subsequent imports are fast. This is normal — warn the user on first launch.

Conda environments need their own `pip install pyobjc-framework-Vision` — the system Python install is separate.
