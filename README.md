# PulseCheck

**Lightweight HTTP/API availability and latency checks from your terminal.**

> Release: `0.2.0` · Project maturity: Alpha · Runtime dependencies: none

PulseCheck is a small command-line utility for checking explicitly supplied HTTP/HTTPS endpoints that you own or are authorized to test. It reports reachability, success rate, response-header latency, and failure reasons. Results can be viewed in the terminal or exported as JSON/CSV.

![CI Status](https://github.com/wisetiger9-hub/pulse-check/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Dependencies](https://img.shields.io/badge/Runtime%20Dependencies-Zero-brightgreen)

## Features

- Bounded concurrent HTTP/HTTPS checks (1–1000 requests per endpoint; at most 10 concurrent requests per endpoint).
- Success rate, failure count, average/P95/minimum/maximum latency, and distinct error reasons.
- Read multiple explicitly listed endpoints from a UTF-8 text file.
- Export reports to JSON or Excel-friendly CSV (UTF-8 with BOM).
- Configure the exact HTTP status codes considered successful.
- Does not automatically follow redirects, scan ports, discover hosts, or contact destinations not explicitly supplied.
- Uses only the Python standard library at runtime.

Latency is measured until response headers are received; it does not measure the time required to download the complete response body.

## Requirements and installation

- Python 3.10 or newer.
- Network access to the endpoints you explicitly provide.

Clone and install:

```bash
git clone https://github.com/wisetiger9-hub/pulse-check.git
cd pulse-check
python -m pip install .
pulse-check --help
```

You can also run the script without installing:

```bash
python pulse_check.py --help
```

## Quick start

Check one or more endpoints:

```bash
pulse-check https://api.example.com/health https://status.example.com
```

Run 10 checks per endpoint with a 3-second timeout:

```bash
pulse-check https://api.example.com/health -n 10 -t 3
```

### Load endpoints from a text file

Create `urls.txt`, with one URL per line. Blank lines and lines beginning with `#` are ignored.

```text
# Production health endpoints
https://api.example.com/health
https://status.example.com
http://127.0.0.1:8000/ready
```

Run:

```bash
pulse-check -f urls.txt
```

Use either positional URLs or `-f/--file`; do not combine both input methods. Every non-comment line is validated before any network request starts.

### Export CSV for Excel

```bash
pulse-check -f urls.txt --csv
```

By default, the report is written to `pulsecheck-report.csv` in the current directory. Choose a path explicitly:

```bash
pulse-check -f urls.txt --csv reports/health-check.csv
```

The CSV uses UTF-8 with a byte-order mark (BOM) to improve compatibility with desktop Excel. It includes URL, request count, success rate, latency statistics, status, failed request count, and error reasons.

### Export JSON

```bash
pulse-check -f urls.txt --json
```

JSON output is an array with one object per endpoint. Latency fields are `null` when no request succeeds.

### Configure accepted HTTP status codes

By default, HTTP status codes 200–399 are considered successful, preserving the existing behavior. To require exact status codes, provide a comma-separated allowlist:

```bash
pulse-check https://api.example.com/resource --expected-status 200,201
```

With this option, only the listed codes count as successful. For example, a 204 response is not accepted unless `204` is included. Valid codes are 100–599. Redirects are still not followed; a redirect response only counts as successful if its status code is in the configured allowlist.

## Metrics and exit codes

| Metric | Meaning |
| --- | --- |
| `HEALTHY` | Every probe succeeded |
| `DEGRADED` | Some probes succeeded and some failed |
| `DOWN` | Every probe failed |
| `SUCCESS` | Successful probes as a percentage of all probes |
| `FAIL` | Number of failed probes |
| `AVG` | Mean latency of successful probes, in milliseconds |
| `P95` | 95th-percentile latency of successful probes, using the Nearest Rank method |
| `MIN / MAX` | Minimum and maximum latency among successful probes |

Failed requests count toward success rate and failure totals but are excluded from latency statistics. P95 uses the nearest-rank rule: sort successful latency samples and select sample number `ceil(0.95 × n)`, counting from 1.

| Exit code | Meaning |
| --- | --- |
| `0` | Every endpoint is HEALTHY |
| `1` | At least one endpoint is DEGRADED or DOWN |
| `2` | Invalid command-line arguments or input |

## Options

| Option | Default | Description |
| --- | --- | --- |
| `urls` | — | One or more explicit HTTP/HTTPS URLs |
| `-f, --file FILE` | — | Read URLs from a UTF-8 text file |
| `-n, --count N` | `5` | Number of probes per endpoint (1–1000) |
| `-t, --timeout SECONDS` | `5.0` | Positive per-request timeout |
| `--json` | Off | Print structured JSON |
| `--csv [FILE]` | `pulsecheck-report.csv` when used | Export a CSV report |
| `--expected-status CODES` | `200–399` | Exact comma-separated accepted status codes |
| `--version` | — | Print the installed version |
| `--help` | — | Show command help |

## Tests

Run the test suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

Tests use mocks and a local HTTP server bound only to `127.0.0.1`; they do not probe public services. GitHub Actions tests supported Python versions 3.10–3.13 and verifies the installed CLI entry point.

## Scope and responsible use

PulseCheck is for lightweight diagnostics, not professional load testing or a continuously running monitoring platform. It does not provide scheduling, historical storage, alerting, a web dashboard, or enterprise support. It has not undergone an independent security audit or large-scale load validation; do not represent it as a fully validated production monitoring service.

Only check systems you own or are explicitly authorized to test. Use reasonable request counts and timeouts. PulseCheck contacts only the HTTP/HTTPS URLs you explicitly provide; it does not perform port scanning, host discovery, or automatic redirect following. URLs containing embedded usernames or passwords are rejected.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
