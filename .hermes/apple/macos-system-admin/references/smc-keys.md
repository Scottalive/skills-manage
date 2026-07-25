# SMC Key Catalog — Apple Silicon MacBook Pro

Discovered via `smc -l` on a MacBook Pro (Apple Silicon, 2023-ish). 
Keys that returned "no data": `CH0B`, `CH0C`, `CH0I`, `BCLM` — these are Intel-only keys.
Keys that fail on read: `CH0J` (`e00002c1`).

## Charging Control Keys (ACTIONABLE)

| Key | Type | Raw (hex) | Interpreted | Writable? | Notes |
|-----|------|-----------|-------------|-----------|-------|
| **`CHTE`** | ui32 | `00 00 00 00` | **Charging ALLOWED** | **YES** | Tahoe mode charge toggle. Write `01000000` to STOP charging, `00000000` to ALLOW. |
| `CHIE` | hex | `00` | Adapter normal | YES | Companion to CHTE on Tahoe systems. May need `08` for force-discharge. |
| `CBCL` | ui32 | `00 00 00 00` | 0 = no limit | **NO** | Write fails `e00002bc` on Apple Silicon. DO NOT USE. |

## Battery & Charging Keys (READ-ONLY DIAGNOSTIC)

| Key | Type | Raw (hex) | Interpreted | Notes |
|-----|------|-----------|-------------|-------|
| `CBCL` | ui32 | `00 00 00 00` | 0 = no limit | READ-ONLY on Apple Silicon. Always 0. |
| `CH0D` | hex | `0e 00 00 00` | Charging enabled? | 0e=14, may be charging state |
| `CH0E` | hex | `00 x8` | All zeros | Charge control status |
| `CH0H` | ui64 | all zeros | Unknown | |
| `CH0V` | ui32 | `c7 33 00 00` | 3342008320 | Unknown, large value |
| `CHBI` | ui32 | `8e 0a 00 00` | 2383020032 | Charge bypass indicator? |
| `CH0D` | hex | `0e 00 00 00` | Charging enabled? | 0e=14, may be charging state |
| `CH0E` | hex | `00 x8` | All zeros | Charge control status |
| `CH0V` | ui32 | `c7 33 00 00` | 3342008320 | Unknown, large value |
| `CHBI` | ui32 | `8e 0a 00 00` | 2383020032 | Charge bypass indicator? |
| `B0AC` | si16 | `81 0a` | 33034 | Battery current/power |
| `B0AV` | ui16 | `ca 33` | 51763 | Battery voltage (mV?) |
| `B0CM` | ui8 | `64` | **100** | Max charge capacity % |
| `B0CT` | ui16 | `1f 00` | 7936 | Battery design capacity (mAh?) |
| `B0DC` | ui16 | `69 18` | 26904 | Discharge count? |
| `B0FC` | ui16 | `43 18` | 17176 | Full charge capacity (mAh?) |
| `B0NC` | ui16 | `db 18` | 56088 | Nominal charge? |

## Charger/Adapter Keys

| Key | Type | Raw | Meaning |
|-----|------|-----|---------|
| `AC-I` | ui16 | `01 90` | 400 — input current? |
| `AC-N` | ui8 | `04` | Adapter connected status |
| `AC-W` | si8 | `04` | Watts? 4W idle |
| `ACLM` | ui32 | `00 x4` | 0 — adapter charge limit (always 0) |
| `ACDI` | ui16 | `3e 0d` | 15885 — design input? |
| `ACPK` | ui8 | `00` | Power kill status |

## Thermal Keys (sample)

| Key | Type | Raw | Celsius |
|-----|------|-----|---------|
| `TB0T` | — | — | Battery temp |
| `TC0P` | — | — | CPU proximity temp |

## Key Discovery Notes

- **Apple Silicon SMC keys are a subset of Intel Mac keys** — many keys return "no data" or are absent
- **Reading is unprivileged on Apple Silicon** — `smc -l` works without sudo (unlike some Intel Macs)
- **`CBCL` is the Apple Silicon charge limit key** — replaces `BCLM` from Intel Macs
- Setting `CBCL` to a value below current charge % should stop charging (to be verified with `sudo smc -k CBCL -w <pct>`)
- `CH0D` might also control charging on/off independently of the limit percentage

## Source

Session date: 2026-05-06
Machine: MacBook Pro, Apple Silicon (arm64)
Tool: smc binary from https://github.com/actuallymentor/battery (dist/smc)
