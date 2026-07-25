# Translation endpoint reference

## Google Translate (unofficial, free)

**Endpoint:** `https://translate.googleapis.com/translate_a/single`

**Parameters:**
```
client=gtx
sl=auto          # source language (auto-detect)
tl=zh-CN         # target language
dt=t             # translation text only
q=<text>         # the text to translate
```

**Response format:**
```json
[[["translated text","original",null,null,1]],null,"en"]
```

Parse with: `''.join(seg[0] for seg in resp.json()[0] if seg[0])`

**Proxy:** Must go through local proxy in China (`http://127.0.0.1:7897`).

**Rate limits:** No documented limit for `client=gtx`, but keep requests
sparse (1.5s+ between calls). Use change detection to skip unchanged text.

**Alternatives considered:**
- `translate-shell` CLI — requires brew, same Google endpoint, blocked in China
- `deep-translator` Python — wraps Google, adds dependency
- macOS Translation framework — requires PyObjC, no network needed but less flexible
- Direct `requests` to the endpoint — chosen for simplicity, no extra deps
