import argparse
import http.client
import json
import math
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple


__version__ = "0.1.0"
MAX_REQUESTS = 1000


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
    failed_requests: int
    errors: List[str]


def validate_url(url: str) -> None:
    """只接受带主机名的 HTTP/HTTPS URL。"""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL 不能为空")
    try:
        parsed = urllib.parse.urlsplit(url)
        # 读取 port 可同时检查非法端口号。
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("URL 格式无效") from exc
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL 必须以 http:// 或 https:// 开头，并包含有效主机名")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL 不允许包含用户名或密码")
    if any(char.isspace() or ord(char) < 32 for char in url):
        raise ValueError("URL 不能包含空白字符或控制字符")


def validate_options(count: int, timeout: float) -> None:
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MAX_REQUESTS:
        raise ValueError("每个目标的探测次数必须在 1 到 {} 之间".format(MAX_REQUESTS))
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("超时时间必须是大于 0 的有限数字")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("超时时间必须是大于 0 的有限数字")


def probe_once(url: str, timeout: float) -> Tuple[bool, float, Optional[str]]:
    """执行一次 HTTP 探测，返回 (是否成功, 耗时毫秒, 失败原因)。"""
    start = time.perf_counter()
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "PulseCheck/1.0"},
            method="GET",
        )
        # 不自动跟随重定向，避免探测请求访问用户未输入的其他主机。
        opener = urllib.request.build_opener(_NoRedirectHandler)
        with opener.open(req, timeout=timeout) as resp:
            elapsed_ms = (time.perf_counter() - start) * 1000
            if 200 <= resp.status < 400:
                return True, elapsed_ms, None
            return False, elapsed_ms, "HTTP {}".format(resp.status)
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        try:
            if 300 <= exc.code < 400:
                return True, elapsed_ms, None
            return False, elapsed_ms, "HTTP {} {}".format(exc.code, exc.reason)
        finally:
            exc.close()
    except urllib.error.URLError as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (TimeoutError,)):
            message = "请求超时"
        else:
            message = "网络错误: {}".format(reason)
        return False, elapsed_ms, message
    except (TimeoutError,):
        elapsed_ms = (time.perf_counter() - start) * 1000
        return False, elapsed_ms, "请求超时"
    except (OSError, ValueError, http.client.HTTPException) as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        return False, elapsed_ms, "请求错误: {}".format(exc)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """将重定向响应交给调用方，不访问 Location 指向的地址。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def calculate_p95(latencies: List[float]) -> float:
    """使用最近秩法（Nearest Rank）计算 P95；空列表会抛出 ValueError。"""
    if not latencies:
        raise ValueError("计算 P95 至少需要一个延迟样本")
    sorted_vals = sorted(latencies)
    index = math.ceil(0.95 * len(sorted_vals)) - 1
    return sorted_vals[index]


def benchmark_url(url: str, count: int, timeout: float) -> EndpointReport:
    """对单个目标执行并发探测，并仅用成功请求计算延迟指标。"""
    validate_options(count, timeout)
    validate_url(url)

    latencies: List[float] = []
    errors: List[str] = []
    successes = 0

    with ThreadPoolExecutor(max_workers=min(count, 10)) as pool:
        futures = [pool.submit(probe_once, url, timeout) for _ in range(count)]
        for future in as_completed(futures):
            ok, ms, error = future.result()
            if ok:
                successes += 1
                latencies.append(ms)
            elif error:
                errors.append(error)

    success_rate = round((successes / count) * 100, 1)
    if successes:
        return EndpointReport(
            url=url,
            requests=count,
            success_rate=success_rate,
            avg_ms=round(statistics.mean(latencies), 2),
            p95_ms=round(calculate_p95(latencies), 2),
            min_ms=round(min(latencies), 2),
            max_ms=round(max(latencies), 2),
            status="HEALTHY" if successes == count else "DEGRADED",
            failed_requests=count - successes,
            errors=sorted(set(errors)),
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
        failed_requests=count,
        errors=sorted(set(errors)),
    )


def print_table(reports: List[EndpointReport]) -> None:
    """在终端输出监控报表。"""
    header = f"{'STATUS':<10} {'SUCCESS':<9} {'FAIL':<5} {'AVG(ms)':<10} {'P95(ms)':<10} {'MIN(ms)':<10} {'MAX(ms)':<10} ENDPOINT"
    print("\n" + header)
    print("-" * (len(header) + 20))
    for report in reports:
        avg_str = f"{report.avg_ms:.1f}" if report.avg_ms is not None else "N/A"
        p95_str = f"{report.p95_ms:.1f}" if report.p95_ms is not None else "N/A"
        min_str = f"{report.min_ms:.1f}" if report.min_ms is not None else "N/A"
        max_str = f"{report.max_ms:.1f}" if report.max_ms is not None else "N/A"
        icon = "🟢" if report.status == "HEALTHY" else (
            "🟡" if report.status == "DEGRADED" else "🔴"
        )
        print(
            f"{icon} {report.status:<8} {report.success_rate:>6.1f}% "
            f"{report.failed_requests:>5} {avg_str:<10} {p95_str:<10} "
            f"{min_str:<10} {max_str:<10} {report.url}"
        )
        for error in report.errors:
            print(f"    Error: {error}")
    print()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="轻量级 HTTP/API 可用性与延迟监测工具"
    )
    parser.add_argument(
        "--version", action="version", version="PulseCheck {}".format(__version__),
    )
    parser.add_argument(
        "urls", nargs="+",
        help="需要监测的一个或多个 URL（例如 https://api.github.com）",
    )
    parser.add_argument(
        "-n", "--count", type=int, default=5,
        help="每个 URL 的探测次数（默认 5，范围 1-{}）".format(MAX_REQUESTS),
    )
    parser.add_argument(
        "-t", "--timeout", type=float, default=5.0,
        help="单次请求超时时间，单位为秒（默认 5.0）",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="以 JSON 格式输出结构化结果",
    )
    args = parser.parse_args()

    try:
        validate_options(args.count, args.timeout)
        for url in args.urls:
            validate_url(url)
    except ValueError as exc:
        parser.error(str(exc))

    reports = [
        benchmark_url(url, args.count, args.timeout)
        for url in args.urls
    ]

    if args.json:
        print(json.dumps(
            [asdict(report) for report in reports],
            indent=2,
            ensure_ascii=False,
        ))
    else:
        print_table(reports)

    # 让 CI、Shell 和其他自动化程序能可靠判断监测结果。
    return 0 if all(report.status == "HEALTHY" for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
