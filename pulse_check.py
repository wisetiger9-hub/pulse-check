import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple


@dataclass
class EndpointReport:
    url: str
    requests: int
    success_rate: float
    avg_ms: Optional[float]
    p95_ms: Optional[float]
    min_ms: Optional[float]
    max_ms: Optional[float]
    status: str


def probe_once(url: str, timeout: float) -> Tuple[bool, float]:
    """单次 HTTP 探测，返回 (是否成功, 耗时毫秒)"""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PulseCheck/1.0 (+https://github.com)"},
        method="GET",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed_ms = (time.perf_counter() - start) * 1000
            return 200 <= resp.status < 400, elapsed_ms
    except (urllib.error.URLError, TimeoutError, OSError):
        elapsed_ms = (time.perf_counter() - start) * 1000
        return False, elapsed_ms


def calculate_p95(latencies: List[float]) -> float:
    """计算 P95 尾部延迟"""
    if len(latencies) == 1:
        return latencies[0]
    sorted_vals = sorted(latencies)
    index = int(0.95 * (len(sorted_vals) - 1))
    return sorted_vals[index]


def benchmark_url(url: str, count: int, timeout: float) -> EndpointReport:
    """对单个目标执行多次并发探测并汇总统计指标"""
    latencies: List[float] = []
    successes = 0

    with ThreadPoolExecutor(max_workers=min(count, 10)) as pool:
        futures = [pool.submit(probe_once, url, timeout) for _ in range(count)]
        for future in as_completed(futures):
            ok, ms = future.result()
            if ok:
                successes += 1
                latencies.append(ms)

    success_rate = round((successes / count) * 100, 1)
    if latencies:
        return EndpointReport(
            url=url,
            requests=count,
            success_rate=success_rate,
            avg_ms=round(statistics.mean(latencies), 2),
            p95_ms=round(calculate_p95(latencies), 2),
            min_ms=round(min(latencies), 2),
            max_ms=round(max(latencies), 2),
            status="HEALTHY" if success_rate == 100.0 else "DEGRADED",
        )

    return EndpointReport(
        url=url,
        requests=count,
        success_rate=0.0,
        avg_ms=None,
        p95_ms=None,
        min_ms=None,
        max_ms=None,
        status="DOWN",
    )


def print_table(reports: List[EndpointReport]) -> None:
    """在终端输出对齐的监控报表"""
    header = f"{'STATUS':<10} {'SUCCESS':<9} {'AVG(ms)':<10} {'P95(ms)':<10} {'ENDPOINT'}"
    print("\n" + header)
    print("-" * len(header) + "-" * 25)
    for r in reports:
        avg_str = f"{r.avg_ms:.1f}" if r.avg_ms is not None else "N/A"
        p95_str = f"{r.p95_ms:.1f}" if r.p95_ms is not None else "N/A"
        icon = "🟢" if r.status == "HEALTHY" else ("🟡" if r.status == "DEGRADED" else "🔴")
        print(f"{icon} {r.status:<8} {r.success_rate:>6.1f}%   {avg_str:<10} {p95_str:<10} {r.url}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="高并发网站/API 延迟监测与统计分析工具")
    parser.add_argument("urls", nargs="+", help="需要监测的一个或多个 URL（如 https://api.github.com）")
    parser.add_argument("-n", "--count", type=int, default=5, help="每个 URL 的并发探测次数（默认 5）")
    parser.add_argument("-t", "--timeout", type=float, default=5.0, help="单次请求超时时间/秒（默认 5.0）")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结构化结果")
    args = parser.parse_args()

    reports = [benchmark_url(url, args.count, args.timeout) for url in args.urls]

    if args.json:
        print(json.dumps([asdict(r) for r in reports], indent=2, ensure_ascii=False))
    else:
        print_table(reports)


if __name__ == "__main__":
    main()
