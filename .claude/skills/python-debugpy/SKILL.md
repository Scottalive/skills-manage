---
name: python-debugpy
description: "Debug Python in Claude Code: non-interactive state capture, post-mortem scripts, temporary instrumentation, and handoff to the user's interactive pdb/debugpy session. Use when a traceback doesn't explain a wrong value or you need to inspect locals/closure state."
version: 2.0.0
author: adapted from Hermes python-debugpy for Claude Code
license: MIT
platforms: [linux, macos, windows]
---

# Python Debugger (pdb + debugpy) — Claude Code Adapted

## The constraint that shapes everything

Claude Code's Bash tool is **not a PTY**. You cannot drive an interactive `(Pdb)`
REPL — there is no way to type `n`, `s`, `p expr` step-by-step and read each
response. `breakpoint()` and `python -m pdb script.py` will therefore **hang**
waiting for input you can't provide. Do not launch them bare.

Three modes that actually work here, in order of preference:

| Mode | What you do | When |
|---|---|---|
| **A. Non-interactive capture** | Write a small script that runs the code, traps the point of interest, dumps locals/stack/expr values to stdout, and exits. Run it with Bash. | Default. You want state, you don't need to step. |
| **B. Temporary instrumentation** | Use Edit to insert `print`/`logging`/`pprint` at the suspect line, run the test/program via Bash, read the output, then revert the edit. | Faster than a capture script for one or two values. |
| **C. Hand off the interactive session** | Set up the breakpoint/launch flags, give the user the exact command to run in **their own terminal**, ask them to paste the `(Pdb)` output back. | When only real stepping / `interact` will do. |

Start with A or B. Reach for C only when the bug genuinely requires stepping.

## Mode A — Non-interactive capture

### A1. Post-mortem on an exception (prints locals at the crash frame, then exits)

Write `/tmp/pm.py`:

```python
import traceback, inspect, sys

def dump(frame, tb):
    while tb is not None:
        frame = tb.tb_frame
        print(f"--- {frame.f_code.co_filename}:{tb.tb_lineno} in {frame.f_code.co_name} ---")
        for name, val in frame.f_locals.items():
            try:
                rep = repr(val)
            except Exception as e:
                rep = f"<repr failed: {e}>"
            print(f"  {name} = {rep[:500]}")
        tb = tb.tb_next

try:
    import target_module  # or call the entry point directly
    target_module.run_the_thing()
except Exception:
    import sys
    dump(sys.exc_info()[2].tb_frame, sys.exc_info()[2])
    print("\n=== traceback ===")
    traceback.print_exc()
    sys.exit(1)
```

Run: `python /tmp/pm.py`. You get every frame's locals at the crash, non-interactively.

### A2. Capture state at a specific line (no stepping, no source edits to the real code)

Wrap the call and inspect the frame you care about with `sys._getframe` or by
patching the function. For a function `compute` in `app/logic.py`:

```python
# /tmp/cap.py
import inspect, app.logic as L
_orig = L.compute
def spy(*a, **kw):
    f = inspect.currentframe()
    # run the original, then inspect its frame is gone — so capture inputs/outputs
    result = _orig(*a, **kw)
    print("args:", a, "kwargs:", kw, "result:", repr(result)[:500])
    return result
L.compute = spy

from app import cli
cli.main()
```

When you need locals *mid-execution* (not just in/out), the cleanest non-interactive
trick is a **conditional capture**: edit the file to add a one-line dump at the
exact line (Mode B), because closures and loop state aren't reachable from outside
the frame.

### A3. debugpy remote — only for a long-lived process the user already runs

`debugpy` itself is fine, but its DAP protocol is overkill from a non-PTY shell.
Prefer `remote-pdb` for the handoff case (Mode C): the user attaches with `nc`
in their terminal; you prepare the `set_trace` call.

```python
# inserted at the suspect line
from remote_pdb import set_trace
set_trace(host="127.0.0.1", port=4444)   # blocks until the user connects
```

Then tell the user: run `nc 127.0.0.1 4444` in a separate terminal — they get a
live `(Pdb)` prompt in that process's scope.

## Mode B — Temporary instrumentation

Cheapest thing that works. Use Edit on the real source:

```python
def compute(x, y):
    result = some_helper(x)
    import pprint; print(f"[DBG] x={x!r} result={result!r}", flush=True)  # TEMP
    return result + y
```

Run the failing test/program via Bash, read the `[DBG]` lines, then **revert the
edit** before moving on. Verify nothing leaked:

```bash
rg -n '\[DBG\]|breakpoint\(\)|set_trace\(|import pdb' --type py
```

## Mode C — Hand off an interactive session

You set up; the user drives; they paste output back.

1. Use Edit to add `breakpoint()` (or `import pdb; pdb.set_trace()`) at the line.
2. Give the user the exact run command — including any flags that make pdb work
   (see pitfalls below: no pytest-xdist, `PYTHONBREAKPOINT` unset, etc.).
3. Ask them to paste the `(Pdb)` session — typically they run `w` (where),
   `p <var>`, `pp <var>`, `l` (list), then `c` to continue.
