import argparse
import csv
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
from pathlib import Path
from typing import List, Optional, Tuple


__version__ = "0.2.0"
MAX_REQUESTS = 1000
DEFAULT_EXPECTED_STATUSES = tuple(range(200, 400))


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


def parse_expected_statuses(value: Optional[str]) -> Tuple[int, ...]:
    """解析逗号分隔的精确 HTTP 状态码；未指定时沿用 200–399。"""
    if value is None:
        return DEFAULT_EXPECTED_STATUSES
    try:
        codes = tuple(sorted({int(part.strip()) for part in value.split(",")}))
    except (TypeError, ValueError) as exc:
        raise ValueError("状态码必须是逗号分隔的整数，例如 200,201") from exc
    if not codes or any(code < 100 or code > 599 for code in codes):
        raise ValueError("HTTP 状态码必须在 100 到 599 之间")
    return codes


def load_urls_file(path: str) -> List[str]:
    """从 UTF-8 文本文件读取明确列出的 URL；空行和 # 注释行会被忽略。"""
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ValueError("无法读取 URL 文件 {!r}: {}".format(path, exc)) from exc
    urls = []
    for line_number, raw_line in enumerate(lines, start=1):
        url = raw_line.strip()
        if not url or url.startswith("#"):
            continue
        try:
            validate_url(url)
        except ValueError as exc:
            raise ValueError("URL 文件第 {} 行无效: {}".format(line_number, exc)) from exc
        urls.append(url)
    if not urls:
        raise ValueError("URL 文件中没有可用的 URL")
    return urls


def probe_once(
    url: str,
    timeout: float,
    expected_statuses: Tuple[int, ...] = DEFAULT_EXPECTED_STATUSES,
) -> Tuple[bool, float, Optional[str]]:
    """执行一次 HTTP 探测；仅将配置中明确接受的状态码视为成功。"""
    start = time.perf_counter()
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "PulseCheck/0.2.0"},
            method="GET",
        )
        # 不自动跟随重定向，避免请求访问用户未明确提供的其他地址。
        opener = urllib.request.build_opener(_NoRedirectHandler)
        with opener.open(req, timeout=timeout) as resp:
            elapsed_ms = (time.perf_counter() - start) * 1000
            if resp.status in expected_statuses:
                return True, elapsed_ms, None
            return False, elapsed_ms, "HTTP {}（未在预期状态码中）".format(resp.status)
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        try:
            if exc.code in expected_statuses:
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
    except TimeoutError:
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


def benchmark_url(
    url: str,
    count: int,
    timeout: float,
    expected_statuses: Tuple[int, ...] = DEFAULT_EXPECTED_STATUSES,
) -> EndpointReport:
    """对单个目标执行有界并发探测，并仅用成功请求计算延迟指标。"""
    validate_options(count, timeout)
    validate_url(url)
    if not expected_statuses or any(
        isinstance(code, bool) or not isinstance(code, int) or not 100 <= code <= 599
        for code in expected_statuses
    ):
        raise ValueError("预期 HTTP 状态码必须是 100 到 599 之间的整数")

    latencies: List[float] = []
    errors: List[str] = []
    successes = 0

    with ThreadPoolExecutor(max_workers=min(count, 10)) as pool:
        futures = [
            pool.submit(probe_once, url, timeout, expected_statuses)
            for _ in range(count)
        ]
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
    print("\\n" + header)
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
            print("    Error: {}".format(error))
    print()


def export_csv(reports: List[EndpointReport], path: str) -> None:
    """导出 UTF-8 BOM CSV，便于 Excel 正确识别中文。"""
    fieldnames = [
        "url", "requests", "success_rate", "avg_ms", "p95_ms",
        "min_ms", "max_ms", "status", "failed_requests", "errors",
    ]
    with open(path, "w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        for report in reports:
            row = asdict(report)
            row["errors"] = " | ".join(report.errors)
            writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="轻量级 HTTP/API 可用性与延迟监测工具"
    )
    parser.add_argument(
        "--version", action="version", version="PulseCheck {}".format(__version__),
    )
    parser.add_argument(
        "urls", nargs="*",
        help="需要监测的一个或多个 URL（例如 https://api.github.com）",
    )
    parser.add_argument(
        "-f", "--file",
        help="从 UTF-8 文本文件批量读取 URL（每行一个，支持 # 注释）",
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
    parser.add_argument(
        "--csv", nargs="?", const="pulsecheck-report.csv", metavar="FILE",
        help="导出 CSV 报告（默认文件名 pulsecheck-report.csv）",
    )
    parser.add_argument(
        "--expected-status",
        help="成功状态码白名单，逗号分隔，例如 200,201；默认接受 200–399",
    )
    args = parser.parse_args()

    try:
        validate_options(args.count, args.timeout)
        expected_statuses = parse_expected_statuses(args.expected_status)
        if args.file and args.urls:
            raise ValueError("请使用位置参数 URL 或 -f/--file，不能同时指定")
        urls = load_urls_file(args.file) if args.file else args.urls
        if not urls:
            raise ValueError("请至少提供一个 URL，或使用 -f/--file 指定 URL 文件")
        for url in urls:
            validate_url(url)
    except ValueError as exc:
        parser.error(str(exc))

    reports = [
        benchmark_url(url, args.count, args.timeout, expected_statuses)
        for url in urls
    ]

    if args.json:
        print(json.dumps(
            [asdict(report) for report in reports],
            indent=2,
            ensure_ascii=False,
        ))
    else:
        print_table(reports)

    if args.csv:
        try:
            export_csv(reports, args.csv)
        except OSError as exc:
            parser.error("无法写入 CSV 文件: {}".format(exc))
        print("CSV report saved to: {}".format(args.csv))

    return 0 if all(report.status == "HEALTHY" for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
