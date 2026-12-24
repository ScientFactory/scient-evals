"""Report local evaluation hardware without collecting host or device identifiers."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess


def command(*args):
    """An unavailable or slow probe should leave a gap, never abort a trial."""
    try:
        result = subprocess.run(args, capture_output=True, timeout=15, check=True)
        return result.stdout.decode("utf-8", errors="replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def object_from(text):
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def number(value):
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return int(value)
    return None


def label(value):
    if isinstance(value, str) and value.strip():
        return " ".join(value.split())[:160]
    return None


def gpu(name, cores=None, dedicated=None):
    return dict(name=name, cores=cores, dedicated_memory_bytes=dedicated)


def windows(info):
    # AdapterRAM is a 32-bit value and can represent shared graphics memory.
    script = """
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $cpu = @(Get-CimInstance Win32_Processor)
    $os = Get-CimInstance Win32_OperatingSystem
    @{
        cpu = $cpu[0].Name
        cores = ($cpu | Measure-Object NumberOfCores -Sum).Sum
        installed = (Get-CimInstance Win32_PhysicalMemory | Measure-Object Capacity -Sum).Sum
        visibleKiB = $os.TotalVisibleMemorySize
        freeKiB = $os.FreePhysicalMemory
        gpu = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })
    } | ConvertTo-Json -Compress
    """
    data = object_from(command("powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                               "-Command", script))
    info["cpu"] = label(data.get("cpu"))
    info["physical_cores"] = number(data.get("cores")) or None
    info["installed_ram_bytes"] = number(data.get("installed")) or None
    for src, dest in (("visibleKiB", "ram_bytes"), ("freeKiB", "free_ram_bytes")):
        value = number(data.get(src))
        if value is not None:
            info[dest] = value * 1024
    names = data.get("gpu")
    if isinstance(names, list):
        info["gpus"] = [gpu(label(name)) for name in names if label(name)]


def macos(info):
    def sysctl(key):
        return command("/usr/sbin/sysctl", "-n", key)

    info["cpu"] = label(sysctl("machdep.cpu.brand_string"))
    info["physical_cores"] = number(sysctl("hw.physicalcpu"))
    info["logical_cpus"] = number(sysctl("hw.logicalcpu")) or info["logical_cpus"]
    info["ram_bytes"] = info["installed_ram_bytes"] = number(sysctl("hw.memsize"))
    # A translated Python interpreter can report x86_64 on Apple silicon.
    if sysctl("hw.optional.arm64") == "1" or info["architecture"] == "arm64":
        info.update(architecture="arm64", unified_memory=True)
    stats = command("/usr/bin/vm_stat")
    size = re.search(r"page size of (\d{1,8}) bytes", stats)
    free = re.search(r"Pages free:\s+(\d{1,20})", stats)
    if free and size:
        info["free_ram_bytes"] = int(free[1]) * int(size[1])
    devices = object_from(command("/usr/sbin/system_profiler", "SPDisplaysDataType",
                                  "-json")).get("SPDisplaysDataType")
    if isinstance(devices, list):
        for device in devices:
            if isinstance(device, dict):
                name = label(device.get("sppci_model")) or label(device.get("_name"))
                if name:
                    info["gpus"].append(gpu(name, number(device.get("sppci_cores"))))


def nvidia(info):
    if not any("nvidia" in g["name"].lower() for g in info["gpus"]):
        return
    rows = command("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits")
    remaining = list(info["gpus"])
    for line in rows.splitlines():
        name, _, mib = line.rpartition(",")
        for device in remaining:
            if device["name"] == label(name) and number(mib.strip()):
                device["dedicated_memory_bytes"] = int(mib) * 1024**2
                remaining.remove(device)
                break


def detect(folder="."):
    system = platform.system()
    version = platform.version() if system == "Windows" else platform.release()
    if system == "Darwin":
        version = platform.mac_ver()[0] or None
    info = dict(schema=1, os=system, os_version=version, architecture=platform.machine(), cpu=None,
                physical_cores=None, logical_cpus=os.cpu_count(), gpus=[], unified_memory=None,
                installed_ram_bytes=None, ram_bytes=None, free_ram_bytes=None,
                disk_free_bytes=None)
    if system == "Windows":
        windows(info)
        nvidia(info)
    elif system == "Darwin":
        macos(info)
    try:
        info["disk_free_bytes"] = shutil.disk_usage(folder).free
    except OSError:
        pass
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write a new JSON file instead of stdout")
    args = parser.parse_args()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf8") as out:
            print(json.dumps(detect(args.output.parent), indent=2), file=out)
    else:
        print(json.dumps(detect(), indent=2))


if __name__ == "__main__":
    main()
