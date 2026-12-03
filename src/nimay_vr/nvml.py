"""GPU-telemetri direkte fra NVIDIA NVML (nvml.dll).

Bruker NVML i stedet for å parse nvidia-smi: lavere overhead, ingen
prosessoppstart per måling, og tilgjengelig i alle driverversjoner.
Feiler mykt dersom NVML eller GPU mangler.
"""
from __future__ import annotations

import ctypes
from ctypes import byref, c_char_p, c_uint, c_ulonglong, c_void_p, POINTER, Structure
from dataclasses import asdict, dataclass

from .paths import NVML_DLL

NVML_SUCCESS = 0
NVML_TEMPERATURE_GPU = 0
NVML_CLOCK_SM = 0


class _Utilization(Structure):
    _fields_ = [("gpu", c_uint), ("memory", c_uint)]


class _Memory(Structure):
    _fields_ = [("total", c_ulonglong), ("free", c_ulonglong), ("used", c_ulonglong)]


@dataclass
class GpuSample:
    name: str | None = None
    gpu_util_pct: float | None = None
    mem_util_pct: float | None = None
    vram_total_mb: float | None = None
    vram_used_mb: float | None = None
    temp_c: float | None = None
    clock_sm_mhz: float | None = None
    power_w: float | None = None
    power_limit_w: float | None = None
    pstate: int | None = None
    fan_pct: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class Nvml:
    def __init__(self) -> None:
        self._dll = None
        self._handle = None
        self._name = None
        self.available = False
        self.error: str | None = None
        self._init()

    def _init(self) -> None:
        try:
            if not NVML_DLL.exists():
                raise FileNotFoundError(f"nvml.dll mangler: {NVML_DLL}")
            dll = ctypes.WinDLL(str(NVML_DLL))
            init = getattr(dll, "nvmlInit_v2", None) or getattr(dll, "nvmlInit", None)
            if init is None:
                raise AttributeError("nvmlInit mangler i nvml.dll")
            rc = init()
            if rc != NVML_SUCCESS:
                raise RuntimeError(f"nvmlInit returnerte {rc}")

            get_count = getattr(dll, "nvmlDeviceGetCount_v2", dll.nvmlDeviceGetCount)
            count = c_uint(0)
            get_count(byref(count))
            if count.value == 0:
                raise RuntimeError("Ingen NVIDIA-GPU funnet")

            get_handle = getattr(dll, "nvmlDeviceGetHandleByIndex_v2", dll.nvmlDeviceGetHandleByIndex)
            handle = c_void_p()
            get_handle(0, byref(handle))

            name_buf = ctypes.create_string_buffer(96)
            dll.nvmlDeviceGetName(handle, name_buf, c_uint(96))

            self._dll = dll
            self._handle = handle
            self._name = name_buf.value.decode("utf-8", "replace")
            self.available = True
        except Exception as exc:  # pragma: no cover - avhenger av maskinvare
            self.error = str(exc)
            self.available = False

    # -- hjelpere ---------------------------------------------------------------
    def _u32(self, fn_name: str, *args) -> float | None:
        try:
            fn = getattr(self._dll, fn_name)
            out = c_uint(0)
            if fn(*args, byref(out)) != NVML_SUCCESS:
                return None
            return float(out.value)
        except Exception:
            return None

    def sample(self) -> GpuSample:
        if not self.available:
            return GpuSample()
        s = GpuSample(name=self._name)
        try:
            util = _Utilization()
            if self._dll.nvmlDeviceGetUtilizationRates(self._handle, byref(util)) == NVML_SUCCESS:
                s.gpu_util_pct = float(util.gpu)
                s.mem_util_pct = float(util.memory)
        except Exception:
            pass
        try:
            mem = _Memory()
            if self._dll.nvmlDeviceGetMemoryInfo(self._handle, byref(mem)) == NVML_SUCCESS:
                s.vram_total_mb = round(mem.total / 1024 / 1024, 1)
                s.vram_used_mb = round(mem.used / 1024 / 1024, 1)
        except Exception:
            pass
        s.temp_c = self._u32("nvmlDeviceGetTemperature", self._handle, NVML_TEMPERATURE_GPU)
        s.clock_sm_mhz = self._u32("nvmlDeviceGetClockInfo", self._handle, NVML_CLOCK_SM)
        pwr = self._u32("nvmlDeviceGetPowerUsage", self._handle)
        s.power_w = round(pwr / 1000.0, 1) if pwr is not None else None
        lim = self._u32("nvmlDeviceGetEnforcedPowerLimit", self._handle)
        s.power_limit_w = round(lim / 1000.0, 1) if lim is not None else None
        ps = self._u32("nvmlDeviceGetPerformanceState", self._handle)
        s.pstate = int(ps) if ps is not None else None
        s.fan_pct = self._u32("nvmlDeviceGetFanSpeed", self._handle)
        return s

    def close(self) -> None:
        try:
            if self.available and self._dll is not None:
                self._dll.nvmlShutdown()
        except Exception:
            pass
        self.available = False


_singleton: Nvml | None = None


def get_nvml() -> Nvml:
    global _singleton
    if _singleton is None:
        _singleton = Nvml()
    return _singleton
