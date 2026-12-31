"""Read-only Linux telemetry, with identifiers omitted from exported values."""

import platform
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import psutil

NUMBER_FIELDS = {
    "cpu_cores",
    "cpu_percent",
    "load_1m",
    "ram_gib",
    "ram_percent",
    "swap_gib",
    "swap_percent",
    "disk_gib",
    "disk_percent",
    "temperature_c",
    "fan_rpm",
    "pcie_count",
    "network_up_count",
    "uptime_hours",
    "kernel_errors",
    "ecc_corrected",
    "ecc_uncorrected",
    "process_count",
}
TEXT_FIELDS = {"cpu_model", "kernel", "os", "smart_status"}
FIELDS = tuple(sorted(NUMBER_FIELDS | TEXT_FIELDS))


def optional_command(argv: list[str]) -> str:
    """Run a fixed read-only probe with a bounded duration."""
    if not shutil.which(argv[0]):
        raise FileNotFoundError(argv[0])
    result = subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
        timeout=5,
        errors="replace",
    )
    if result.returncode != 0:
        raise OSError(f"{argv[0]} status {result.returncode}")
    return result.stdout


def read_model() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.startswith(("model name", "Hardware")) and ":" in line:
            return line.split(":", 1)[1].strip()
    raise ValueError("CPU model unavailable")


def temperature() -> float:
    candidates = []
    for label, readings in psutil.sensors_temperatures().items():
        if label in {"coretemp", "k10temp", "cpu_thermal", "zenpower", "x86_pkg_temp"}:
            candidates.extend(item.current for item in readings)
    if not candidates:
        raise ValueError("No supported CPU temperature readings")
    return max(candidates)


def fan_speed() -> float:
    readings = [
        entry.current for group in psutil.sensors_fans().values() for entry in group
    ]
    if not readings:
        raise ValueError("No fan readings")
    return min(readings)


def sum_edac(filename: str) -> int:
    paths = list(Path("/sys/devices/system/edac/mc").glob(f"mc[0-9]*/{filename}"))
    if not paths:
        raise FileNotFoundError("EDAC counters unavailable")
    return sum(int(path.read_text()) for path in paths)


def kernel_error_count() -> int:
    output = optional_command(
        [
            "journalctl",
            "--dmesg",
            "--boot=0",
            "--priority=err",
            "--lines=100",
            "--no-pager",
            "--output=cat",
        ]
    )
    if not output.strip() or output.strip() == "-- No entries --":
        # Empty user-visible journals cannot establish absence of kernel errors.
        raise ValueError("No visible kernel error entries")
    return len(output.splitlines())


def smart(device: str) -> str:
    if not re.fullmatch(r"/dev/(?:sd[a-z]+|nvme[0-9]+n[0-9]+)", device):
        raise ValueError("Unsupported SMART device path")
    if not shutil.which("smartctl"):
        raise FileNotFoundError("smartctl")
    result = subprocess.run(
        ["smartctl", "-H", device],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=5,
        check=False,
    )
    for line in result.stdout.splitlines():
        if line.startswith(
            (
                "SMART overall-health self-assessment test result:",
                "SMART Health Status:",
            )
        ):
            if line.endswith(("PASSED", "OK")) and result.returncode == 0:
                return "PASS"
            if "FAILED" in line or result.returncode & 8:
                return "FAIL"
    raise ValueError("Drive did not return a recognized SMART status")


def collect(disk: Path, smart_device: str | None = None) -> dict:
    if platform.system() != "Linux":
        raise ValueError("Live mode requires Linux")
    gib = 1024**3
    probes: dict[str, Callable] = {
        "cpu_model": read_model,
        "cpu_cores": psutil.cpu_count,
        "cpu_percent": lambda: psutil.cpu_percent(interval=0.2),
        "load_1m": lambda: psutil.getloadavg()[0],
        "ram_gib": lambda: round(psutil.virtual_memory().total / gib, 2),
        "ram_percent": lambda: psutil.virtual_memory().percent,
        "swap_gib": lambda: round(psutil.swap_memory().total / gib, 2),
        "swap_percent": lambda: psutil.swap_memory().percent,
        "disk_gib": lambda: round(psutil.disk_usage(disk).total / gib, 2),
        "disk_percent": lambda: psutil.disk_usage(disk).percent,
        "temperature_c": temperature,
        "fan_rpm": fan_speed,
        "pcie_count": lambda: len(list(Path("/sys/bus/pci/devices").iterdir())),
        "network_up_count": lambda: sum(
            stat.isup for stat in psutil.net_if_stats().values()
        ),
        "kernel": platform.release,
        "os": lambda: platform.freedesktop_os_release().get("PRETTY_NAME"),
        "uptime_hours": lambda: round((time.time() - psutil.boot_time()) / 3600, 2),
        "kernel_errors": kernel_error_count,
        "ecc_corrected": lambda: sum_edac("ce_count"),
        "ecc_uncorrected": lambda: sum_edac("ue_count"),
        "process_count": lambda: len(psutil.pids()),
    }
    if smart_device:
        probes["smart_status"] = lambda: smart(smart_device)
    values = {}
    unavailable = {}
    for key, probe in probes.items():
        try:
            value = probe()
            if value is None:
                raise ValueError("unavailable")
            values[key] = value
        except (
            OSError,
            psutil.Error,
            ValueError,
            NotImplementedError,
            subprocess.TimeoutExpired,
        ):
            unavailable[key] = "Probe unavailable, inaccessible or timed out"
    return {"values": values, "unavailable": unavailable}
