"""Summary statistics and value formatting shown in the desktop."""

from __future__ import annotations

from datetime import timedelta

import pytest

from dockvit.desktop import formatting as fmt
from dockvit.desktop.statistics import percent_of, summarize_containers, summarize_gpus
from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.monitoring import GpuDeviceStats


def _container(name: str, **fields) -> ContainerInfo:
    return ContainerInfo(docker_id=name, name=name, image="img", **fields)


def test_container_allocation_counts_running_containers_only() -> None:
    stats = summarize_containers(
        [
            _container("a", status="running", cpu_cores=16, memory_limit="64g"),
            _container("b", status="running", expiry_state=ExpiryState.EXPIRED),
            _container("c", status="exited", cpu_cores=8, memory_limit="32g"),
        ]
    )
    assert (stats.total, stats.running, stats.stopped, stats.expiring) == (3, 2, 1, 1)
    assert (stats.cpu_allocated, stats.ram_allocated_gb) == (16, 64)
    assert (stats.without_cpu_limit, stats.without_ram_limit) == (1, 1)


def test_gpu_summary_totals_and_hottest_device() -> None:
    def gpu(index: str, utilization: float, temperature: float) -> GpuDeviceStats:
        return GpuDeviceStats(
            index=index,
            name="H100",
            utilization_percent=utilization,
            memory_used_mb=1000,
            memory_total_mb=80000,
            temperature_c=temperature,
            power_draw_w=100,
            power_limit_w=700,
        )

    stats = summarize_gpus([gpu("0", 60, 58), gpu("1", 20, 41)])
    assert stats is not None
    assert stats.average_utilization == 40
    assert (stats.memory_used_mb, stats.power_limit_w) == (2000, 1400)
    assert stats.hottest.temperature_c == 58
    assert summarize_gpus([]) is None


def test_percent_of_handles_an_empty_whole() -> None:
    assert percent_of(1, 4) == 25
    assert percent_of(1, 0) == 0


@pytest.mark.parametrize(
    ("actual", "expected"),
    [
        (fmt.format_relative_days(0), "today"),
        (fmt.format_relative_days(-1), "1 day ago"),
        (fmt.format_relative_days(4), "in 4 days"),
        (fmt.format_duration(timedelta(minutes=1)), "1 min 0 s"),
        (fmt.format_duration(90000), "1 d 1 h"),
        (fmt.format_mb(0), "0 MB"),
        (fmt.format_mb(28416), "27.8 GB"),
        (fmt.format_rate(2048), "2.0 KB/s"),
        (fmt.format_memory_spec("64g"), "64 GB"),
        (fmt.format_cores(1), "1 core"),
        (fmt.format_gpu("all"), "All GPUs"),
        (fmt.format_gpu(None), fmt.EMPTY),
        (fmt.humanize("gpu_id"), "GPU ID"),
    ],
)
def test_formatting(actual: str, expected: str) -> None:
    assert actual == expected


def test_tooltip_escapes_untrusted_markup() -> None:
    assert "<b>" not in fmt.plain_tooltip("<b>x</b>")
