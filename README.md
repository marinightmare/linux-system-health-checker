# Linux System Health Checker

A read-only Python snapshot utility for Linux bring-up and validation. It produces a browser dashboard plus CSV and JSON evidence. Part of David Chu's hardware validation portfolio. AI-assisted development.

- [English hiring brief](docs/Linux_System_Health_Checker_Portfolio.pdf)
- [Engineering guide](docs/engineering.md) · [Test evidence](docs/test-results.md)
- [繁體中文操作與面試指南](README.zh-TW.md) · [LinkedIn copy](docs/linkedin.md)
- [Offline demo report](reports/demo/index.html) · [CSV evidence](reports/demo/report.csv)

## Run

Python 3.11+. Offline mode runs without a Linux host. Live mode requires Linux.

```bash
python -m pip install .
linux-health --demo examples/server-demo.json --thresholds examples/thresholds.json --out out/demo
linux-health --out out/live
```

Open the resulting `index.html`. Compare a previous JSON report with `--compare out/demo/report.json` when both runs use the same mode. Use `--samples 3 --interval 10` to record periodic snapshots under numbered directories. The CLI returns 0 when collection completes, including reports with failing thresholds, and 2 for a processing error.

## Checks and evidence

Inventory includes CPU and load, memory/swap, filesystem capacity, PCI topology count, up-interface count, boot age, kernel, OS and process count. Supported CPU temperature sensors, fans, EDAC, kernel error lines and SMART are optional. `--smart-device /dev/sda` enables a read-only `smartctl -H` query if permitted. No elevation or network scan is performed. Journal reporting counts visible error lines from the current boot up to 100 and returns UNKNOWN when nothing is visible.

PASS/WARNING/FAIL reflect configured numeric limits or a reported SMART status. INFO is inventory. UNKNOWN is missing/unavailable evidence. SKIP is a probe omitted by choice. The Linux workspace smoke test demonstrates live basic metrics. Physical fan, ECC and SMART behavior depends on host capabilities.

For Docker, use `docker build -t linux-health .` then bind a writable output directory and run `docker run --rm -v "$PWD/out:/out" linux-health --demo examples/server-demo.json --out /out`. A host user's UID/GID may be passed with `--user` to ensure write access. Container measurements have limited host visibility.

```bash
python -m pip install '.[dev]'
python -m ruff check .
python -m pytest --cov=linuxhealth
```
