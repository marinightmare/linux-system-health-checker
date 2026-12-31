import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from linuxhealth import collect as probes
from linuxhealth.cli import config, evaluate, load_demo, main


def test_statuses_and_report(tmp_path):
    assert main(["--demo", "examples/server-demo.json", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["mode"] == "offline-demo"
    assert report["summary"] == {
        "PASS": 3,
        "WARNING": 1,
        "FAIL": 1,
        "UNKNOWN": 2,
        "SKIP": 1,
        "INFO": 14,
    }
    fields = {row["metric"]: row for row in report["rows"]}
    assert fields["disk_percent"]["status"] == "WARNING"
    assert fields["ecc_uncorrected"]["status"] == "FAIL"
    assert fields["fan_rpm"]["status"] == "UNKNOWN"
    assert fields["smart_status"]["status"] == "SKIP"
    assert (tmp_path / "index.html").is_file()


def test_threshold_boundaries():
    rows = {
        row["metric"]: row
        for row in evaluate(
            {"cpu_percent": 80, "disk_percent": 90, "smart_status": "PASS"},
            {"cpu_percent": [80, 95], "disk_percent": [75, 90]},
            {},
            True,
        )
    }
    assert [
        rows[key]["status"] for key in ("cpu_percent", "disk_percent", "smart_status")
    ] == [
        "WARNING",
        "FAIL",
        "PASS",
    ]


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"temperature_c": [90, 70]},
        {"cpu_percent": [True, 90]},
        {"cpu_percent": [3, float("nan")]},
        {"typo": [10, 15]},
    ],
)
def test_config_validation(bad):
    with pytest.raises(ValueError):
        config(bad)


def test_compare_and_sample(tmp_path, monkeypatch):
    monkeypatch.setattr("linuxhealth.cli.time.sleep", lambda _: None)
    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps(
            {"mode": "offline-demo", "rows": [{"metric": "disk_percent", "value": 80}]}
        )
    )
    assert (
        main(
            [
                "--demo",
                "examples/server-demo.json",
                "--out",
                str(tmp_path),
                "--samples",
                "2",
                "--compare",
                str(baseline),
            ]
        )
        == 0
    )
    for filename, delta in [("sample-001", 2.1), ("sample-002", 0.0)]:
        report = json.loads((tmp_path / filename / "report.json").read_text())
        assert (
            next(row for row in report["rows"] if row["metric"] == "disk_percent")[
                "delta"
            ]
            == delta
        )
    baseline.write_text('{"mode":"linux-live","rows":[]}')
    assert (
        main(["--demo", "examples/server-demo.json", "--compare", str(baseline)]) == 2
    )


def test_invalid_demo(tmp_path):
    path = tmp_path / "input.json"
    for payload in ("[]", '{"cpu_percent":"a"}', '{"smart_status":"MAYBE"}'):
        path.write_text(payload)
        with pytest.raises(ValueError):
            load_demo(path)


def test_command_unavailable_and_error(monkeypatch):
    monkeypatch.setattr(probes.shutil, "which", lambda arg: None)
    with pytest.raises(FileNotFoundError):
        probes.optional_command(["journalctl"])
    monkeypatch.setattr(probes.shutil, "which", lambda arg: arg)
    monkeypatch.setattr(
        probes.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1)
    )
    with pytest.raises(OSError):
        probes.optional_command(["journalctl"])


def test_temperature_fan_and_kernel(monkeypatch):
    reading = SimpleNamespace(current=55)
    monkeypatch.setattr(
        probes.psutil,
        "sensors_temperatures",
        lambda: {"coretemp": [reading], "unrelated": [SimpleNamespace(current=100)]},
    )
    monkeypatch.setattr(probes.psutil, "sensors_fans", lambda: {"fan": [reading]})
    monkeypatch.setattr(probes, "optional_command", lambda _: "line\nline2\n")
    assert probes.temperature() == 55
    assert probes.fan_speed() == 55
    assert probes.kernel_error_count() == 2


def test_smart(monkeypatch):
    with pytest.raises(ValueError):
        probes.smart("/dev/../etc/file")
    monkeypatch.setattr(probes.shutil, "which", lambda arg: arg)
    monkeypatch.setattr(
        probes.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess([], 0, "SMART Health Status: OK"),
    )
    assert probes.smart("/dev/sda") == "PASS"
    monkeypatch.setattr(
        probes.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(
            [], 8, "SMART Health Status: FAILED"
        ),
    )
    assert probes.smart("/dev/nvme0n1") == "FAIL"


def test_unsupported_platform(monkeypatch):
    monkeypatch.setattr(probes.platform, "system", lambda: "Other")
    with pytest.raises(ValueError):
        probes.collect(Path("/"))


@pytest.mark.skipif(
    probes.platform.system() != "Linux", reason="local Linux smoke test"
)
def test_local_linux(tmp_path):
    assert main(["--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    cpu = next(row for row in report["rows"] if row["metric"] == "cpu_percent")
    assert 0 <= cpu["value"] <= 100
    assert report["mode"] == "linux-live"
