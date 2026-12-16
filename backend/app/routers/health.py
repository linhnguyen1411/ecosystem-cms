import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..responses import success

router = APIRouter()

API_VERSION = "v1"
_STARTED_AT = time.time()


@router.get("/healthz")
def healthz():
    return {"status": "ok"}


@router.get("/readyz")
def readyz(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "db": "ok"}


@router.get("/api/health")
def api_health():
    return success({"ok": True, "version": "0.1.0", "api_version": API_VERSION})


@router.get("/api/version")
def api_version():
    return success({"version": "0.1.0", "api_version": API_VERSION})


def _memory_report() -> dict | None:
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            parts = line.split(":")
            if len(parts) == 2:
                values[parts[0].strip()] = parts[1].strip().split()[0]
        total_kb = int(values.get("MemTotal", 0))
        available_kb = int(values.get("MemAvailable", values.get("MemFree", 0)))
        if total_kb <= 0:
            return None
        used_kb = max(total_kb - available_kb, 0)
        return {
            "total_mb": round(total_kb / 1024, 1),
            "available_mb": round(available_kb / 1024, 1),
            "used_mb": round(used_kb / 1024, 1),
            "used_percent": round(used_kb / total_kb * 100, 1),
        }
    except Exception:  # noqa: BLE001
        pass
    try:
        if platform.system() == "Darwin":
            total_bytes = int(
                subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=2).decode().strip()
            )
            vm_stat = subprocess.check_output(["vm_stat"], timeout=2).decode()
            page_size = 4096
            available_pages = 0
            for line in vm_stat.splitlines():
                if "page size of" in line:
                    page_size = int(line.split("page size of")[1].split("bytes")[0].strip())
                if line.strip().startswith(("Pages free:", "Pages inactive:", "Pages speculative:")):
                    available_pages += int(line.split(":")[1].strip().rstrip("."))
            available = available_pages * page_size
            if total_bytes > 0:
                used = max(total_bytes - available, 0)
                return {
                    "total_mb": round(total_bytes / (1024 * 1024), 1),
                    "available_mb": round(min(available, total_bytes) / (1024 * 1024), 1),
                    "used_mb": round(used / (1024 * 1024), 1),
                    "used_percent": round(used / total_bytes * 100, 1),
                }
        page_size = os.sysconf("SC_PAGE_SIZE")
        total_pages = os.sysconf("SC_PHYS_PAGES")
        available_pages = os.sysconf("SC_AVPHYS_PAGES")
        total = page_size * total_pages
        available = page_size * available_pages
        if total <= 0:
            return None
        return {
            "total_mb": round(total / (1024 * 1024), 1),
            "available_mb": round(available / (1024 * 1024), 1),
            "used_mb": round((total - available) / (1024 * 1024), 1),
            "used_percent": round((total - available) / total * 100, 1),
        }
    except Exception:  # noqa: BLE001
        return None


@router.get("/api/health/resources")
def health_resources():
    disk = shutil.disk_usage(os.getcwd())
    load = None
    try:
        load = [round(value, 2) for value in os.getloadavg()]
    except (AttributeError, OSError):
        load = None
    return success(
        {
            "timestamp": time.time(),
            "uptime_seconds": round(time.time() - _STARTED_AT, 1),
            "platform": platform.system().lower(),
            "cpu_count": os.cpu_count() or 0,
            "load_avg": load,
            "memory": _memory_report(),
            "disk": {
                "total_gb": round(disk.total / (1024 ** 3), 2),
                "used_gb": round(disk.used / (1024 ** 3), 2),
                "free_gb": round(disk.free / (1024 ** 3), 2),
                "used_percent": round(disk.used / disk.total * 100, 1) if disk.total else 0,
            },
        }
    )
