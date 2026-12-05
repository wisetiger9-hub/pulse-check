# PulseCheck

**Lightweight HTTP/API health and latency checks from your terminal.**

> Release: `0.1.0` · Project maturity: early release (Alpha) · Runtime dependencies: none

PulseCheck helps developers and operators run explicit, bounded HTTP/HTTPS checks against endpoints they own or are authorized to test. It reports reachability, success rate and response-header latency in a terminal table or JSON. It is designed for quick diagnostics and simple automation—not as a replacement for an always-on monitoring platform.

![CI Status](https://github.com/wisetiger9-hub/pulse-check/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Dependencies](https://img.shields.io/badge/Dependencies-Zero-brightgreen)

PulseCheck 是一个轻量级、零第三方依赖的 **HTTP/API 可用性与延迟监测工具**。它使用 Python 标准库和线程池，对一个或多个 HTTP/HTTPS 地址执行并发探测，并输出成功率、平均延迟、P95、最小/最大延迟以及失败原因。延迟从收到 HTTP 响应头时计量，不代表完整响应正文下载时间。

## 适用场景

- 发布前快速检查 API 或网站是否可访问。
- 在脚本或 CI 任务中执行有限次数的健康探测。
- 对多个明确指定的端点进行基础延迟比较。

## 功能特点

- **并发探测**：每个目标可执行 1–1000 次请求，最多同时运行 10 个探测任务；设置上限可避免意外创建过多任务。
- **关键指标**：显示成功率、失败次数、平均延迟、P95、最小延迟和最大延迟。
- **计时范围**：延迟计时到收到 HTTP 响应头为止，不包含完整响应正文的下载时间。
- **失败原因**：报告 HTTP 错误、网络错误和超时信息。
- **重定向边界**：不自动跟随 3xx 重定向，避免请求访问原始 URL 以外的地址；收到 3xx 响应仍视为目标已响应。
- **JSON 输出**：使用 `--json` 输出结构化数据，方便其他脚本读取。
- **零第三方依赖**：仅使用 Python 标准库。

## 环境要求

- Python 3.10 或更高版本（CI 自动测试覆盖 Python 3.10–3.13）
- 可访问目标 HTTP/HTTPS 服务的网络连接

## 快速开始

克隆项目：

```bash
git clone https://github.com/wisetiger9-hub/pulse-check.git
cd pulse-check
```

安装为命令行工具（需要 Python 3.10+ 和 pip）：

```bash
python -m pip install .
pulse-check --version
pulse-check https://api.github.com
```

也可以不安装，直接运行脚本：

监测一个网站：

```bash
python pulse_check.py https://api.github.com
```

同时监测多个目标，每个目标执行 10 次探测：

```bash
python pulse_check.py https://api.github.com https://www.google.com -n 10
```

设置超时时间为 3 秒：

```bash
python pulse_check.py https://api.github.com -n 5 -t 3
```

输出 JSON：

```bash
python pulse_check.py https://api.github.com --json
```

JSON 输出是一个数组，每个目标对应一个对象，字段包括 `url`、`requests`、`success_rate`、`avg_ms`、`p95_ms`、`min_ms`、`max_ms`、`status`、`failed_requests` 和 `errors`。无成功请求时，延迟字段为 JSON 的 `null`。示例（数值仅用于说明格式，并非实测结果）：

```json
[
  {
    "url": "https://api.example.com/health",
    "requests": 5,
    "success_rate": 80.0,
    "avg_ms": 42.18,
    "p95_ms": 51.7,
    "min_ms": 35.2,
    "max_ms": 51.7,
    "status": "DEGRADED",
    "failed_requests": 1,
    "errors": ["请求超时"]
  }
]
```

## 输出指标说明

| 指标 | 含义 |
| --- | --- |
| STATUS | `HEALTHY`：全部请求成功；`DEGRADED`：部分成功；`DOWN`：全部失败 |
| SUCCESS | 成功请求占总请求数的百分比 |
| FAIL | 失败请求数 |
| AVG | 成功请求的平均响应时间，单位毫秒 |
| P95 | 成功请求延迟的第 95 百分位数，单位毫秒 |
| MIN / MAX | 成功请求中的最小/最大响应时间 |

**P95 计算方式：** 使用最近秩法（Nearest Rank）。先将成功请求的延迟从小到大排序，再取排序后第 `ceil(0.95 × 样本数)` 个值（从 1 开始计数）。例如 10 个样本时，P95 是第 10 个值。没有成功请求时，延迟指标显示为 `null`（JSON）或 `N/A`（终端）。

失败请求不会计入 AVG、P95、MIN 和 MAX，但会计入成功率和失败次数，并在可用时显示失败原因。命令行退出码为 `0` 表示所有目标均为 `HEALTHY`，退出码为 `1` 表示至少一个目标为 `DEGRADED` 或 `DOWN`；参数错误由命令行解析器以退出码 `2` 报告。

## 参数说明

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `urls` | 无 | 一个或多个 HTTP/HTTPS 地址 |
| `-n, --count` | 5 | 每个目标的探测次数，范围为 1–1000，避免意外排入过多任务 |
| `-t, --timeout` | 5.0 | 每次请求超时秒数，必须大于 0 |
| `--json` | 关闭 | 输出 JSON 格式结果 |

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 所有目标均为 `HEALTHY` |
| `1` | 至少一个目标为 `DEGRADED` 或 `DOWN` |
| `2` | 命令行参数或输入校验错误 |

可使用 `pulse-check --version` 查看版本，使用 `pulse-check --help` 查看完整参数。

## 运行测试

测试包含模拟网络错误的单元测试，以及仅绑定本机回环地址（127.0.0.1）的真实 HTTP 集成测试；不会访问公网目标。

在项目根目录执行：

```bash
python -m unittest discover -s tests -v
```

GitHub Actions 会在向 `main` 分支推送代码或提交 Pull Request 时自动运行测试。

## 项目成熟度与已知限制

当前版本为 `0.1.0 Alpha`。它具备可安装 CLI、基础探测、JSON 输出和自动化测试，但尚未提供持续调度、历史指标存储、告警通知、Web 控制台、用户/团队管理、SLA 报表或企业级支持。尚未进行第三方专业安全审计，也未完成跨平台和大规模负载验证。因此，不应将此版本宣传为经过全面验证的成熟商业监控平台，也不建议未经自身验收就用于关键生产环境。

## 项目范围与注意事项

PulseCheck 适合轻量级可用性检查和基础延迟观察，不是专业压力测试工具，也不提供持续后台监控、历史数据存储或告警服务。请只对你拥有或获准测试的服务进行探测，并合理设置请求次数和频率。工具只请求你明确提供的 HTTP/HTTPS URL，不进行端口扫描或主机发现；URL 不允许嵌入用户名或密码，也不会自动跟随重定向。

## 贡献与安全问题

欢迎通过 Pull Request 提交修复或改进。提交前请先运行上面的测试命令，并在变更说明中写明修改内容、测试方式及可能影响。安全问题请优先通过 GitHub 仓库提供的私密漏洞报告渠道联系维护者（如果该仓库已启用）；在未确认修复前，请不要公开发布可被直接利用的细节。请勿提交真实凭据、令牌或个人数据。

更多说明见 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [SECURITY.md](SECURITY.md)。

## License

本项目采用 [MIT License](LICENSE)。
