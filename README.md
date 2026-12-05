# ⚡ PulseCheck

![CI Status](https://github.com/wisetiger9-hub/pulse-check/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Dependencies](https://img.shields.io/badge/Dependencies-Zero-brightgreen)

一个轻量级、零第三方依赖的 **高并发 HTTP/API 健康监测与延迟分析工具**。基于 Python 线程池并发探测，实时计算请求成功率、平均延迟与 **P95 尾部延迟**，支持终端报表与 JSON 结构化导出。

## ✨ 核心亮点

- **并发探测引擎**：基于 `ThreadPoolExecutor` 实现多线程并发压测，快速评估接口稳定性。
- **统计学指标输出**：自动汇总 `Success Rate`、`AVG`、`P95`、`MIN/MAX` 延迟，精准定位长尾卡顿。
- **CI/CD 持续集成**：内置单元测试与 GitHub Actions 自动化验证流水线。
- **零外部依赖**：纯标准库构建，无环境配置负担，跨平台开箱即用。

## 🚀 快速使用

```bash
# 克隆仓库
git clone https://github.com/wisetiger9-hub/pulse-check.git
cd pulse-check

# 同时监测多个接口（每个接口并发探测 10 次）
python pulse_check.py https://api.github.com https://www.google.com -n 10

# 导出为 JSON 格式（便于接入其他自动化脚本）
python pulse_check.py https://api.github.com --json
