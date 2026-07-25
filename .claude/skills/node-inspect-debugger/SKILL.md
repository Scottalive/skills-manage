---
name: node-inspect-debugger
description: "Debug Node.js in Claude Code: drive the V8 inspector via non-interactive CDP scripts (breakpoints, scope dumps, heap/CPU snapshots), or hand off an interactive `node inspect` session to the user. Use when console.log isn't enough."
version: 2.0.0
author: adapted from Hermes node-inspect-debugger for Claude Code
license: MIT
platforms: [linux, macos, windows]
---

# Node.js Inspect Debugger — Claude Code Adapted

## The constraint

Claude Code's Bash tool is **not a PTY**. You cannot drive the interactive
`debug>` REPL — you can't type `cont`, `sb(...)`, `repl` step-by-step. Launching
`node inspect script.js` will **hang** waiting for input you can't provide.

Two modes that work here:

| Mode | What you do | When |
|---|---|---|
| **A. Non-interactive CDP script** | Launch the target with `--inspect-brk` in the background, run a CDP driver script that sets breakpoints, captures scope/stack, resumes, prints, and exits. Read the output. | Default. You want state without stepping. |
| **B. Hand off `node inspect`** | Give the user the exact `node inspect` command for their own terminal; they paste the `debug>` output back. | When only interactive stepping / `repl` will do. |

Start with A. The CDP driver is scriptable, repeatable, and reads cleanly in Bash.

## Mode A — Non-interactive CDP driver

### Launch the target paused

```bash
node --inspect-brk=9229 path/to/script.js &
# or TypeScript via tsx:
node --inspect-brk=9229 --import tsx path/to/script.ts &
```

`--inspect-brk` (not `--inspect`) pauses on first line so your breakpoints land
before any code races past. Confirm the inspector is up:

```bash
curl -s http://127.0.0.1:9229/json/list   # lists inspectable targets + webSocketDebuggerUrl
```

### Install the CDP client to a throwaway location (don't dirty the project)

```bash
mkdir -p /tmp/cdp-tools && cd /tmp/cdp-tools && npm i chrome-remote-interface
```

### Driver: break, dump scopes, evaluate, resume, exit

`/tmp/cdp-debug.js`:

```javascript
const CDP = require('chrome-remote-interface');

(async () => {
  const client = await CDP({ port: 9229 });
  const { Debugger, Runtime } = client;

  Debugger.paused(async ({ callFrames, reason }) => {
    const top = callFrames[0];
    console.log(`PAUSED: ${reason} @ ${top.url}:${top.location.lineNumber + 1}`);

    // Walk locals + closure scope
    for (const scope of top.scopeChain) {
      if (scope.type === 'local' || scope.type === 'closure') {
        const { result } = await Runtime.getProperties({
          objectId: scope.object.objectId, ownProperties: true,
        });
        for (const p of result) {
          console.log(`  ${scope.type}.${p.name} =`, p.value?.value ?? p.value?.description);
        }
      }
    }

    // Evaluate an expression in the paused frame
    const { result } = await Debugger.evaluateOnCallFrame({
      callFrameId: top.callFrameId,
      expression: 'typeof state !== "undefined" ? JSON.stringify(state) : "n/a"',
    });
    console.log('state =', result.value ?? result.description);

    await Debugger.resume();
    process.exit(0);   // exit after the first hit; remove to keep capturing
  });

  await Runtime.enable();
  await Debugger.enable();
  await Debugger.setBreakpointByUrl({
    urlRegex: '.*app\\.tsx$',   // match your file
    lineNumber: 119,            // 0-indexed
  });
  await Runtime.runIfWaitingForDebugger();
})();
```

Run it:

```bash
NODE_PATH=/tmp/cdp-tools/node_modules node /tmp/cdp-debug.js
```

This sets a breakpoint, waits for it to hit, dumps the frame, and exits — all
non-interactive. To capture multiple hits, drop `process.exit(0)` and add a
counter that exits after N pauses.

### Heap snapshot & CPU profile (non-interactive)

```javascript
// CPU profile for 5s
await client.Profiler.enable();
await client.Profiler.start();
await new Promise(r => setTimeout(r, 5000));
const { profile } = await client.Profiler.stop();
require('fs').writeFileSync('/tmp/cpu.cpuprofile', JSON.stringify(profile));
// open /tmp/cpu.cpuprofile in Chrome DevTools → Performance tab
```

```javascript
// Heap snapshot
await client.HeapProfiler.enable();
const chunks = [];
client.HeapProfiler.addHeapSnapshotChunk(({ chunk }) => chunks.push(chunk));
await client.HeapProfiler.takeHeapSnapshot({ reportProgress: false });
require('fs').writeFileSync('/tmp/heap.heapsnapshot', chunks.join(''));
```

