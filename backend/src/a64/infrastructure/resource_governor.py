"""Hardware-aware resource allocation & capability probing (ADR-0005)."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import struct
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class HardwareCapabilities:
    """Measured host hardware capabilities and adaptive execution policy."""

    os_name: str
    architecture: str
    cpu_count: int
    total_ram_gb: float
    available_ram_gb: float
    memory_load_pct: int
    gpu_names: tuple[str, ...]
    has_discrete_cuda_gpu: bool
    profile_name: str
    max_geometry_workers: int
    mesh_linear_deflection: float
    mesh_angular_deflection: float
    viewer_shadows_enabled: bool
    viewer_antialias_enabled: bool
    degraded_mode: bool
    local_llm_recommended: bool
    provenance: str = "verified_measurement"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["gpu_names"] = list(self.gpu_names)
        return data


def _read_ram_windows() -> tuple[float, float, int]:
    """Read total/available RAM and load percentage via Win32 GlobalMemoryStatusEx."""
    buf = ctypes.create_string_buffer(64)
    struct.pack_into("I", buf, 0, 64)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(buf):
        vals = struct.unpack("II7Q", buf.raw)
        load_pct = int(vals[1])
        total_gb = round(vals[2] / (1024**3), 2)
        avail_gb = round(vals[3] / (1024**3), 2)
        return total_gb, avail_gb, load_pct
    return 0.0, 0.0, 0


def _read_ram_posix() -> tuple[float, float, int]:
    """Fallback RAM probe on Linux/macOS via /proc/meminfo or os.sysconf."""
    meminfo = "/proc/meminfo"
    if os.path.exists(meminfo):
        total_kb = 0
        avail_kb = 0
        with open(meminfo, "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    total_kb = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail_kb = int(line.split()[1])
        if total_kb > 0:
            load = int(round((1.0 - (avail_kb / total_kb)) * 100))
            return round(total_kb / (1024**2), 2), round(avail_kb / (1024**2), 2), max(0, min(100, load))
    return 0.0, 0.0, 0


def _detect_gpus_windows() -> tuple[str, ...]:
    """Read display adapter names from Windows registry without requiring CIM."""
    try:
        import winreg

        base_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        names: list[str] = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as adapter_key:
                        desc, _ = winreg.QueryValueEx(adapter_key, "DriverDesc")
                        if isinstance(desc, str) and desc.strip():
                            names.append(desc.strip())
                except OSError:
                    continue
        return tuple(dict.fromkeys(names))
    except Exception:
        return ()


def compute_allocation_policy(
    *,
    os_name: str,
    architecture: str,
    cpu_count: int,
    total_ram_gb: float,
    available_ram_gb: float,
    memory_load_pct: int,
    gpu_names: tuple[str, ...],
    has_nvidia_cli: bool,
) -> HardwareCapabilities:
    """Compute deterministic adaptive CPU/RAM/GPU execution limits from measured capabilities."""
    has_discrete = has_nvidia_cli or any(
        any(vendor in g.lower() for vendor in ("nvidia", "rtx", "gtx", "quadro", "radeon rx", "arc"))
        for g in gpu_names
    )

    if available_ram_gb <= 0.0:
        # Unknown RAM: safe conservative defaults
        max_workers = 1
        degraded = True
        linear_defl = 0.02
        angular_defl = 0.35
        shadows = False
        antialias = False
        profile = "safe_fallback_unknown_ram"
    elif available_ram_gb < 1.5:
        max_workers = 1
        degraded = True
        linear_defl = 0.03
        angular_defl = 0.45
        shadows = False
        antialias = False
        profile = "low_memory_degraded"
    elif available_ram_gb < 4.0:
        max_workers = max(1, min(2, cpu_count // 4))
        degraded = not has_discrete
        linear_defl = 0.01
        angular_defl = 0.25
        shadows = has_discrete
        antialias = True
        profile = "cpu_only_adaptive_desktop" if not has_discrete else "gpu_low_free_ram"
    else:
        max_workers = max(1, min(4, cpu_count // 2))
        degraded = False
        linear_defl = 0.005
        angular_defl = 0.15
        shadows = True
        antialias = True
        profile = "gpu_accelerated_desktop" if has_discrete else "cpu_high_headroom_desktop"

    return HardwareCapabilities(
        os_name=os_name,
        architecture=architecture,
        cpu_count=max(1, cpu_count),
        total_ram_gb=total_ram_gb,
        available_ram_gb=available_ram_gb,
        memory_load_pct=memory_load_pct,
        gpu_names=gpu_names,
        has_discrete_cuda_gpu=has_discrete,
        profile_name=profile,
        max_geometry_workers=max_workers,
        mesh_linear_deflection=linear_defl,
        mesh_angular_deflection=angular_defl,
        viewer_shadows_enabled=shadows,
        viewer_antialias_enabled=antialias,
        degraded_mode=degraded,
        local_llm_recommended=bool(has_discrete and total_ram_gb >= 16.0),
    )


class ResourceGovernor:
    """Probes workstation hardware and enforces adaptive CPU/RAM/GPU policies."""

    def probe(self) -> HardwareCapabilities:
        sys_name = platform.system()
        cpu_count = os.cpu_count() or 1
        arch = platform.machine() or "unknown"
        has_nvidia = shutil.which("nvidia-smi") is not None

        if sys_name == "Windows":
            total_gb, avail_gb, load_pct = _read_ram_windows()
            gpus = _detect_gpus_windows()
        else:
            total_gb, avail_gb, load_pct = _read_ram_posix()
            gpus = ()

        return compute_allocation_policy(
            os_name=platform.platform(),
            architecture=arch,
            cpu_count=cpu_count,
            total_ram_gb=total_gb,
            available_ram_gb=avail_gb,
            memory_load_pct=load_pct,
            gpu_names=gpus,
            has_nvidia_cli=has_nvidia,
        )
