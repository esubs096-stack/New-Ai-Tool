"""Tests for hardware-aware ResourceGovernor (TC-T0-12)."""

from a64.infrastructure.resource_governor import ResourceGovernor, compute_allocation_policy


def test_real_host_probe_returns_valid_measurements() -> None:
    caps = ResourceGovernor().probe()
    assert caps.cpu_count >= 1
    assert caps.total_ram_gb > 0
    assert caps.provenance == "verified_measurement"
    assert caps.max_geometry_workers >= 1


def test_low_memory_triggers_degraded_cpu_profile() -> None:
    caps = compute_allocation_policy(
        os_name="Windows",
        architecture="AMD64",
        cpu_count=12,
        total_ram_gb=16.0,
        available_ram_gb=1.1,
        memory_load_pct=93,
        gpu_names=("Intel(R) Iris(R) Xe Graphics",),
        has_nvidia_cli=False,
    )
    assert caps.degraded_mode is True
    assert caps.profile_name == "low_memory_degraded"
    assert caps.max_geometry_workers == 1
    assert caps.viewer_shadows_enabled is False
    assert caps.local_llm_recommended is False


def test_cpu_only_adaptive_desktop_profile() -> None:
    caps = compute_allocation_policy(
        os_name="Windows",
        architecture="AMD64",
        cpu_count=12,
        total_ram_gb=15.69,
        available_ram_gb=2.44,
        memory_load_pct=84,
        gpu_names=("Intel(R) Iris(R) Xe Graphics",),
        has_nvidia_cli=False,
    )
    assert caps.profile_name == "cpu_only_adaptive_desktop"
    assert caps.has_discrete_cuda_gpu is False
    assert caps.max_geometry_workers == 2
    assert caps.degraded_mode is True


def test_gpu_accelerated_profile_enabled_when_discrete_gpu_and_ram_available() -> None:
    caps = compute_allocation_policy(
        os_name="Linux",
        architecture="x86_64",
        cpu_count=16,
        total_ram_gb=32.0,
        available_ram_gb=18.0,
        memory_load_pct=44,
        gpu_names=("NVIDIA GeForce RTX 4070",),
        has_nvidia_cli=True,
    )
    assert caps.profile_name == "gpu_accelerated_desktop"
    assert caps.has_discrete_cuda_gpu is True
    assert caps.degraded_mode is False
    assert caps.viewer_shadows_enabled is True
    assert caps.local_llm_recommended is True
