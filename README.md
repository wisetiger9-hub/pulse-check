# ⚡ PulseCheck

![CI Status](https://github.com/wisetiger9-hub/pulse-check/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Dependencies](https://img.shields.io/badge/Dependencies-Zero-brightgreen)

PulseCheck 是一个轻量级、零第三方依赖的 **HTTP/API 可用性与延迟监测工具**。它使用 Python 标准库和线程池，对一个或多个 HTTP/HTTPS 地址执行并发探测，并输出成功率、平均延迟、P95、最小/最大延迟以及失败原因。延迟从收到 HTTP 响应头时计量，不代表完整响应正文下载时间。

## 功能特点

- **并发探测**：每个目标可执行多次请求，最多同时运行 10 个探测任务。
- **关键指标**：显示成功率、失败次数、平均延迟、P95、最小延迟和最大延迟。
- **计时范围**：延迟计时到收到 HTTP 响应头为止，不包含完整响应正文的下载时间。
- **失败原因**：报告 HTTP 错误、网络错误和超时信息。
- **重定向边界**：不自动跟随 3xx 重定向，避免请求访问原始 URL 以外的地址；收到 3xx 响应仍视为目标已响应。
- **JSON 输出**：使用 `--json` 输出结构化数据，方便其他脚本读取。
- **零第三方依赖**：仅使用 Python 标准库。

## 环境要求

- Python 3.8 或更高版本（CI 自动测试覆盖 Python 3.10–3.13）
- 可访问目标 HTTP/HTTPS 服务的网络连接

## 快速开始

克隆项目：

```bash
git clone https://github.com/wisetiger9-hub/pulse-check.git
cd pulse-check
```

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

失败请求不会计入 AVG、P95、MIN 和 MAX，但会计入成功率和失败次数，并在可用时显示失败原因。

## 参数说明

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `urls` | 无 | 一个或多个 HTTP/HTTPS 地址 |
| `-n, --count` | 5 | 每个目标的探测次数，必须大于 0 |
| `-t, --timeout` | 5.0 | 每次请求超时秒数，必须大于 0 |
| `--json` | 关闭 | 输出 JSON 格式结果 |

## 运行测试

测试包含模拟网络错误的单元测试，以及仅绑定本机回环地址（127.0.0.1）的真实 HTTP 集成测试；不会访问公网目标。

在项目根目录执行：

```bash
python -m unittest discover -s tests -v
```

GitHub Actions 会在向 `main` 分支推送代码或提交 Pull Request 时自动运行测试。

## 项目范围与注意事项

PulseCheck 适合轻量级可用性检查和基础延迟观察，不是专业压力测试工具，也不提供持续后台监控、历史数据存储或告警服务。请只对你拥有或获准测试的服务进行探测，并合理设置请求次数和频率。工具只请求你明确提供的 HTTP/HTTPS URL，不进行端口扫描或主机发现；URL 不允许嵌入用户名或密码，也不会自动跟随重定向。

## License

本项目采用 [MIT License](LICENSE)。
