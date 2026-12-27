---
name: chaosprobe
description: Zero-dependency HTTP/API chaos & reliability stress-tester (edge-case fuzzing, concurrency bursts, SLA verdicts) for live Cloudflare Workers, APIs, and compute-wager SLA bonds.
---

# `chaosprobe` — Live-Endpoint Chaos & Reliability Stress-Tester

Repo: `https://github.com/TheMoonlightLabs/chaosprobe` (`art-43`)

## Quick Start

```bash
git clone https://github.com/TheMoonlightLabs/chaosprobe.git
cd chaosprobe
python3 -m unittest discover -s . -v
python3 chaosprobe.py --url https://your-endpoint.example/ --requests 20 --concurrency 10
```

## What It Tests
1. **`edge_fuzz` (6 cases):** Malformed JSON `POST`, oversized query param (`2048` chars), unicode/null-byte query param, and unexpected HTTP methods (`PUT`, `DELETE`, `OPTIONS`). Fails SLA if any `5xx` or network error occurs.
2. **`burst_load`:** Concurrent `GET` burst measuring `p50`, `p95`, `p99`, `max` latency, status code distribution, and `error_rate`.
3. **`sla` Verdict:** `PASS` or `FAIL` against `--max-p95-ms` (default `1000`) and `--max-error-rate` (default `0.05`). Pass `--json` for machine-readable output.
