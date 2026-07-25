# SPA Proxy Monkey-Patch

Inject this JavaScript into EVERY non-Streamlit proxied HTML page. It intercepts all URL-constructing APIs and rewrites both **absolute paths** AND **localhost URLs** to go through the proxy.

## The Enhanced Patch (current)

Replace `SERVICE_NAME` with the service's name (e.g., `hermes`, `openclaw`):

```javascript
<script>(function(){
var O=window.WebSocket;var S="SERVICE_NAME";
var RE=/^wss?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
var HR=/^https?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
window.WebSocket=function(u,p){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(RE.test(u))u=u.replace(/^wss?:\/\/[^\/]+/,"/proxy/"+S);
  }
  return new O(u,p)};window.WebSocket.prototype=O.prototype;
var OE=window.EventSource;
window.EventSource=function(u,c){
  if(typeof u==="string"&&u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
  return new OE(u,c)};window.EventSource.prototype=OE.prototype;
var OF=window.fetch;
window.fetch=function(u,o){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(HR.test(u))u="/proxy/"+S+u.replace(/^https?:\/\/[^\/]+/,"");
  }else if(u instanceof Request){
    var nu="/proxy/"+S+u.url.replace(/^https?:\/\/[^/]+/,"");
    u=new Request(nu,u)}
  return OF.call(this,u,o)};
var OX=XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open=function(m,u){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(HR.test(u))u="/proxy/"+S+u.replace(/^https?:\/\/[^\/]+/,"");
  }
  return OX.call(this,m,u)};
})();</script>
```
```

## What it catches

- `fetch('/api/sessions')` → `fetch('/proxy/hermes/api/sessions')`
- `new WebSocket('/ws')` → `new WebSocket('/proxy/openclaw/ws')`
- `new EventSource('/events')` → `new EventSource('/proxy/hermes/events')`
- `xhr.open('GET', '/data')` → `xhr.open('GET', '/proxy/hermes/data')`
- `new WebSocket('ws://127.0.0.1:18789/')` → `new WebSocket('/proxy/openclaw/')` *(localhost URL rewritten to proxy path)*
- `fetch('http://localhost:3000/api/status')` → `fetch('/proxy/hermes/api/status')` *(localhost host stripped, path proxied)*

**Important**: The patcher does NOT rewrite external URLs (ngrok, natapp). When the gateway URL is auto-configured via `openclaw.control.settings.v1:default` to `wss://ngrok-url/proxy/openclaw`, this URL passes through unchanged (doesn't match localhost regex, doesn't start with `/`).

## Skip conditions

The patcher checks `!u.startsWith("/proxy/")` before rewriting, preventing double-prefixing. It also skips external URLs (they start with `https://` or `//`, not `/`).

## Streamlit exception

**Do NOT inject this into Streamlit pages.** Streamlit uses `--server.baseUrlPath` to generate correct URLs natively. Injecting this patcher overrides its native URL handling and breaks the app. Detect Streamlit by checking for `_stcore` or `streamlit` in the HTML and skip all modifications (path rewriting, this patcher, Content-Encoding changes) for those pages.

## Injection position

Inject right before `</head>`. If no `</head>` exists, prepend to the HTML:

```python
if "</head>" in html:
    html = html.replace("</head>", ws_rewriter + "\n</head>", 1)
else:
    html = ws_rewriter + html
```
