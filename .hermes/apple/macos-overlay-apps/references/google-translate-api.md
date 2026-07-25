# Google Translate (free, unofficial endpoint)

## Endpoint

```
GET https://translate.googleapis.com/translate_a/single
  ?client=gtx
  &sl={source_lang}     # 'auto' for auto-detect, 'en', 'zh-CN', 'ja', etc.
  &tl={target_lang}     # 'zh-CN' for Simplified Chinese
  &dt=t                 # 't' = translation text only
  &q={text}             # URL-encoded text (requests handles this)
```

## Response format

```json
[
  [
    ["translated segment 1", "original segment 1", null, null, 10],
    ["translated segment 2", null, null, null, 1],
    ...
  ],
  null,
  "en",     // detected source language
  null, null, null, null, []
]
```

## Extraction

```python
data = resp.json()
result = ''.join(seg[0] for seg in data[0] if seg[0])
```

## Notes

- No API key required, no rate limit documented
- Works through HTTP proxy (e.g., Clash at 127.0.0.1:7897)
- `sl=auto` auto-detects source language
- If source == target, returns text unchanged
- Max text length: ~5000 characters per request (unofficial limit)
