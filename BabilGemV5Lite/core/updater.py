"""
BabilGemV5Lite Fast GitHub Auto-Updater.
Checks Palados-dev/BabilGemV5Lite (main) via GitHub Atom feed with REST API fallback,
applies allowlisted code/config/asset updates atomically with syntax verification,
and protects user configuration, local models, and developer .git checkouts.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr is not None and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

GITHUB_REPO = "Palados-dev/BabilGemV5Lite"
GITHUB_BRANCH = "main"
ATOM_FEED_URL = f"https://github.com/{GITHUB_REPO}/commits/{GITHUB_BRANCH}.atom"
API_COMMIT_URL = f"https://api.github.com/repos/{GITHUB_REPO}/commits/{GITHUB_BRANCH}"
ARCHIVE_ZIP_URL = f"https://github.com/{GITHUB_REPO}/archive/refs/heads/{GITHUB_BRANCH}.zip"

EXIT_OK = 0
EXIT_RELAUNCH_RUNBAT = 42
EXIT_DEPS_CHANGED = 43

_ATOM_NS = "{http://www.w3.org/2005/Atom}"

_HARD_DENY_FILENAMES = {
    "ocr_config.json",
    "ocr_config_backup_safe.json",
    "crash.log",
    ".update_state.json",
    ".setup_done",
    ".deps_done",
}

_HARD_DENY_APP_DIRS = {
    "tests",
    "models",
    "python",
    "node",
    "node_modules",
    "dotnet",
    "screenshots",
    "tools",
    "ui",
    ".cache",
}

_REQUIRED_NATIVE_ASSETS = (
    ("tools", "babil_ui", "BabilUI.dll"),
    ("tools", "babil_ui", "BabilDesktop.Shared.dll"),
    ("tools", "babil_ui", "BabilUI.deps.json"),
    ("tools", "babil_ui", "BabilUI.runtimeconfig.json"),
    ("tools", "box_overlay", "BabilBoxOverlay.dll"),
)


def _log(msg: str):
    """Prints updater status safely even under headless pythonw.exe streams."""
    if sys.stdout is None:
        return
    try:
        sys.stdout.write(msg + "\n")
        sys.stdout.flush()
    except Exception:
        pass


def _parse_iso_utc(value: str):
    """Parses ISO-8601 UTC timestamp strings into timezone-aware UTC datetime."""
    if not value or not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_bytes(dest_path: str, data: bytes):
    """Writes bytes via sibling temp file and atomic os.replace."""
    parent = os.path.dirname(dest_path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".upd_", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise


def is_git_dev_checkout(repo_root: str) -> bool:
    """Returns True when running inside a developer .git repository checkout."""
    return bool(repo_root) and os.path.exists(os.path.join(repo_root, ".git"))


def load_local_update_state(app_dir: str) -> dict:
    """Loads cached update state and version.json baseline build timestamp."""
    state_path = os.path.join(app_dir, ".update_state.json")
    version_path = os.path.join(app_dir, "version.json")

    state_data = {}
    if os.path.isfile(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                state_data = json.load(f) or {}
        except Exception:
            state_data = {}

    version_data = {}
    if os.path.isfile(version_path):
        try:
            with open(version_path, "r", encoding="utf-8") as f:
                version_data = json.load(f) or {}
        except Exception:
            version_data = {}

    dt_state = _parse_iso_utc(state_data.get("commit_date", ""))
    dt_build = _parse_iso_utc(version_data.get("build_date_utc", ""))
    candidates = [dt for dt in (dt_state, dt_build) if dt is not None]
    effective_dt = max(candidates) if candidates else None

    return {
        "commit_sha": str(state_data.get("commit_sha", "") or "").strip(),
        "commit_date": str(state_data.get("commit_date", "") or "").strip(),
        "etag": str(state_data.get("etag", "") or "").strip(),
        "build_date_utc": str(version_data.get("build_date_utc", "") or "").strip(),
        "effective_dt": effective_dt,
    }


def _parse_atom_latest(xml_bytes: bytes):
    """Parses the newest commit entry from GitHub Atom feed XML."""
    root = ET.fromstring(xml_bytes)
    entry = root.find(f"{_ATOM_NS}entry")
    if entry is None:
        entry = root.find("entry")
    if entry is None:
        return None

    def _find_text(tag):
        el = entry.find(f"{_ATOM_NS}{tag}")
        if el is None:
            el = entry.find(tag)
        return (el.text or "").strip() if el is not None else ""

    entry_id = _find_text("id")
    m = re.search(r"([0-9a-fA-F]{40})$", entry_id)
    sha = m.group(1).lower() if m else ""
    if not sha:
        return None

    updated = _find_text("updated")
    title = " ".join(_find_text("title").split())
    return {
        "sha": sha,
        "date": updated,
        "title": title,
        "etag": "",
        "not_modified": False,
        "source": "atom",
    }


def fetch_latest_commit(timeout: float = 3.5, etag: str = ""):
    """
    Fetches latest commit metadata from GitHub Atom feed (zero API rate-limit)
    and falls back to GitHub REST API if Atom parsing/request fails.
    Returns None when offline or unreachable so launch continues smoothly.
    """
    headers = {"User-Agent": "BabilGemV5Lite-Updater/1.0"}
    try:
        req = urllib.request.Request(ATOM_FEED_URL, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        parsed = _parse_atom_latest(raw)
        if parsed:
            return parsed
    except Exception:
        pass

    api_headers = {
        "User-Agent": "BabilGemV5Lite-Updater/1.0",
        "Accept": "application/vnd.github+json",
    }
    if etag:
        api_headers["If-None-Match"] = etag

    try:
        req = urllib.request.Request(API_COMMIT_URL, headers=api_headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            resp_etag = str(resp.headers.get("ETag", "") or "").strip()
        sha = str(data.get("sha", "") or "").strip().lower()
        if not sha:
            return None
        commit_obj = data.get("commit", {}) or {}
        committer = commit_obj.get("committer", {}) or commit_obj.get("author", {}) or {}
        date_str = str(committer.get("date", "") or "").strip()
        title = str(commit_obj.get("message", "") or "").splitlines()[0].strip() if commit_obj.get("message") else ""
        return {
            "sha": sha,
            "date": date_str,
            "title": title,
            "etag": resp_etag,
            "not_modified": False,
            "source": "api",
        }
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return {"not_modified": True, "source": "api_304"}
        return None
    except Exception:
        return None


def should_apply_update(local_state: dict, remote_info: dict, force: bool = False):
    """Determines whether remote commit should be applied with anti-downgrade protection."""
    if not remote_info:
        return False, "offline"
    if force:
        return True, "forced"
    if remote_info.get("not_modified"):
        return False, "not_modified"

    remote_sha = str(remote_info.get("sha", "") or "").strip().lower()
    local_sha = str(local_state.get("commit_sha", "") or "").strip().lower()
    if not remote_sha:
        return False, "missing_remote_sha"
    if local_sha and local_sha == remote_sha:
        return False, "up_to_date"

    remote_dt = _parse_iso_utc(remote_info.get("date", ""))
    local_dt = local_state.get("effective_dt")
    if remote_dt is not None and local_dt is not None and remote_dt <= local_dt:
        return False, "local_newer_or_equal"

    return True, "update_available"


def is_allowlisted_repo_path(rel_path: str) -> bool:
    """
    Validates a repository-relative POSIX path against strict allowlist and
    hard-deny rules so user config, models, and runtime folders are never touched.
    """
    if not rel_path or "\\" in rel_path or ":" in rel_path or rel_path.startswith("/"):
        return False

    parts = rel_path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False

    lower_parts = [p.lower() for p in parts]
    if "__pycache__" in lower_parts:
        return False
    if lower_parts[-1] in _HARD_DENY_FILENAMES:
        return False
    if lower_parts[0] in ("babilboxoverlay", "babildesktop"):
        return False

    if len(parts) == 1:
        return parts[0] in ("README.md", "LICENSE", "run.bat")

    if len(parts) == 2 and parts[0] == "LICENSES":
        return lower_parts[1].endswith(".txt")

    if parts[0] != "BabilGemV5Lite":
        return False

    if len(parts) == 4 and lower_parts[1] == "tools" and lower_parts[2] in ("babil_ui", "box_overlay"):
        fname = lower_parts[3]
        return not fname.startswith(".") and (fname.endswith(".dll") or fname.endswith(".json"))

    if len(parts) >= 2:
        sub = lower_parts[1]
        if sub in _HARD_DENY_APP_DIRS or sub.startswith("babelchrome"):
            return False

    if len(parts) == 2:
        return lower_parts[1].endswith(".py") or parts[1] in (
            "default_ocr_config.json",
            "requirements.txt",
            "version.json",
        )

    if parts[1] == "core":
        if lower_parts[-1].endswith(".py"):
            return True
        return len(parts) == 3 and lower_parts[2].endswith(".js")

    return False


def get_missing_native_assets(app_dir: str) -> list[str]:
    """Return relative paths of missing required native UI, overlay, or icon assets."""
    missing = []
    for rel_parts in _REQUIRED_NATIVE_ASSETS:
        full_path = os.path.join(app_dir, *rel_parts)
        if not os.path.isfile(full_path):
            missing.append("/".join(rel_parts))
    return missing


def _download_archive(url: str, dest_path: str, timeout: float = 20.0):
    """Downloads GitHub repository zip archive to dest_path."""
    req = urllib.request.Request(url, headers={"User-Agent": "BabilGemV5Lite-Updater/1.0"})
    tmp_path = dest_path + ".tmp"
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp_path, "wb") as out_f:
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                out_f.write(chunk)
        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise


def _write_runbat_apply_helper(helper_path: str, repo_root: str, run_bat_new: str, run_bat_live: str):
    """Writes transient cmd helper to replace run.bat after parent cmd exits and relaunch."""
    os.makedirs(os.path.dirname(helper_path), exist_ok=True)
    content = "\r\n".join([
        "@echo off",
        "setlocal EnableExtensions",
        f'set "NEW_FILE={run_bat_new}"',
        f'set "LIVE_FILE={run_bat_live}"',
        f'set "WORK_DIR={repo_root}"',
        "for /L %%I in (1,1,10) do (",
        '    ping -n 2 127.0.0.1 >nul',
        '    move /y "%NEW_FILE%" "%LIVE_FILE%" >nul 2>&1',
        '    if not exist "%NEW_FILE%" goto :applied',
        ")",
        'copy /y "%NEW_FILE%" "%LIVE_FILE%" >nul 2>&1',
        'del /f /q "%NEW_FILE%" >nul 2>&1',
        ":applied",
        'cd /d "%WORK_DIR%"',
        'start "" "%LIVE_FILE%"',
        'del /f /q "%~f0" >nul 2>&1',
        "",
    ])
    with open(helper_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)


def apply_archive_update(zip_path: str, repo_root: str, app_dir: str, remote_info: dict) -> dict:
    """
    Extracts allowlisted files from zip_path into staging, syntax-checks all Python files,
    atomically replaces changed files, and persists .update_state.json.
    """
    tmp_root = os.path.join(app_dir, ".cache", "tmp")
    os.makedirs(tmp_root, exist_ok=True)
    staging_dir = tempfile.mkdtemp(prefix="_update_stage_", dir=tmp_root)

    updated_files = []
    run_bat_updated = False
    deps_changed = False

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            corrupt = zf.testzip()
            if corrupt is not None:
                raise ValueError(f"Corrupt archive entry: {corrupt}")

            names = [n for n in zf.namelist() if n and not n.endswith("/")]
            if not names:
                raise ValueError("Archive contains no files")

            first_parts = {n.split("/", 1)[0] for n in names if "/" in n}
            prefix = (next(iter(first_parts)) + "/") if len(first_parts) == 1 and all("/" in n for n in names) else ""

            staged_entries = []
            for raw_name in names:
                rel_path = raw_name[len(prefix):] if prefix and raw_name.startswith(prefix) else raw_name
                if not is_allowlisted_repo_path(rel_path):
                    continue

                data = zf.read(raw_name)
                if rel_path.lower().endswith(".py"):
                    compile(data, rel_path, "exec")

                staged_path = os.path.join(staging_dir, *rel_path.split("/"))
                os.makedirs(os.path.dirname(staged_path), exist_ok=True)
                with open(staged_path, "wb") as out_f:
                    out_f.write(data)
                staged_entries.append((rel_path, staged_path, _sha256_bytes(data)))

        if not os.path.isfile(os.path.join(staging_dir, "BabilGemV5Lite", "main.py")):
            raise ValueError("Staged archive missing required BabilGemV5Lite/main.py")

        for rel_path, staged_path, new_hash in staged_entries:
            live_path = os.path.join(repo_root, *rel_path.split("/"))
            if os.path.isfile(live_path):
                try:
                    if _sha256_file(live_path) == new_hash:
                        continue
                except Exception:
                    pass

            with open(staged_path, "rb") as f:
                data = f.read()

            if rel_path == "run.bat":
                run_bat_new = os.path.join(repo_root, "run.bat.new")
                helper_path = os.path.join(tmp_root, "_apply_run_update.cmd")
                _atomic_write_bytes(run_bat_new, data)
                _write_runbat_apply_helper(helper_path, repo_root, run_bat_new, live_path)
                run_bat_updated = True
            else:
                _atomic_write_bytes(live_path, data)

            updated_files.append(rel_path)

            if rel_path == "BabilGemV5Lite/requirements.txt":
                deps_done_flag = os.path.join(app_dir, "python", ".deps_done")
                if os.path.exists(deps_done_flag):
                    try:
                        os.remove(deps_done_flag)
                    except Exception:
                        pass
                deps_changed = True

        # Clean up retired legacy ui/ folder and loose Logo.ico after BabilUI.dll is verified present.
        legacy_ui_dir = os.path.join(app_dir, "ui")
        native_ui_dll = os.path.join(app_dir, "tools", "babil_ui", "BabilUI.dll")
        if os.path.isfile(native_ui_dll):
            if os.path.isdir(legacy_ui_dir):
                shutil.rmtree(legacy_ui_dir, ignore_errors=True)
            legacy_ico = os.path.join(app_dir, "Logo.ico")
            if os.path.isfile(legacy_ico):
                try:
                    os.remove(legacy_ico)
                except OSError:
                    pass

        state_payload = {
            "repo": GITHUB_REPO,
            "branch": GITHUB_BRANCH,
            "commit_sha": remote_info.get("sha", ""),
            "commit_date": remote_info.get("date", ""),
            "etag": remote_info.get("etag", ""),
            "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        state_path = os.path.join(app_dir, ".update_state.json")
        _atomic_write_bytes(state_path, json.dumps(state_payload, indent=4).encode("utf-8"))

        return {
            "updated_files": updated_files,
            "run_bat_updated": run_bat_updated,
            "deps_changed": deps_changed,
        }
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


def check_and_update(
    repo_root: str = None,
    app_dir: str = None,
    force: bool = False,
    check_only: bool = False,
    timeout: float = 3.5,
) -> int:
    """Checks GitHub for newer updates and applies them when available."""
    if os.environ.get("BABIL_NO_UPDATE") == "1":
        return EXIT_OK

    if app_dir is None:
        app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if repo_root is None:
        repo_root = os.path.dirname(app_dir)

    effective_force = bool(force or os.environ.get("BABIL_FORCE_UPDATE") == "1")
    if is_git_dev_checkout(repo_root) and not effective_force:
        _log("[UPDATER] Developer .git checkout detected; skipping auto-update.")
        return EXIT_OK

    local_state = load_local_update_state(app_dir)
    remote_info = fetch_latest_commit(timeout=timeout, etag=local_state.get("etag", ""))
    if not remote_info:
        _log("[UPDATER] Offline or GitHub unreachable; continuing with local files.")
        return EXIT_OK

    do_update, reason = should_apply_update(local_state, remote_info, force=effective_force)
    missing_assets = get_missing_native_assets(app_dir)
    if not do_update and missing_assets:
        do_update = True
        reason = "missing_native_assets"
        _log(f"[UPDATER] Missing native assets detected ({', '.join(missing_assets)}); repairing from GitHub...")

    short_sha = (remote_info.get("sha", "") or "")[:8]
    if not do_update:
        _log(f"[UPDATER] Up to date ({reason}{', ' + short_sha if short_sha else ''}).")
        return EXIT_OK

    if check_only:
        _log(f"[UPDATER] Update available: {short_sha} ({remote_info.get('date', '')}) - {remote_info.get('title', '')}")
        return EXIT_OK

    _log(f"[UPDATER] Update found ({short_sha}): {remote_info.get('title', 'Downloading latest files...')}")
    tmp_dir = os.path.join(app_dir, ".cache", "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    fd, tmp_zip = tempfile.mkstemp(prefix="babil_upd_", suffix=".zip", dir=tmp_dir)
    os.close(fd)

    try:
        _download_archive(ARCHIVE_ZIP_URL, tmp_zip, timeout=max(15.0, timeout * 5.0))
        summary = apply_archive_update(tmp_zip, repo_root, app_dir, remote_info)
        count = len(summary["updated_files"])
        _log(f"[UPDATER] Applied {count} updated file(s) ({short_sha}).")
        if summary["run_bat_updated"]:
            return EXIT_RELAUNCH_RUNBAT
        if summary["deps_changed"]:
            return EXIT_DEPS_CHANGED
        return EXIT_OK
    except Exception as e:
        _log(f"[WARN] [UPDATER] Auto-update failed ({e}); launching existing version.")
        return EXIT_OK
    finally:
        if os.path.exists(tmp_zip):
            try:
                os.remove(tmp_zip)
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(description="BabilGemV5Lite GitHub Auto-Updater")
    parser.add_argument("--check-only", action="store_true", help="Only check for updates without applying.")
    parser.add_argument("--force", action="store_true", help="Force update even inside .git checkout or older commit.")
    parser.add_argument("--timeout", type=float, default=3.5, help="HTTP timeout in seconds for update check.")
    args = parser.parse_args()
    rc = check_and_update(force=args.force, check_only=args.check_only, timeout=args.timeout)
    sys.exit(rc)


if __name__ == "__main__":
    main()
