"""Read-only connection and storage diagnostics for the desktop dashboard."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

CATEGORIES = {
    "Photos": {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".tiff"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
    "Audio": {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"},
    "Documents": {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".odt", ".csv"},
    "Archives": {".zip", ".7z", ".rar", ".gz"},
}
FILE_CATEGORY = {suffix: category for category, suffixes in CATEGORIES.items() for suffix in suffixes}


def format_bytes(amount):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{amount:.1f} {unit}"
        amount /= 1024


def _command(args, timeout=8):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()


def connection_status(helper):
    values = {"Wi-Fi": "Unknown", "Bluetooth": "Unknown", "WLAN AutoConfig": "Unknown",
              "Bluetooth Support Service": "Unknown"}
    if sys.platform != "win32":
        return values
    try:
        values.update(json.loads(_command([str(helper), "--status"], timeout=5)))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    query = (
        "$s=[ordered]@{}; "
        "foreach($n in @('WlanSvc','bthserv')) {"
        "$v=Get-Service -Name $n -ErrorAction SilentlyContinue;"
        "if($v){$s[$n]=[string]$v.Status}else{$s[$n]='Unavailable'}}; "
        "$s | ConvertTo-Json -Compress"
    )
    try:
        services = json.loads(_command(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query]))
        values["WLAN AutoConfig"] = services["WlanSvc"]
        values["Bluetooth Support Service"] = services["bthserv"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    return values


def _categories(root, used, stop, seconds):
    totals = dict.fromkeys(CATEGORIES, 0)
    deadline = time.monotonic() + seconds
    paths = [root]
    scanned = 0
    incomplete = False
    hardlinks = set()
    while paths and not stop.is_set():
        if scanned >= 20000 or time.monotonic() >= deadline:
            incomplete = True
            break
        try:
            with os.scandir(paths.pop()) as entries:
                for entry in entries:
                    if scanned >= 20000 or time.monotonic() >= deadline or stop.is_set():
                        incomplete = True
                        break
                    scanned += 1
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            incomplete = True
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            paths.append(entry.path)
                        elif stat.S_ISREG(info.st_mode):
                            if info.st_nlink > 1:
                                inode = info.st_dev, info.st_ino
                                if info.st_ino and inode in hardlinks:
                                    continue
                                hardlinks.add(inode)
                            category = FILE_CATEGORY.get(Path(entry.name).suffix.lower())
                            if category:
                                totals[category] += info.st_size
                    except OSError:
                        incomplete = True
        except OSError:
            incomplete = True
    remaining = used
    for category, size in totals.items():
        totals[category] = min(size, remaining)
        remaining -= totals[category]
    totals["Other / unclassified"] = remaining
    return totals, incomplete


def storage_snapshot(stop):
    if sys.platform == "win32":
        from ctypes import windll
        flags = windll.kernel32.GetLogicalDrives()
        roots = [f"{chr(65 + index)}:\\" for index in range(26) if flags & (1 << index)]
        # Exclude remote shares and optical media from this local storage inventory.
        roots = [root for root in roots if windll.kernel32.GetDriveTypeW(root) in (2, 3, 6)]
    else:
        roots = [str(Path.home().anchor or "/")]
    volumes = []
    for root in roots:
        if stop.is_set():
            break
        try:
            size = shutil.disk_usage(root)
            categories, incomplete = _categories(root, size.used, stop, 1.7)
            volumes.append((root, size, categories, incomplete))
        except OSError:
            volumes.append((root, None, {}, True))
    return volumes
