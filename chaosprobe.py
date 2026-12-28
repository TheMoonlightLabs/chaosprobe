#!/usr/bin/env python3
"""chaosprobe: Zero-dependency HTTP/API chaos & reliability stress-tester."""

import argparse
import concurrent.futures
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = math.ceil((p / 100.0) * len(sorted_vals)) - 1
    idx = max(0, min(idx, len(sorted_vals) - 1))
    return round(sorted_vals[idx], 2)


def _send_request(url: str, method: str = "GET", body: bytes | None = None,
                  headers: dict[str, str] | None = None, timeout: float = 5.0) -> dict:
    hdrs = {"User-Agent": "chaosprobe/0.1", **(headers or {})}
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(4096)
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {"status": resp.status, "latency_ms": dt_ms, "error": None}
    except urllib.error.HTTPError as e:
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {"status": e.code, "latency_ms": dt_ms, "error": None}
    except Exception as e:
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {"status": 0, "latency_ms": dt_ms, "error": str(e)}


def run_edge_fuzz(url: str, timeout: float) -> dict:
    cases = [
        ("malformed_json_post", "POST", b"{bad_json:", {"Content-Type": "application/json"}),
        ("oversized_query", "GET", None, {}),
        ("unicode_null_query", "GET", None, {}),
        ("method_put", "PUT", b"{}", {"Content-Type": "application/json"}),
        ("method_delete", "DELETE", None, {}),
        ("method_options", "OPTIONS", None, {}),
    ]
    results = []
    five_xx = 0
    net_errors = 0

    for name, method, body, hdrs in cases:
        target = url
        if name == "oversized_query":
            sep = "&" if "?" in url else "?"
            target = f"{url}{sep}fuzz={'A' * 2048}"
        elif name == "unicode_null_query":
            sep = "&" if "?" in url else "?"
            target = f"{url}{sep}q=%00%F0%9F%92%A5"

        res = _send_request(target, method=method, body=body, headers=hdrs, timeout=timeout)
        if res["status"] >= 500:
            five_xx += 1
        if res["status"] == 0:
            net_errors += 1
        results.append({"case": name, **res})

    return {
        "total_cases": len(cases),
        "five_xx_count": five_xx,
        "network_errors": net_errors,
        "cases": results,
    }


def run_burst_load(url: str, requests_n: int, concurrency: int, timeout: float) -> dict:
    if requests_n < 1:
        raise ValueError(f"requests_n must be >= 1, got {requests_n}")
    if concurrency < 1:
        raise ValueError(f"concurrency must be >= 1, got {concurrency}")
    latencies = []
    status_counts: dict[str, int] = {}
    errors = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_send_request, url, "GET", None, None, timeout) for _ in range(requests_n)]
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            latencies.append(res["latency_ms"])
            key = str(res["status"])
            status_counts[key] = status_counts.get(key, 0) + 1
            if res["status"] == 0 or res["status"] >= 500:
                errors += 1

    latencies.sort()
    error_rate = round(errors / requests_n, 4) if requests_n else 0.0
    return {
        "requests": requests_n,
        "concurrency": concurrency,
        "error_count": errors,
        "error_rate": error_rate,
        "status_counts": status_counts,
        "latency_ms": {
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "p99": _percentile(latencies, 99),
            "max": round(latencies[-1], 2) if latencies else 0.0,
        },
    }


def evaluate_sla(edge: dict, burst: dict, max_p95_ms: float, max_error_rate: float) -> dict:
    reasons = []
    if edge["five_xx_count"] > 0:
        reasons.append(f"edge_fuzz 5xx_count={edge['five_xx_count']} (>0)")
    if edge["network_errors"] > 0:
        reasons.append(f"edge_fuzz network_errors={edge['network_errors']} (>0)")
    if burst["error_rate"] > max_error_rate:
        reasons.append(f"burst error_rate={burst['error_rate']} (>{max_error_rate})")
    if burst["latency_ms"]["p95"] > max_p95_ms:
        reasons.append(f"burst p95={burst['latency_ms']['p95']}ms (>{max_p95_ms}ms)")
    return {
        "verdict": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
    }


def _validate_probe_args(url: str, requests_n: int, concurrency: int, timeout: float,
                         max_p95_ms: float, max_error_rate: float) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"url must be a valid http/https URL, got {url!r}")
    if requests_n < 1:
        raise ValueError(f"requests_n must be >= 1, got {requests_n}")
    if concurrency < 1:
        raise ValueError(f"concurrency must be >= 1, got {concurrency}")
    if timeout <= 0:
        raise ValueError(f"timeout must be > 0, got {timeout}")
    if max_p95_ms < 0:
        raise ValueError(f"max_p95_ms must be >= 0, got {max_p95_ms}")
    if not (0.0 <= max_error_rate <= 1.0):
        raise ValueError(f"max_error_rate must be in [0.0, 1.0], got {max_error_rate}")


def probe(url: str, requests_n: int = 20, concurrency: int = 10, timeout: float = 5.0,
          max_p95_ms: float = 1000.0, max_error_rate: float = 0.05) -> dict:
    _validate_probe_args(url, requests_n, concurrency, timeout, max_p95_ms, max_error_rate)
    edge = run_edge_fuzz(url, timeout)
    burst = run_burst_load(url, requests_n, concurrency, timeout)
    sla = evaluate_sla(edge, burst, max_p95_ms, max_error_rate)
    return {
        "target_url": url,
        "edge_fuzz": edge,
        "burst_load": burst,
        "sla": sla,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="chaosprobe — Live-Endpoint Chaos & Reliability Auditor")
    parser.add_argument("--url", required=True, help="Target HTTP/HTTPS URL")
    parser.add_argument("--requests", type=int, default=20, help="Burst request count (default: 20)")
    parser.add_argument("--concurrency", type=int, default=10, help="Burst concurrency (default: 10)")
    parser.add_argument("--timeout", type=float, default=5.0, help="Request timeout seconds (default: 5.0)")
    parser.add_argument("--max-p95-ms", type=float, default=1000.0, help="SLA max p95 latency ms (default: 1000)")
    parser.add_argument("--max-error-rate", type=float, default=0.05, help="SLA max error rate (default: 0.05)")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    report = probe(
        url=args.url,
        requests_n=args.requests,
        concurrency=args.concurrency,
        timeout=args.timeout,
        max_p95_ms=args.max_p95_ms,
        max_error_rate=args.max_error_rate,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        lat = report["burst_load"]["latency_ms"]
        print(f"# chaosprobe Report: {report['target_url']}")
        print(f"- **SLA Verdict:** `{report['sla']['verdict']}`")
        if report["sla"]["reasons"]:
            print(f"- **Failures:** {', '.join(report['sla']['reasons'])}")
        print(f"- **Edge Fuzz:** {report['edge_fuzz']['total_cases']} cases | 5xx={report['edge_fuzz']['five_xx_count']} | net_err={report['edge_fuzz']['network_errors']}")
        print(f"- **Burst Load:** {report['burst_load']['requests']} reqs @ c={report['burst_load']['concurrency']} | err_rate={report['burst_load']['error_rate']} | p50={lat['p50']}ms p95={lat['p95']}ms p99={lat['p99']}ms")
        print(f"- **Status Codes:** {report['burst_load']['status_counts']}")

    return 0 if report["sla"]["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
