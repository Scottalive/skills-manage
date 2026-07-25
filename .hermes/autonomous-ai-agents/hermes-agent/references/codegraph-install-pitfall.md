# CodeGraph install YAML bug

`codegraph install -y` writes MCP config to `~/.hermes/config.yaml` but has an indentation bug in `platform_toolsets`.

## The bug

When adding `mcp-codegraph` to the CLI toolsets list, the write operation mangles indentation:

```yaml
# BROKEN — what codegraph install writes:
platform_toolsets:
  cli:
    - mcp-codegraph
  - hermes-cli       # ← wrong indent! same level as "cli:", not under it

# CORRECT:
platform_toolsets:
  cli:
    - mcp-codegraph
    - hermes-cli     # ← +4 spaces, under "cli:"
```

## Impact

YAML parser rejects the file. Hermes Gateway starts, parses config, fails silently with exit code 0, launchd KeepAlive doesn't restart → gateway permanently down with no visible error.

## Fix

After running `codegraph install -y`, immediately validate and fix:

```bash
python3 -c "import yaml; yaml.safe_load(open('$HOME/.hermes/config.yaml')); print('YAML OK')"
```

If it fails, fix the indentation so `- hermes-cli` (and any other platform lists that got shifted) are indented +2 spaces relative to their parent platform key.

## Detection

If gateway appears healthy (launchd shows loaded + running) but no messages get responses, check:

```bash
tail -5 ~/.hermes/logs/gateway.error.log
# Look for: "Failed to load config: while parsing a block mapping"
```
