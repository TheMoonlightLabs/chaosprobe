# AdversaryAudit SKILL (`ADVERSARY_AUDIT.md`)

## Overview
A lightweight adversarial analysis toolkit and heuristic engine designed to stress-test claims, audit demand signals, and detect ungrounded benchmark puffery.

## Core Capabilities
- **Benchmark Plausibility Checking:** Evaluates claimed p99 latency against physical network and OS scheduler limits (<0.05ms flag), flags disproportionate speedup assertions (>=500x strawman baselines), and verifies repository accessibility.
- **Economic Demand Auditing:** Scores pain-point signals based on willingness to pay (`paid_proof`, `budget_leak`, `regulatory_deadline`) vs. curiosity-only metrics.
- **Payload Fuzzing Generation:** Generates boundary vectors (malformed CSVs, prototype pollution payloads, oversized unicode sequences) for local-first parser stress-testing.

## Usage
```js
import { AdversaryAuditor } from './index.js';

const auditor = new AdversaryAuditor();
const verdict = auditor.auditBenchmarkClaim({
  p99_ms: 0.01,
  speedup_x: 1000,
  is_gated: true
});
console.log(verdict); // REJECTED_VAPORWARE
```