## Mode B — Hand off `node inspect`

Give the user the command; they drive; they paste output back.

```bash
node inspect path/to/script.js
# TypeScript:
node --inspect-brk $(which tsx) path/to/script.ts
```

Tell them the typical sequence: `sb('file.js', 42)` → `cont` → (pauses) →
`repl` → inspect variables → Ctrl+C back to `debug>` → `bt` for stack → `c` to
continue. Interpret what they paste.

## `node inspect` quick reference (for instructing the user / interpreting output)

| Command | Action |
|---|---|
| `c` / `cont` | continue |
| `n` / `next` | step over |
| `s` / `step` | step into |
| `o` / `out` | step out |
| `pause` | pause running code |
| `sb('file.js', 42)` / `sb(42)` / `sb('fnName')` | set breakpoint (file:line / current file line / on function call) |
| `cb('file.js', 42)` | clear breakpoint |
| `breakpoints` | list all breakpoints |
| `bt` | backtrace (call stack) |
| `list(5)` | show 5 lines of source around current position |
| `watch('expr')` / `watchers` | watch expr / show watchers |
| `repl` | drop into REPL in current scope (Ctrl+C to exit) |
| `exec expr` | evaluate expression once |
| `restart` / `kill` / `.exit` | restart / kill / quit |

## Attaching to an already-running process

When the process is already running (long-lived dev server, daemon):

```bash
# 1. Enable the inspector on the existing PID
kill -SIGUSR1 <pid>
# Node prints: Debugger listening on ws://127.0.0.1:9229/<uuid>

# 2. From Mode A, point the CDP client at port 9229 — same driver works.
#    Or for Mode B handoff:
node inspect -p <pid>
node inspect ws://127.0.0.1:9229/<uuid>
```

## Common pitfalls

1. **Wrong line numbers in TS source.** Breakpoints hit the emitted JS, not the
   `.ts`. Either (a) break in the built `dist/*.js`, or (b) enable sourcemaps
   (`node --enable-source-maps`) and use a CDP client that follows them. The
   `node inspect` CLI does **not** follow sourcemaps.

2. **`--inspect` vs `--inspect-brk`.** `--inspect` starts the inspector but
   doesn't pause; your script races past the first breakpoint if you attach too
   late. Use `--inspect-brk` when you need breakpoints set before any code runs.

3. **Port collisions.** Default is `9229`. For multiple processes pass
   `--inspect=0` (random port) and read the actual URL from `/json/list`.

4. **Child processes.** `--inspect` on a parent does NOT inspect its children.
   Use `NODE_OPTIONS='--inspect-brk' node parent.js` to propagate; children
   auto-increment ports.

5. **Background process stays paused.** If you `kill` the CDP driver while the
   target is paused, the target stays paused. Always `cont`/`resume` (or kill the
   target explicitly) before tearing down.

6. **`node inspect` hangs in your Bash tool.** That's the PTY constraint — it's
   waiting for `debug>` input. Use Mode A (CDP script) yourself, or Mode B (user
   runs it). Never launch `node inspect` bare from Bash.

7. **Security.** `--inspect=0.0.0.0:9229` exposes arbitrary code execution.
   Always bind to `127.0.0.1` (the default) unless on an isolated network.

## Verification

- [ ] `curl -s http://127.0.0.1:9229/json/list` returns exactly the target you expect
- [ ] CDP driver ran, printed captured scope/state, and exited (not hung)
- [ ] First breakpoint actually hit (if not, likely missed `--inspect-brk` or attached after execution finished)
- [ ] Source listing at pause shows the right file (mismatch = sourcemap issue, pitfall 1)
- [ ] No leftover `node --inspect-brk ... &` background processes after the session (`jobs` / `pkill -f inspect-brk`)

## One-shot recipes

**"Why is this variable undefined at line X?"**
```bash
node --inspect-brk=9229 script.js &
NODE_PATH=/tmp/cdp-tools/node_modules node /tmp/cdp-debug.js
# driver sets sb('script.js', X), captures the frame, prints locals, exits
```

**"What's the call path into this function?"**
Edit the driver: `await Debugger.setBreakpointByUrl({ urlRegex: '.*script\\.js$', lineNumber: <fn-first-line> })`,
then on pause print `callFrames` (the stack) instead of/in addition to locals.

**"This async chain hangs — where?"**
Launch with `--inspect` (no `-brk`), let it run to the hang, then from the driver
send `Debugger.pause` and dump `callFrames`. The stuck frame is near the top.

## Related

Use `systematic-debugging` for the root-cause discipline before reaching for a
debugger. For Python processes, use `python-debugpy`. This skill is for the Node
portions of a stack only.