4. Interpret the pasted output; iterate. Tell them to remove the `breakpoint()`
   when done (or you revert it via Edit).

For a script: `python -m pdb path/to/script.py arg1`
For a pytest test: `python -m pytest tests/foo.py::test_bar --pdb -p no:xdist -n 0`

## pdb quick reference (for interpreting pasted output / instructing the user)

| Command | Action |
|---|---|
| `h` / `h cmd` | help |
| `n` | next line (step over) |
| `s` | step into |
| `r` | return from current function |
| `c` | continue |
| `unt N` | continue until line N |
| `l` / `ll` | list source around current / full function |
| `w` | where (stack trace) |
| `u` / `d` | move up / down in the stack |
| `a` | print args of current function |
| `p expr` / `pp expr` | print / pretty-print expression |
| `display expr` | auto-print expr on every stop |
| `b file:line` / `b func` / `b file:line, cond` | set breakpoint (file:line / on entry / conditional) |
| `cl N` | clear breakpoint N |
| `tbreak file:line` | one-shot breakpoint |
| `!stmt` | execute arbitrary Python (assignments included) |
| `interact` | drop into full Python REPL in current scope (Ctrl+D to exit) |
| `q` | quit |

`interact` is the most powerful — the user can import anything, inspect complex
objects, call methods. Locals are read-only by default; `!x = 42` from `(Pdb)`
mutates.

## Common pitfalls

1. **`breakpoint()` / `python -m pdb` hangs in your Bash tool.** That's the PTY
   constraint — it's waiting for input you can't send. Use Mode A/B yourself, or
   Mode C (user runs it). Never launch bare pdb from Bash.

2. **pdb under pytest-xdist silently does nothing.** No prompt appears; the test
   just hangs. Always pass `-p no:xdist` (or `-n 0`) and run a single test when
   debugging.

3. **`breakpoint()` in CI / non-TTY contexts hangs the process.** Safe locally;
   never commit it. Add the `rg` grep above as a safety net before finishing.

4. **`PYTHONBREAKPOINT=0` disables all `breakpoint()` calls.** If a breakpoint
   isn't hitting for the user, have them check: `echo $PYTHONBREAKPOINT`.

5. **`debugpy.listen` blocks only if `wait_for_client()` is also called.**
   Without it, execution continues and the first breakpoint may fire before the
   client attaches.

6. **Attach-to-PID fails on hardened kernels.** `ptrace_scope=1` (Ubuntu default)
   allows only same-user ptrace of child processes. Workaround:
   `echo 0 | sudo tee /proc/sys/kernel/yama/ptrace_scope` (needs root) or launch
   the process under debugpy from the start.

7. **Threads.** pdb only debugs the current thread. For multithreaded code, use
   debugpy (thread-aware DAP) or `threading.settrace()` per thread.

8. **asyncio.** pdb works in coroutines but `await` inside pdb needs Python 3.13+,
   or `await` from `interact` mode on older versions. For 3.11/3.12, use
   `asyncio.run_coroutine_threadsafe` tricks or `!stmt`-based awaits via
   `asyncio.ensure_future`.

9. **Forking / multiprocessing.** pdb does not follow forks. Each child needs its
   own `breakpoint()` / `set_trace()`. Debug one process at a time.

## Verification

- [ ] Capture/instrumentation script ran and printed the suspect state (not hung)
- [ ] `rg` confirms no stray `breakpoint()` / `set_trace(` / `[DBG]` / `debugpy.listen` left in committed code
- [ ] If Mode C: the user confirmed the breakpoint hit and pasted real `(Pdb)` output (not "it should work")
- [ ] Root cause identified from the captured state, not guessed

## One-shot recipes

**"Why is this dict missing a key?"**
```python
# /tmp/cap.py — post-mortem
import traceback, sys
try:
    from app import cli; cli.main()
except Exception:
    traceback.print_exc()
    f = sys.exc_info()[2]
    while f: print(f.tb_frame.f_code.co_name, f.tb_lineno, {k:repr(v)[:80] for k,v in f.tb_frame.f_locals.items() if not k.startswith('__')}); f = f.tb_next
```

**"This test passes alone but fails in the suite."**
```bash
python -m pytest tests/ -x --pdb -p no:xdist -n 0   # hand off to user (Mode C)
```
It pdb-traps at the exact failing test after state has accumulated. The user
pastes `w` + `pp <suspect>`.

**"My async handler deadlocks."**
Tell the user to add, at handler entry:
```python
import remote_pdb; remote_pdb.set_trace(host="127.0.0.1", port=4444)
```
Trigger the handler, then `nc 127.0.0.1 4444` in their terminal. `w` shows the
suspended frame; `!import asyncio; asyncio.all_tasks()` shows what else is pending.

**"Post-mortem on a crash, no interaction."**
```bash
PYTHONFAULTHANDLER=1 python -m pdb -c continue path/to/entrypoint.py   # Mode C — user runs
```
On crash, pdb lands at the exception frame with full locals. (You can't drive it
yourself — hand off.)

## Related

Use `systematic-debugging` for the root-cause discipline (reproduce → isolate →
fix → verify) before reaching for a debugger. A debugger tells you *what* the
state is; it doesn't tell you *why*.
