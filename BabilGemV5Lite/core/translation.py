import sys
import os
import json
import subprocess
import threading
import time
import atexit
import state
from core.logger import log_sys

# ================= 1. TRANSLATION ENGINES =================
google_proc = None
chrome_proc = None
google_lock = threading.Lock()
google_ready = False
google_starting = False
current_google_js_lang = None
current_google_js_target_lang = None
_shutdown_completed = False
_browser_launched_in_session = False


def _iter_matching_processes(name_substrings):
    """Yield (proc, name_lower, cmdline_str), reading cmdline only for processes matching name_substrings."""
    try:
        import psutil
    except Exception:
        return
    targets = tuple(s.lower() for s in name_substrings)
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            p_name = (proc.info.get('name') or '').lower()
            if not any(t in p_name for t in targets):
                continue
            cmdline_parts = proc.cmdline() or []
            yield proc, p_name, " ".join(cmdline_parts)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
        except Exception:
            pass


def _cleanup_orphan_browser_processes(force=True, port=None, profile_folder=None, skip_pids=None):
    """Run a single filtered process scan to terminate orphaned Babil Chrome/Node processes."""
    skip = set(skip_pids or ())
    skip.add(os.getpid())
    port_flag = f"--remote-debugging-port={port}" if port is not None else None
    port_str = str(port) if port is not None else None

    for proc, p_name, cmdline in _iter_matching_processes(('chrome', 'node')):
        try:
            if proc.pid in skip:
                continue
            is_match = False
            if 'chrome' in p_name:
                if port is not None:
                    is_match = (port_flag in cmdline) or (bool(profile_folder) and profile_folder in cmdline)
                else:
                    is_match = (
                        "BabelChrome" in cmdline
                        or "--remote-debugging-port=9222" in cmdline
                        or "--remote-debugging-port=9223" in cmdline
                    )
            elif 'node' in p_name:
                is_js = "GoogleTranslate.js" in cmdline or "YandexTranslate.js" in cmdline
                if is_js:
                    is_match = (port_str in cmdline) if port_str is not None else True

            if not is_match:
                continue

            try:
                if force:
                    proc.kill()
                else:
                    proc.terminate()
                    proc.wait(timeout=0.4)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        except Exception:
            pass

import queue
_node_stdout_queue = queue.Queue()
_node_reader_thread = None

def _node_stdout_worker(proc, q, on_exit=None):
    try:
        while proc and proc.stdout:
            line = proc.stdout.readline()
            if not line:
                break
            q.put(line)
    except Exception:
        pass
    finally:
        if on_exit is not None:
            try:
                on_exit(proc)
            except Exception:
                pass

def _read_node_line(timeout=6.0):
    try:
        return _node_stdout_queue.get(timeout=timeout)
    except queue.Empty:
        return None

import config

def prompt_chrome_selection():
    requester = getattr(state, "chrome_path_requester", None)
    if callable(requester):
        try:
            requester()
        except Exception as e:
            log_sys(f"[ERROR] [GoogleJS] Chrome path requester failed: {e}")
        return None
    log_sys("[WARN] [GoogleJS] Chrome path requester unavailable without active UI host.")
    return None

def prompt_chrome_and_restart():
    path = prompt_chrome_selection()
    if path:
        threading.Thread(target=start_google, daemon=True).start()

import shutil

def get_chrome_executable():
    if getattr(state, "chrome_path", "") and os.path.exists(state.chrome_path):
        return state.chrome_path
        
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
    ]
    
    which_chrome = shutil.which("chrome") or shutil.which("chrome.exe")
    if which_chrome:
        candidates.insert(0, which_chrome)

    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe")
        reg_path, _ = winreg.QueryValueEx(key, "")
        if reg_path and os.path.exists(reg_path):
            candidates.insert(0, reg_path)
    except Exception:
        pass

    for cand in candidates:
        if cand and os.path.exists(cand):
            state.chrome_path = cand
            config.save_config()
            return cand
            
    return None

def get_node_executable():
    from config import get_writable_dir
    base_dir = get_writable_dir()
    candidates = [
        os.path.join(base_dir, "node.exe"),
        os.path.join(base_dir, "node", "node.exe"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "node.exe"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "node.exe"),
    ]
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    return shutil.which("node") or "node"

def is_cdp_port_ready(port=9222):
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.15)
            return s.connect_ex(('127.0.0.1', port)) == 0
    except Exception:
        return False

def maintain_babil_chrome_profile(chrome_dir: str, preserve_shader_caches: bool = True):
    """
    Prunes bloat telemetry and oversized HTTP caches from a Chrome profile directory
    while preserving cookies, session storage, and (by default) GPU/shader caches.
    """
    if not chrome_dir or not os.path.exists(chrome_dir):
        return

    try:
        # Telemetry and model bloat directories safe to prune on startup.
        safe_remove_dirs = [
            "optimization_guide_model_store",      # Chrome AI/ML models (150-300MB)
            "OptimizationGuideModelsManifest",     # ML manifest
            "component_crx_cache",                 # CRX update downloads (100-250MB)
            "Crashpad",                            # Crash dumps & metrics
            "BrowserMetrics",                      # .pma telemetry dumps (50-150MB)
        ]
        if not preserve_shader_caches:
            safe_remove_dirs.extend([
                "GrShaderCache",                   # GPU Skia shader cache
                "ShaderCache",                     # GPU Angle shader cache
                "GPUPersistentCache",              # GPU persistent cache
            ])

        for rel_d in safe_remove_dirs:
            target = os.path.join(chrome_dir, rel_d)
            if os.path.exists(target):
                try:
                    shutil.rmtree(target, ignore_errors=True)
                except Exception:
                    pass

        # 2. Root PMA telemetry / metrics files and crash dumps
        for fname in os.listdir(chrome_dir):
            if fname.endswith(".pma") or fname.startswith("BrowserMetrics") or fname.startswith("CrashpadMetrics"):
                fpath = os.path.join(chrome_dir, fname)
                try:
                    if os.path.isfile(fpath):
                        os.remove(fpath)
                except Exception:
                    pass

        # 3. Default subfolder maintenance (preserve cookies, storage, and shader caches by default)
        default_dir = os.path.join(chrome_dir, "Default")
        if os.path.exists(default_dir):
            if not preserve_shader_caches:
                for sub in ("GPUCache", "DawnWebGPUCache", "DawnGraphiteCache"):
                    target = os.path.join(default_dir, sub)
                    if os.path.exists(target):
                        try:
                            shutil.rmtree(target, ignore_errors=True)
                        except Exception:
                            pass

            # Clear HTTP cache folder if size exceeds threshold.
            cache_dir = os.path.join(default_dir, "Cache")
            if os.path.exists(cache_dir):
                try:
                    cache_size = sum(
                        os.path.getsize(os.path.join(dirpath, f))
                        for dirpath, _, filenames in os.walk(cache_dir)
                        for f in filenames
                    )
                    if cache_size > 35 * 1024 * 1024:
                        shutil.rmtree(cache_dir, ignore_errors=True)
                except Exception:
                    pass

            # Clear exit_type in Preferences to suppress crash recovery prompts.
            pref_file = os.path.join(default_dir, "Preferences")
            if os.path.exists(pref_file):
                try:
                    import json
                    with open(pref_file, "r", encoding="utf-8") as pf:
                        pref_data = json.load(pf)
                    prof = pref_data.setdefault("profile", {})
                    prof["exit_type"] = "Normal"
                    prof["exited_cleanly"] = True
                    with open(pref_file, "w", encoding="utf-8") as pf:
                        json.dump(pref_data, pf, ensure_ascii=False)
                except Exception:
                    pass
    except Exception as e:
        log_sys(f"[DEBUG] [ChromeMaintenance] Safe prune note: {e}")


def clear_chrome_shader_caches(stop_running: bool = True) -> int:
    """
    Manually deletes Chrome GPU and shader cache directories across BabelChrome profiles
    while keeping cookies and session storage intact. Returns count of removed folders.
    """
    if stop_running:
        try:
            stop_google(force=True)
        except Exception:
            pass

    removed = 0
    base_dir = get_writable_dir()
    shader_rel_dirs = (
        "GrShaderCache",
        "ShaderCache",
        "GPUPersistentCache",
        os.path.join("Default", "GPUCache"),
        os.path.join("Default", "DawnWebGPUCache"),
        os.path.join("Default", "DawnGraphiteCache"),
    )
    for folder_name in ("BabelChrome", "BabelChrome_S2"):
        prof_dir = os.path.join(base_dir, folder_name)
        if not os.path.exists(prof_dir):
            continue
        for rel in shader_rel_dirs:
            target = os.path.join(prof_dir, rel)
            if os.path.exists(target):
                try:
                    shutil.rmtree(target, ignore_errors=False)
                    removed += 1
                except Exception:
                    shutil.rmtree(target, ignore_errors=True)
                    if not os.path.exists(target):
                        removed += 1
    log_sys(f"[INFO] [ChromeMaintenance] Manually cleared {removed} Chrome GPU/shader cache directory(s).")
    return removed

class BrowserService:
    def __init__(self, name: str, port: int, profile_folder: str):
        self.name = name          # "S1" or "S2"
        self.port = port          # 9222 or 9223
        self.profile_folder = profile_folder # "BabelChrome" or "BabelChrome_S2"
        self.chrome_proc = None
        self.node_proc = None
        self.stdout_queue = queue.Queue()
        self.reader_thread = None
        self.ready = False
        self.starting = False
        self.running_engine = None
        self.current_sl = None
        self.current_tl = None
        self.lock = threading.Lock()
        self.start_lock = threading.Lock()

    def _kill_orphan_node_processes(self):
        """Cleanly terminates any orphan node.exe processes connected to this service's CDP port."""
        try:
            my_pid = os.getpid()
            port_str = str(self.port)
            current_node_pid = self.node_proc.pid if self.node_proc and hasattr(self.node_proc, "pid") else None

            for proc, _p_name, cmdline in _iter_matching_processes(('node',)):
                p_pid = proc.pid
                if p_pid == my_pid or (current_node_pid and p_pid == current_node_pid):
                    continue
                if port_str in cmdline and ("GoogleTranslate.js" in cmdline or "YandexTranslate.js" in cmdline):
                    try:
                        proc.terminate()
                        proc.wait(timeout=0.4)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
        except Exception as e:
            log_sys(f"[WARN] [{self.name}:BrowserJS] Error cleaning orphan node processes: {e}")

    def is_running(self):
        return self.ready and self.node_proc is not None and self.node_proc.poll() is None

    def _read_line(self, timeout=0.5):
        try:
            return self.stdout_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def _change_lang(self, src_lang: str, target_lang: str):
        if not self.node_proc or not self.node_proc.stdin:
            return
        change_cmd = f"CHANGELANG@@{src_lang}@@{target_lang}\n"
        try:
            self.node_proc.stdin.write(change_cmd)
            self.node_proc.stdin.flush()
            deadline = time.time() + 10.0
            while time.time() < deadline:
                l = self._read_line(timeout=0.5)
                if not l: break
                if "__LANG_CHANGED__" in l: break
            self.current_sl = src_lang
            self.current_tl = target_lang
            time.sleep(0.3)
        except Exception as e:
            log_sys(f"[ERROR] [{self.name}:BrowserJS] Language change failed: {e}")

    def start(self, engine: str = "google", src_lang: str = "ja", target_lang: str = "en"):
        with self.start_lock:
            self._start_internal(engine=engine, src_lang=src_lang, target_lang=target_lang)

    def _start_internal(self, engine: str = "google", src_lang: str = "ja", target_lang: str = "en"):
        global _shutdown_completed, _browser_launched_in_session
        _shutdown_completed = False
        _browser_launched_in_session = True
        with self.lock:
            if self.is_running() and self.running_engine == engine:
                if src_lang != self.current_sl or target_lang != self.current_tl:
                    self._change_lang(src_lang, target_lang)
                _sync_global_flags()
                return
            if self.starting:
                return
            self.ready = False
            self.starting = True
            _sync_global_flags()

        try:
            # Terminate any orphan node.exe processes connected to this port before starting
            self._kill_orphan_node_processes()

            # Terminate old Node process cleanly without touching Chrome if Chrome is healthy
            if self.node_proc:
                try:
                    if self.node_proc.stdin:
                        try:
                            self.node_proc.stdin.write("__exit__\n")
                            self.node_proc.stdin.flush()
                        except Exception:
                            pass
                    self.node_proc.terminate()
                    try:
                        self.node_proc.wait(timeout=0.4)
                    except Exception:
                        self.node_proc.kill()
                except Exception:
                    pass
                self.node_proc = None

            # Only kill Chrome if CDP port is dead or unresponsive
            if not is_cdp_port_ready(self.port) and self.chrome_proc:
                try:
                    self.chrome_proc.terminate()
                    try:
                        self.chrome_proc.wait(timeout=0.4)
                    except Exception:
                        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                        subprocess.call(["taskkill", "/F", "/T", "/PID", str(self.chrome_proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                except Exception:
                    pass
                self.chrome_proc = None

            # Mark instance as starting during initialization.
            self.starting = True

            chrome_exe = get_chrome_executable()
            if not chrome_exe:
                log_sys(f"[ERROR] [{self.name}:BrowserJS] Chrome executable not found.")
                self.starting = False
                _sync_global_flags()
                state.ui_queue.put(prompt_chrome_and_restart)
                return

            from config import get_writable_dir
            chrome_dir = os.path.join(get_writable_dir(), self.profile_folder)
            os.makedirs(chrome_dir, exist_ok=True)
            maintain_babil_chrome_profile(chrome_dir)

            if engine == "yandex_chrome":
                script_name = "YandexTranslate.js"
                target_url = f"https://translate.yandex.com/?source_lang={src_lang}&target_lang={target_lang}"
                engine_tag = f"{self.name}:YandexJS"
            else:
                script_name = "GoogleTranslate.js"
                target_url = f"https://translate.google.com/?hl=en&sl={src_lang}&tl={target_lang}&op=translate"
                engine_tag = f"{self.name}:GoogleJS"

            if not is_cdp_port_ready(self.port):
                pos = "-32000,-32000" if self.port == 9222 else "-31000,-31000"
                chrome_cmd = [
                    chrome_exe,
                    target_url,
                    f"--window-position={pos}",
                    "--window-size=1280,800",
                    f"--remote-debugging-port={self.port}",
                    f"--user-data-dir={chrome_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-session-crashed-bubble",
                    "--disable-infobars",
                    "--disk-cache-size=20971520",
                    "--media-cache-size=10485760",
                    "--disable-component-update",
                    "--disable-background-timer-throttling",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling,HighEfficiencyModeAvailable,BatterySaverModeAvailable,FreezingOnBatterySaver,FreezingOnMemorySaver,ProactiveTabDiscarding,BackForwardCache",
                    "--disable-renderer-backgrounding",
                    "--disable-hang-monitor",
                    "--disable-ipc-flooding-protection",
                    "--disable-gpu",
                    "--disable-gpu-compositing"
                ]
                self.chrome_proc = subprocess.Popen(
                    chrome_cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

                try:
                    from core.window_utils import disable_process_eco_qos, apply_daemon_mode_to_chrome
                    if hasattr(self.chrome_proc, "_handle") and self.chrome_proc._handle:
                        disable_process_eco_qos(self.chrome_proc._handle)
                except Exception:
                    pass

                def _apply_daemon_watcher(target_pid, port_tag):
                    try:
                        from core.window_utils import apply_daemon_mode_to_chrome
                        last_count = 0
                        stable_ticks = 0
                        for _ in range(30):
                            if not getattr(state, "chrome_daemon_mode", True):
                                break
                            count = apply_daemon_mode_to_chrome(target_pid, daemon_mode=True)
                            if count > 0:
                                if count != last_count:
                                    log_sys(f"[INFO] [{port_tag}:ChromeDaemon] Hidden {count} window(s) from taskbar.")
                                    last_count = count
                                    stable_ticks = 0
                                else:
                                    stable_ticks += 1
                                    if stable_ticks >= 4:
                                        break
                            time.sleep(0.35)
                    except Exception:
                        pass

                if getattr(state, "chrome_daemon_mode", True):
                    threading.Thread(target=_apply_daemon_watcher, args=(self.chrome_proc.pid, self.name), daemon=True).start()

                for _ in range(150):
                    if is_cdp_port_ready(self.port):
                        break
                    time.sleep(0.1)

            base_dir = get_writable_dir()
            core_dir = os.path.join(base_dir, "core")
            if not os.path.exists(core_dir):
                core_dir = os.path.dirname(os.path.abspath(__file__))

            js_script_path = os.path.join(core_dir, script_name)
            if not os.path.exists(js_script_path):
                js_script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), script_name)
            working_dir = os.path.dirname(js_script_path)

            user_home = os.path.expanduser("~")
            node_exe = get_node_executable()

            node_module_paths = [
                os.path.join(base_dir, "node_modules"),
                os.path.join(core_dir, "node_modules"),
                os.path.join(working_dir, "node_modules"),
                os.path.join(user_home, "node_modules"),
                os.path.expandvars(r"%APPDATA%\npm\node_modules"),
                os.path.expandvars(r"%LOCALAPPDATA%\npm\node_modules"),
            ]
            valid_paths = [p for p in node_module_paths if os.path.exists(p)]

            env = os.environ.copy()
            if valid_paths:
                existing_node_path = env.get("NODE_PATH", "")
                new_node_path = os.pathsep.join(valid_paths)
                if existing_node_path:
                    new_node_path = new_node_path + os.pathsep + existing_node_path
                env["NODE_PATH"] = new_node_path

            node_startupinfo = None
            node_creationflags = 0
            if sys.platform == "win32" or os.name == "nt":
                node_startupinfo = subprocess.STARTUPINFO()
                node_startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                node_startupinfo.wShowWindow = 0  # SW_HIDE
                node_creationflags = subprocess.CREATE_NO_WINDOW

            self.stdout_queue = queue.Queue()
            self.node_proc = subprocess.Popen(
                [node_exe, js_script_path, src_lang, target_lang, str(self.port)],
                cwd=working_dir,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                bufsize=1,
                startupinfo=node_startupinfo,
                creationflags=node_creationflags
            )

            self.reader_thread = threading.Thread(
                target=_node_stdout_worker,
                args=(self.node_proc, self.stdout_queue, self._on_node_exit),
                daemon=True
            )
            self.reader_thread.start()

            self.running_engine = engine
            self.current_sl = src_lang
            self.current_tl = target_lang

            start_deadline = time.time() + 45.0
            ready_detected = False
            while time.time() < start_deadline:
                if not self.starting or not self.node_proc:
                    break
                if self.node_proc.poll() is not None:
                    break
                line = self._read_line(timeout=0.2)
                if line and "__READY__" in line:
                    ready_detected = True
                    break

            if ready_detected:
                self.ready = True
                self.starting = False
                _sync_global_flags()
                mode_lbl = "Max Quality / Off-screen"
                log_sys(f"[INFO] [{engine_tag}] Engine status: READY ({mode_lbl}, Port {self.port}) ({src_lang.upper()} -> {target_lang.upper()})")
            else:
                self.ready = False
                was_starting = self.starting
                self.starting = False
                _sync_global_flags()
                if not was_starting:
                    # Cancelled explicitly by stop() - clean exit without error
                    return
                if self.node_proc:
                    err_lines = []
                    while not self.stdout_queue.empty():
                        try:
                            l = self.stdout_queue.get_nowait()
                            if l and l.strip():
                                err_lines.append(l.strip())
                        except queue.Empty:
                            break
                    err_msg = " | ".join(err_lines)
                    log_sys(f"[ERROR] [{engine_tag}] Startup failed or timed out: {err_msg}")
        except Exception as e:
            self.ready = False
            self.starting = False
            _sync_global_flags()
            log_sys(f"[ERROR] [{self.name}:BrowserJS] Failed to start engine: {e}")

    def translate(self, text: str, src_lang: str, target_lang: str) -> str:
        if not text or not text.strip():
            return text

        if not self.is_running():
            wait_deadline = time.time() + 10.0
            while time.time() < wait_deadline and not self.is_running():
                time.sleep(0.1)

        if not self.is_running():
            log_sys(f"[WARN] [{self.name}:BrowserJS] Engine not ready. Falling back to HTTP.")
            return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)

        with self.lock:
            try:
                if src_lang != self.current_sl or target_lang != self.current_tl:
                    self._change_lang(src_lang, target_lang)

                while not self.stdout_queue.empty():
                    try:
                        self.stdout_queue.get_nowait()
                    except queue.Empty:
                        break

                sent_text = text.replace("\r\n", "\n").replace("\n", "\\n")
                self.node_proc.stdin.write(sent_text + "\n")
                self.node_proc.stdin.flush()

                read_deadline = time.time() + 8.0
                while time.time() < read_deadline:
                    line = self._read_line(timeout=max(0.1, read_deadline - time.time()))
                    if not line:
                        break

                    if ("Connecting to" in line or "__READY__" in line or 
                        "DevTools listening" in line or "__PONG__" in line or 
                        "__AWAKE__" in line or "__LANG_CHANGED__" in line or 
                        "EMPTY_INPUT" in line):
                        continue

                    received_text = line.strip()
                    if received_text:
                        return received_text

                log_sys(f"[WARN] [{self.name}:BrowserJS] Translation timeout (8s). Falling back to HTTP.")
                try:
                    if self.node_proc and self.node_proc.stdin:
                        self.node_proc.stdin.write("__WAKE__\n")
                        self.node_proc.stdin.flush()
                except Exception:
                    pass
                return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)
            except Exception as e:
                log_sys(f"[ERROR] [{self.name}:BrowserJS] Translation error: {e}")
                return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)

    def _on_node_exit(self, proc):
        # Only transition ready -> stopped here so startup failures keep was_starting intact.
        if self.node_proc is proc and self.ready:
            self.ready = False
            _sync_global_flags()

    def stop(self, force=False, scan_orphans=True):
        self.ready = False
        self.starting = False
        self.running_engine = None
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

        if self.node_proc:
            try:
                if self.node_proc.stdin:
                    try:
                        self.node_proc.stdin.write("__exit__\n")
                        self.node_proc.stdin.flush()
                    except Exception:
                        pass
                self.node_proc.terminate()
                try:
                    self.node_proc.wait(timeout=0.3 if force else 0.6)
                except Exception:
                    self.node_proc.kill()
            except Exception:
                pass
            self.node_proc = None

        if self.chrome_proc:
            try:
                if hasattr(self.chrome_proc, "pid") and self.chrome_proc.pid:
                    if force:
                        subprocess.call(
                            ["taskkill", "/F", "/T", "/PID", str(self.chrome_proc.pid)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=flags
                        )
                    else:
                        try:
                            self.chrome_proc.terminate()
                            self.chrome_proc.wait(timeout=0.8)
                        except Exception:
                            subprocess.call(
                                ["taskkill", "/F", "/T", "/PID", str(self.chrome_proc.pid)],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                creationflags=flags
                            )
            except Exception:
                pass
            self.chrome_proc = None

        if scan_orphans:
            _cleanup_orphan_browser_processes(
                force=force,
                port=self.port,
                profile_folder=self.profile_folder,
            )
        _sync_global_flags()


browser_service_s1 = BrowserService("S1", port=9222, profile_folder="BabelChrome")
browser_service_s2 = BrowserService("S2", port=9223, profile_folder="BabelChrome_S2")

_last_emitted_browser_status = None
_browser_status_notify_lock = threading.Lock()


def _notify_browser_status_changed():
    """Emit telemetry when effective S1/S2 browser service flags change."""
    global _last_emitted_browser_status
    shutdown_ev = getattr(state, "shutdown_event", None)
    if shutdown_ev is not None and shutdown_ev.is_set():
        return
    status = get_browser_service_status()
    sig = (
        status["s1_ready"],
        status["s1_starting"],
        status["s2_ready"],
        status["s2_starting"],
    )
    with _browser_status_notify_lock:
        if sig == _last_emitted_browser_status:
            return
        _last_emitted_browser_status = sig

    app_inst = getattr(state, "app_instance", None)
    if app_inst is None:
        return
    if hasattr(app_inst, "emit_telemetry"):
        try:
            app_inst.emit_telemetry(force=True)
        except Exception:
            pass
        return
    ui_q = getattr(state, "ui_queue", None)
    if ui_q is not None and hasattr(app_inst, "refresh_dashboard"):
        try:
            ui_q.put(app_inst.refresh_dashboard)
        except Exception:
            pass


def _sync_global_flags():
    global google_proc, chrome_proc, google_ready, google_starting, running_chrome_mode, _node_stdout_queue
    google_ready = browser_service_s1.is_running() or browser_service_s2.is_running()
    google_starting = browser_service_s1.starting or browser_service_s2.starting
    running_chrome_mode = browser_service_s1.running_engine or browser_service_s2.running_engine
    google_proc = browser_service_s1.node_proc if browser_service_s1.node_proc else browser_service_s2.node_proc
    chrome_proc = browser_service_s1.chrome_proc if browser_service_s1.chrome_proc else browser_service_s2.chrome_proc
    _node_stdout_queue = browser_service_s1.stdout_queue
    _notify_browser_status_changed()


def get_browser_service_status():
    """Return readiness and running engine metadata for S1/S2 browser services."""
    s1_ready = bool(browser_service_s1.is_running())
    s2_ready = bool(browser_service_s2.is_running())
    return {
        "s1_ready": s1_ready,
        "s1_starting": bool(browser_service_s1.starting),
        "s1_engine": browser_service_s1.running_engine,
        "s2_ready": s2_ready,
        "s2_starting": bool(browser_service_s2.starting),
        "s2_engine": browser_service_s2.running_engine,
        "google_ready": bool(s1_ready or s2_ready),
        "google_starting": bool(browser_service_s1.starting or browser_service_s2.starting),
    }

def terminate_babil_browser_services():
    """Terminates dedicated Babil Chrome and Node.js subprocesses without affecting external browser instances."""
    global google_proc, chrome_proc, _shutdown_completed

    if 'browser_service_s1' in globals():
        browser_service_s1.stop(force=True, scan_orphans=False)
    if 'browser_service_s2' in globals():
        browser_service_s2.stop(force=True, scan_orphans=False)

    google_proc = None
    chrome_proc = None
    _cleanup_orphan_browser_processes(force=True)
    _sync_global_flags()
    _shutdown_completed = True

def is_chrome_needed():
    if getattr(state, "translation_engine", "") in ("google", "yandex_chrome"):
        return True
    if getattr(state, "lunahook_dual_translate_enabled", False):
        s1 = getattr(state, "lunahook_stage1_engine", "")
        s2 = getattr(state, "lunahook_stage2_engine", "")
        if s1 in ("google", "yandex_chrome", "google2") or s2 in ("google", "yandex_chrome", "google2"):
            return True
    return False

_chrome_lifecycle_lock = threading.Lock()

def start_google(target_engine=None, eager_s2=True):
    global _shutdown_completed
    _shutdown_completed = False
    with _chrome_lifecycle_lock:
        dual = getattr(state, "lunahook_dual_translate_enabled", False)
        if dual:
            s1 = getattr(state, "lunahook_stage1_engine", "")
            s2 = getattr(state, "lunahook_stage2_engine", "")
            s1_src = getattr(state, "lunahook_stage1_src", "ja")
            s1_tgt = getattr(state, "lunahook_stage1_tgt", "en")
            s2_src = getattr(state, "lunahook_stage2_src", "en")
            s2_tgt = getattr(state, "lunahook_stage2_tgt", "tr")

            workers = []
            s1_uses_chrome = s1 in ("google", "yandex_chrome", "google2")
            s2_uses_chrome = s2 in ("google", "yandex_chrome", "google2")

            if s1_uses_chrome:
                e1 = "google" if s1 == "google2" else s1
                workers.append(threading.Thread(target=browser_service_s1.start, kwargs={"engine": e1, "src_lang": s1_src, "target_lang": s1_tgt}, daemon=True))
            else:
                if getattr(state, "translation_engine", "") not in ("google", "yandex_chrome"):
                    browser_service_s1.stop()

            # Start Stage 2 Chrome JS eagerly in parallel with Stage 1 so Stage 2 requests do not wait for cold launch.
            if s2_uses_chrome and (eager_s2 or not s1_uses_chrome):
                e2 = "google" if s2 == "google2" else s2
                workers.append(threading.Thread(target=browser_service_s2.start, kwargs={"engine": e2, "src_lang": s2_src, "target_lang": s2_tgt}, daemon=True))
            elif not s2_uses_chrome:
                browser_service_s2.stop(force=True)

            for w in workers:
                w.start()
            for w in workers:
                w.join(timeout=30.0)
        else:
            eng = target_engine or getattr(state, "translation_engine", "google_api")
            if eng in ("google", "yandex_chrome", "google2"):
                e = "google" if eng == "google2" else eng
                sl = getattr(state, "source_lang", "ja")
                tl = getattr(state, "target_lang", "tr")
                browser_service_s1.start(engine=e, src_lang=sl, target_lang=tl)
            else:
                browser_service_s1.stop()
            browser_service_s2.stop()
        _sync_global_flags()

# ================= 2. FAST API & TRANSLATORS ENGINES =================
import requests
from requests.adapters import HTTPAdapter
from concurrent.futures import ThreadPoolExecutor

_ts = None
def get_translators_lib():
    """Lazy loader for translators package to avoid heavy imports at boot."""
    global _ts
    if _ts is None:
        try:
            import translators as ts_mod
            _ts = ts_mod
        except ImportError:
            _ts = False
    return _ts if _ts is not False else None

_http_session = None
_http_session_lock = threading.Lock()

def get_http_session():
    global _http_session
    if _http_session is None:
        with _http_session_lock:
            if _http_session is None:
                _http_session = requests.Session()
                adapter = HTTPAdapter(pool_connections=20, pool_maxsize=30, max_retries=1)
                _http_session.mount("https://", adapter)
                _http_session.mount("http://", adapter)
                _http_session.headers.update({
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Accept": "*/*",
                    "Accept-Language": "en-US,en;q=0.9",
                })
    return _http_session

FAST_API_CLIENTS = ["dict-chrome-ex", "tw-ob", "at", "it"]
_current_fast_client = "dict-chrome-ex"
_fast_client_lock = threading.Lock()

def translate_fast_api(text: str, src_lang=None, target_lang=None) -> str:
    """Ultra-fast direct Google translate_a/single engine via persistent HTTP connection with client token rotation."""
    global _current_fast_client
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not text or not text.strip():
        return text

    sl = "auto" if src_lang in ["auto", None] else src_lang
    tl = target_lang or "tr"

    session = get_http_session()
    url = "https://translate.googleapis.com/translate_a/single"

    with _fast_client_lock:
        clients_to_try = [_current_fast_client] + [c for c in FAST_API_CLIENTS if c != _current_fast_client]

    last_status = None
    for client in clients_to_try:
        params = {
            "client": client,
            "sl": sl,
            "tl": tl,
            "dt": "t",
            "q": text
        }

        try:
            t0 = time.time()
            resp = session.get(url, params=params, timeout=3.5)
            elapsed = time.time() - t0
            last_status = resp.status_code

            if resp.status_code == 200:
                data = resp.json()
                if data and isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                    result = "".join([segment[0] for segment in data[0] if segment and segment[0]])
                    if result:
                        with _fast_client_lock:
                            _current_fast_client = client
                        log_sys(f"[INFO] [FastAPI] HTTP 200 OK ({elapsed:.2f}s, client={client})")
                        return result
            else:
                log_sys(f"[WARN] [FastAPI] client={client} returned HTTP {resp.status_code} ({elapsed:.2f}s). Trying next client token...")
        except Exception as e:
            log_sys(f"[DEBUG] [FastAPI] Error with client={client}: {e}")

    log_sys(f"[WARN] [FastAPI] All client tokens exhausted (last HTTP {last_status}). Falling back to Translators (Google)...")
    return translate_translators(text, translator="google", src_lang=src_lang, target_lang=target_lang)

def format_bracket_batch(texts: list) -> str:
    """
    Formats a list of texts into indexed bracket format:
    [1]
    Text 1

    [2]
    Text 2
    """
    items = []
    for idx, t in enumerate(texts):
        clean = (t or "").replace("\r\n", " ").replace("\n", " ").strip()
        items.append(f"[{idx + 1}]\n{clean}")
    return "\n\n".join(items)

def parse_bracket_batch(translated_str: str, expected_count: int, fallback_texts: list = None) -> list:
    """
    Parses batch translations formatted as [1] ... [2] ...
    Resilient to whitespace, colons, Asian brackets, and legacy delimiters.
    """
    import re
    if not translated_str or expected_count <= 0:
        return list(fallback_texts) if fallback_texts else [""] * expected_count

    clean_str = str(translated_str).replace("\r\n", "\n").replace("\\n", "\n").strip()
    if clean_str.startswith("[Sistem]") or clean_str.startswith("[System]"):
        return list(fallback_texts) if fallback_texts else [""] * expected_count

    # 1. Primary: Match bracketed numbers with content
    pattern = r'[\[【〔]\s*(\d+)\s*[\]】〕]\s*:?\s*([\s\S]*?)(?=[\[【〔]\s*\d+\s*[\]】〕]|$)'
    matches = list(re.finditer(pattern, clean_str))

    res_dict = {}
    for m in matches:
        try:
            num = int(m.group(1))
            val = m.group(2).strip()
            val = re.sub(r'^[\[【〔]\s*\d+\s*[\]】〕]\s*:?\s*', '', val).strip()
            val = re.sub(r'\s*[\[【〔]\s*\d+\s*[\]】〕]\s*:?$', '', val).strip()
            idx = num - 1
            if 0 <= idx < expected_count:
                res_dict[idx] = val
        except Exception:
            pass

    if len(res_dict) == expected_count:
        return [res_dict[i] for i in range(expected_count)]

    # 2. Fallback: Split by delimiter tags (brackets or legacy ===1===)
    split_pattern = r'\n*\s*(?:={1,5}\s*\d+\s*={1,5}|[\[【〔]\s*\d+\s*[\]】〕]\s*:?)\s*\n*'
    parts = [p.strip() for p in re.split(split_pattern, clean_str) if p.strip()]
    if len(parts) == expected_count:
        return parts

    # 3. Best-effort combination: fill missing from dict, parts, or fallback_texts
    blocks = []
    for i in range(expected_count):
        if i in res_dict and res_dict[i]:
            blocks.append(res_dict[i])
        elif i < len(parts) and parts[i]:
            blocks.append(parts[i])
        elif fallback_texts and i < len(fallback_texts):
            blocks.append(fallback_texts[i])
        else:
            blocks.append("")
    return blocks

def translate_batch_fast_api(texts: list, src_lang=None, target_lang=None) -> list:
    """Batch translation using translate_a/single with indexed bracket grouping and concurrent fallback."""
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not texts: return []

    non_empty = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
    if not non_empty:
        return [(i, t) for i, t in enumerate(texts)]

    # Batch translation request with indexed bracket tags.
    try:
        if len(non_empty) == 1:
            orig_idx, single_t = non_empty[0]
            tr_res = translate_fast_api(single_t, src_lang, target_lang)
            return [(i, tr_res if i == orig_idx else texts[i]) for i in range(len(texts))]

        batch_texts = [t.replace("\n", " ").strip() for _, t in non_empty]
        combined_text = format_bracket_batch(batch_texts)
        translated_combined = translate_fast_api(combined_text, src_lang, target_lang)
        parsed_blocks = parse_bracket_batch(translated_combined, len(non_empty))

        if any(b.strip() for b in parsed_blocks):
            res_dict = {orig_idx: parsed_blocks[idx].strip() for idx, (orig_idx, _) in enumerate(non_empty) if parsed_blocks[idx].strip()}
            if len(res_dict) == len(non_empty):
                return [(i, res_dict.get(i, texts[i])) for i in range(len(texts))]
    except Exception as e:
        log_sys(f"[DEBUG] [FastAPI] Bracket batch fallback: {e}")

    # 2. Fallback to concurrent threadpool
    def _worker(item):
        i, t = item
        return (i, translate_fast_api(t, src_lang, target_lang))

    with ThreadPoolExecutor(max_workers=min(len(non_empty), 8)) as executor:
        results = dict(executor.map(_worker, non_empty))

    return [(i, results.get(i, texts[i])) for i in range(len(texts))]

def translate_translators(text: str, translator: str = "google", src_lang=None, target_lang=None) -> str:
    """Translation using translators library (google, bing, yandex)."""
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not text or not text.strip():
        return text

    ts = get_translators_lib()
    if ts is None:
        log_sys(f"[ERROR] [Translators] 'translators' package is not installed.")
        return text

    sl = "auto" if src_lang in ["auto", None] else src_lang
    tl = target_lang or "tr"

    try:
        res = ts.translate_text(
            text,
            translator=translator,
            from_language=sl,
            to_language=tl,
            timeout=5
        )
        return res if res else text
    except Exception as e:
        log_sys(f"[ERROR] [Translators:{translator}] Translation failed: {e}")
        return text

def translate_batch_translators(texts: list, translator: str = "google", src_lang=None, target_lang=None) -> list:
    """Batch translation using translators library with indexed bracket grouping and concurrent fallback."""
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not texts: return []

    non_empty = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
    if not non_empty:
        return [(i, t) for i, t in enumerate(texts)]

    # 1. Try indexed bracket join first
    try:
        if len(non_empty) == 1:
            orig_idx, single_t = non_empty[0]
            tr_res = translate_translators(single_t, translator=translator, src_lang=src_lang, target_lang=target_lang)
            return [(i, tr_res if i == orig_idx else texts[i]) for i in range(len(texts))]

        batch_texts = [t.replace("\n", " ").strip() for _, t in non_empty]
        combined_text = format_bracket_batch(batch_texts)
        translated_combined = translate_translators(combined_text, translator=translator, src_lang=src_lang, target_lang=target_lang)
        parsed_blocks = parse_bracket_batch(translated_combined, len(non_empty))

        if any(b.strip() for b in parsed_blocks):
            res_dict = {orig_idx: parsed_blocks[idx].strip() for idx, (orig_idx, _) in enumerate(non_empty) if parsed_blocks[idx].strip()}
            if len(res_dict) == len(non_empty):
                return [(i, res_dict.get(i, texts[i])) for i in range(len(texts))]
    except Exception as e:
        log_sys(f"[DEBUG] [Translators:{translator}] Bracket batch fallback: {e}")

    # Fallback to concurrent threadpool
    def _worker(item):
        i, t = item
        return (i, translate_translators(t, translator=translator, src_lang=src_lang, target_lang=target_lang))

    with ThreadPoolExecutor(max_workers=min(len(non_empty), 6)) as executor:
        results = dict(executor.map(_worker, non_empty))

    return [(i, results.get(i, texts[i])) for i in range(len(texts))]

def _parse_rpc_response(resp_text: str) -> str:
    """Extracts translated text from Google Translate webserver batchexecute response."""
    if not resp_text:
        return ""
    for line in resp_text.splitlines():
        line = line.strip()
        if not line or line.startswith(")]}'"):
            continue
        try:
            parsed_batch = json.loads(line)
            for chunk in parsed_batch:
                if isinstance(chunk, list) and len(chunk) >= 3 and chunk[0] == "wrb.fr" and chunk[1] == "MkEWBc":
                    inner = json.loads(chunk[2])
                    # 1. Standard path: inner[1][0][0][5]
                    try:
                        if inner and len(inner) > 1 and inner[1]:
                            sentences = inner[1][0][0][5]
                            res = "".join(s[0] for s in sentences if s and s[0])
                            if res:
                                return res
                    except Exception:
                        pass
                    # 2. Resilient traversal path
                    try:
                        if inner and len(inner) > 1 and isinstance(inner[1], list):
                            for sub1 in inner[1]:
                                if isinstance(sub1, list):
                                    for sub2 in sub1:
                                        if isinstance(sub2, list):
                                            for sub3 in sub2:
                                                if isinstance(sub3, list):
                                                    texts = [item[0] for item in sub3 if isinstance(item, list) and len(item) > 0 and isinstance(item[0], str)]
                                                    if texts:
                                                        return "".join(texts)
                    except Exception:
                        pass
        except Exception:
            pass
    return ""

def translate_google_web_rpc(text: str, src_lang=None, target_lang=None, allow_fallback: bool = True) -> str:
    """Translation using Google Translate webserver batchexecute RPC protocol with automatic fallback to FastAPI."""
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not text or not text.strip():
        return text

    sl = "auto" if src_lang in ["auto", None] else src_lang
    tl = target_lang or "tr"

    session = get_http_session()
    url = "https://translate.google.com/_/TranslateWebserverUi/data/batchexecute"

    err_msg = None
    try:
        t0 = time.time()
        inner = json.dumps([[text, sl, tl, True], [None]], ensure_ascii=False)
        payload = [[["MkEWBc", inner, None, "generic"]]]
        data = {"f.req": json.dumps(payload, ensure_ascii=False)}

        resp = session.post(
            url,
            data=data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
                "Referer": "https://translate.google.com/",
            },
            timeout=4.0
        )
        elapsed = time.time() - t0

        if resp.status_code == 200:
            result = _parse_rpc_response(resp.text)
            if result and result.strip():
                log_sys(f"[INFO] [GoogleWebRPC] HTTP 200 OK ({elapsed:.2f}s)")
                return result
            else:
                err_msg = "Boş veya ayrıştırılamayan RPC yanıtı"
        else:
            err_msg = f"HTTP {resp.status_code}"
    except Exception as e:
        err_msg = str(e)

    if allow_fallback:
        log_sys(f"[WARN] [GoogleWebRPC] Request failed ({err_msg}). Falling back to Google Quick (FastAPI).")
        return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)
    else:
        raise RuntimeError(f"GoogleWebRPC failed: {err_msg}")

def translate_batch_google_web_rpc(texts: list, src_lang=None, target_lang=None) -> list:
    """Batch translation using Google Web batchexecute RPC with indexed bracket grouping and fallback."""
    if src_lang is None: src_lang = getattr(state, "source_lang", "auto")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    if not texts: return []

    non_empty = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
    if not non_empty:
        return [(i, t) for i, t in enumerate(texts)]

    try:
        if len(non_empty) == 1:
            orig_idx, single_t = non_empty[0]
            tr_res = translate_google_web_rpc(single_t, src_lang, target_lang)
            return [(i, tr_res if i == orig_idx else texts[i]) for i in range(len(texts))]

        batch_texts = [t.replace("\n", " ").strip() for _, t in non_empty]
        combined_text = format_bracket_batch(batch_texts)
        translated_combined = translate_google_web_rpc(combined_text, src_lang, target_lang, allow_fallback=False)
        parsed_blocks = parse_bracket_batch(translated_combined, len(non_empty))

        if any(b.strip() for b in parsed_blocks):
            res_dict = {orig_idx: parsed_blocks[idx].strip() for idx, (orig_idx, _) in enumerate(non_empty) if parsed_blocks[idx].strip()}
            if len(res_dict) == len(non_empty):
                return [(i, res_dict.get(i, texts[i])) for i in range(len(texts))]
            else:
                log_sys(f"[WARN] [GoogleWebRPC] Incomplete blocks detected in batch ({len(res_dict)}/{len(non_empty)}). Falling back to Google Quick batch.")
                return translate_batch_fast_api(texts, src_lang, target_lang)
    except Exception as e:
        log_sys(f"[WARN] [GoogleWebRPC] Batch translation error: {e}. Falling back to Google Quick batch.")
        return translate_batch_fast_api(texts, src_lang, target_lang)

    log_sys(f"[WARN] [GoogleWebRPC] Batch translation could not be validated. Falling back to Google Quick batch.")
    return translate_batch_fast_api(texts, src_lang, target_lang)

def raw_browser_js_translate(text: str, src_lang: str = "ja", target_lang: str = "en", engine: str = "google", stage: int = 1) -> str:
    target_mode = "yandex_chrome" if engine == "yandex_chrome" else "google"
    svc = browser_service_s2 if stage == 2 else browser_service_s1

    if not svc.is_running():
        if not svc.starting:
            threading.Thread(target=svc.start, args=(target_mode, src_lang, target_lang), daemon=True).start()
        
        wait_deadline = time.time() + 25.0
        while time.time() < wait_deadline and not svc.is_running():
            time.sleep(0.1)

    if not svc.is_running():
        log_sys(f"[WARN] [{svc.name}:BrowserJS] Engine '{target_mode}' startup timed out. Falling back to HTTP.")
        return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)

    return svc.translate(text, src_lang=src_lang, target_lang=target_lang)

def _unused_legacy_raw_browser_js_translate(text: str, src_lang: str = "ja", target_lang: str = "en", engine: str = "google") -> str:
    global google_ready, google_starting, google_proc, running_chrome_mode, current_google_js_lang, current_google_js_target_lang

    if not text or not text.strip():
        return text

    target_mode = "yandex_chrome" if engine == "yandex_chrome" else "google"

    # If running Chrome is in wrong mode, switch mode cleanly
    if running_chrome_mode and running_chrome_mode != target_mode:
        stop_google(force=True)

    # Ensure engine is running
    if not google_ready or google_proc is None or (hasattr(google_proc, "poll") and google_proc.poll() is not None):
        if not google_starting:
            threading.Thread(target=start_google, args=(target_mode,), daemon=True).start()
        
        # Wait up to 10 seconds for engine to be ready
        wait_deadline = time.time() + 10.0
        while time.time() < wait_deadline and not google_ready:
            time.sleep(0.1)

    if not google_ready or google_proc is None:
        log_sys(f"[WARN] [BrowserJS] Engine '{target_mode}' startup timed out. Falling back to HTTP.")
        return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)

    with google_lock:
        try:
            if src_lang != current_google_js_lang or target_lang != current_google_js_target_lang:
                change_cmd = f"CHANGELANG@@{src_lang}@@{target_lang}\n"
                google_proc.stdin.write(change_cmd)
                google_proc.stdin.flush()
                deadline = time.time() + 10.0
                while time.time() < deadline:
                    l = _read_node_line(timeout=0.5)
                    if not l: break
                    if "__LANG_CHANGED__" in l: break
                current_google_js_lang = src_lang
                current_google_js_target_lang = target_lang
                time.sleep(0.3)

            # Drain any leftover lines (like __LANG_CHANGED__, __PONG__, etc.)
            while not _node_stdout_queue.empty():
                try:
                    _node_stdout_queue.get_nowait()
                except queue.Empty:
                    break

            sent_text = text.replace("\r\n", "\n").replace("\n", "\\n")
            google_proc.stdin.write(sent_text + "\n")
            google_proc.stdin.flush()

            read_deadline = time.time() + 8.0
            while time.time() < read_deadline:
                line = _read_node_line(timeout=max(0.1, read_deadline - time.time()))
                if not line:
                    break

                if "Connecting to running Chrome" in line or "Connecting to" in line or "__READY__" in line or "DevTools listening on" in line or "__PONG__" in line or "__AWAKE__" in line or "__LANG_CHANGED__" in line or "EMPTY_INPUT" in line:
                    continue

                received_text = line.strip()
                if received_text:
                    return received_text

            log_sys(f"[WARN] [BrowserJS] Engine translation timeout (8s). Falling back to HTTP.")
            try:
                if google_proc and google_proc.stdin:
                    google_proc.stdin.write("__WAKE__\n")
                    google_proc.stdin.flush()
            except Exception:
                pass
            return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)
        except Exception as e:
            log_sys(f"[ERROR] [BrowserJS] Communication error: {e}")
            google_ready = False
            return translate_fast_api(text, src_lang=src_lang, target_lang=target_lang)

def google_js_translate(text, src_lang=None, target_lang=None):
    global google_ready, google_starting, google_proc
    if src_lang is None: src_lang = getattr(state, "source_lang", "en")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    engine = getattr(state, "translation_engine", "google_api")

    if not (engine.startswith("local_") or engine == "local_llm" or engine.endswith(".gguf")):
        if getattr(state, "local_vram_status", "unloaded") == "loaded":
            from core.local_llm_engine import unload_local_llm_if_unused
            unload_local_llm_if_unused(notify_ui=True, async_unload=True)

    if engine.startswith("quickmt_"):
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        from core.quickmt_engine import get_quickmt_engine
        return get_quickmt_engine().translate(text, pair_id=engine[len("quickmt_"):])
    elif engine.startswith("local_") or engine == "local_llm" or engine.endswith(".gguf"):
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        from core.local_llm_engine import get_local_engine
        model_name = engine[len("local_"):] if engine.startswith("local_") else None
        return get_local_engine().translate(text, src_lang=src_lang, target_lang=target_lang, model_name=model_name)
    elif engine == "google_web_rpc":
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        return translate_google_web_rpc(text, src_lang, target_lang)
    elif engine in ["google_api", "fast_google", "translate_a"]:
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        return translate_fast_api(text, src_lang, target_lang)
    elif engine == "ts_google":
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        return translate_translators(text, translator="google", src_lang=src_lang, target_lang=target_lang)
    elif engine == "ts_bing":
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        return translate_translators(text, translator="bing", src_lang=src_lang, target_lang=target_lang)
    elif engine == "ts_yandex":
        if google_proc is not None or google_ready or google_starting:
            if not is_chrome_needed():
                threading.Thread(target=stop_google, daemon=True).start()
        return translate_translators(text, translator="yandex", src_lang=src_lang, target_lang=target_lang)

    return raw_browser_js_translate(text, src_lang=src_lang, target_lang=target_lang, engine=engine)

# Batch Translation state
current_sl = "auto"
current_tl = "tr"

def _send_to_google_js(text: str) -> str:
    global google_ready
    try:
        google_proc.stdin.write(text + "\n")
        google_proc.stdin.flush()
        
        read_deadline = time.time() + 6.0
        while time.time() < read_deadline:
            line = _read_node_line(timeout=max(0.1, read_deadline - time.time()))
            if not line: break
            if "Connecting to" in line or "__READY__" in line or "DevTools" in line or "EMPTY_INPUT" in line or "__PONG__" in line or "__AWAKE__" in line:
                continue
            return line.strip()

        log_sys(f"[WARN] [BrowserJS] Batch translation timeout (6s). Triggering wake-up.")
        try:
            if google_proc and google_proc.stdin:
                google_proc.stdin.write("__WAKE__\n")
                google_proc.stdin.flush()
        except Exception:
            pass
        return text
    except Exception as e:
        log_sys(f"[ERROR] [Node] Communication error: {e}")
        google_ready = False
        return text

def _parse_batch_response(translated_str: str, index_map: dict) -> list:
    """Parses batch translation responses formatted as [1] ... [2] ... (with legacy BBL fallback)."""
    import re
    clean_str = str(translated_str).replace("\r\n", "\n").strip()
    
    # 1. Primary: [1], [2], ... format
    pattern = r'[\[【〔]\s*(\d+)\s*[\]】〕]\s*:?\s*([\s\S]*?)(?=[\[【〔]\s*\d+\s*[\]】〕]|$)'
    matches = list(re.finditer(pattern, clean_str))
    
    res_dict = {}
    for match in matches:
        try:
            tag_num = int(match.group(1))
            val = match.group(2).strip()
            val = re.sub(r'^[\[【〔]\s*\d+\s*[\]】〕]\s*:?\s*', '', val).strip()
            val = re.sub(r'\s*[\[【〔]\s*\d+\s*[\]】〕]\s*:?$', '', val).strip()
            if tag_num in index_map:
                orig_idx, _ = index_map[tag_num]
                res_dict[orig_idx] = val
        except Exception:
            pass

    # 2. Legacy BBL pattern fallback
    if not res_dict:
        bbl_pattern = r'(?i)BBL\s*(\d+)\s*:\s*([\s\S]+?)(?=(?i)BBL\s*\d+\s*:|$)'
        for match in re.finditer(bbl_pattern, clean_str):
            try:
                tag_num = int(match.group(1))
                val = match.group(2).strip()
                val = re.sub(r'(?i)^BBL\s*\d+\s*:\s*', '', val).strip()
                if tag_num in index_map:
                    orig_idx, _ = index_map[tag_num]
                    res_dict[orig_idx] = val
                elif tag_num in [orig_idx for orig_idx, _ in index_map.values()]:
                    res_dict[tag_num] = val
            except Exception:
                pass

    # 3. Delimiter split fallback if tag numbers were lost but counts match
    if len(res_dict) < len(index_map):
        split_pattern = r'\n*\s*(?:={1,5}\s*\d+\s*={1,5}|[\[【〔]\s*\d+\s*[\]】〕]\s*:?)\s*\n*'
        parts = [p.strip() for p in re.split(split_pattern, clean_str) if p.strip()]
        if len(parts) == len(index_map):
            for (tag_num, (orig_idx, _)), part_val in zip(index_map.items(), parts):
                if orig_idx not in res_dict:
                    res_dict[orig_idx] = part_val

    out = []
    for tag_num, (orig_idx, orig_text) in index_map.items():
        if orig_idx in res_dict and res_dict[orig_idx]:
            out.append((orig_idx, res_dict[orig_idx]))
        else:
            out.append((orig_idx, orig_text))
    return out

def sync_google_js_languages(new_src=None, new_tgt=None):
    """Triggers an immediate language update call in GoogleJS process if active."""
    global current_google_js_lang, current_google_js_target_lang, google_proc, google_ready, google_lock
    if new_src is None: new_src = getattr(state, "source_lang", "en")
    if new_tgt is None: new_tgt = getattr(state, "target_lang", "tr")
    
    if not (google_proc and google_ready):
        current_google_js_lang = new_src
        current_google_js_target_lang = new_tgt
        return

    if new_src != current_google_js_lang or new_tgt != current_google_js_target_lang:
        def _async_change():
            with google_lock:
                try:
                    log_sys(f"[GoogleJS] Updating translation languages: {new_src} -> {new_tgt}")
                    google_proc.stdin.write(f"CHANGELANG@@{new_src}@@{new_tgt}\n")
                    google_proc.stdin.flush()
                    deadline = time.time() + 10.0
                    while time.time() < deadline:
                        l = _read_node_line(timeout=0.5)
                        if not l: break
                        if "__LANG_CHANGED__" in l: break
                    global current_google_js_lang, current_google_js_target_lang
                    current_google_js_lang = new_src
                    current_google_js_target_lang = new_tgt
                    log_sys(f"[GoogleJS] Languages updated successfully: {new_src} -> {new_tgt}")
                except Exception as e:
                    log_sys(f"[ERROR] [GoogleJS] Failed to update languages: {e}")
        threading.Thread(target=_async_change, daemon=True).start()

def translate_batch(texts: list, src_lang=None, target_lang=None) -> list:
    if src_lang is None: src_lang = getattr(state, "source_lang", "en")
    if target_lang is None: target_lang = getattr(state, "target_lang", "tr")
    engine = getattr(state, "translation_engine", "google_api")

    if not (engine.startswith("local_") or engine == "local_llm" or engine.endswith(".gguf")):
        if getattr(state, "local_vram_status", "unloaded") == "loaded":
            from core.local_llm_engine import unload_local_llm_if_unused
            unload_local_llm_if_unused(notify_ui=True, async_unload=True)

    if engine.startswith("quickmt_"):
        if google_proc is not None:
            stop_google()
        from core.quickmt_engine import get_quickmt_engine
        return get_quickmt_engine().translate_batch(texts, pair_id=engine[len("quickmt_"):])
    elif engine.startswith("local_") or engine == "local_llm" or engine.endswith(".gguf"):
        if google_proc is not None:
            stop_google()
        from core.local_llm_engine import get_local_engine
        model_name = engine[len("local_"):] if engine.startswith("local_") else None
        return get_local_engine().translate_batch(texts, src_lang=src_lang, target_lang=target_lang, model_name=model_name)
    elif engine == "google_web_rpc":
        if google_proc is not None:
            stop_google()
        return translate_batch_google_web_rpc(texts, src_lang, target_lang)
    elif engine in ["google_api", "fast_google", "translate_a"]:
        if google_proc is not None:
            stop_google()
        return translate_batch_fast_api(texts, src_lang, target_lang)
    elif engine == "ts_google":
        if google_proc is not None:
            stop_google()
        return translate_batch_translators(texts, translator="google", src_lang=src_lang, target_lang=target_lang)
    elif engine == "ts_bing":
        if google_proc is not None:
            stop_google()
        return translate_batch_translators(texts, translator="bing", src_lang=src_lang, target_lang=target_lang)
    elif engine == "ts_yandex":
        if google_proc is not None:
            stop_google()
        return translate_batch_translators(texts, translator="yandex", src_lang=src_lang, target_lang=target_lang)

    global google_ready, google_starting, current_google_js_lang, current_google_js_target_lang
    if not texts: return []
    
    if not google_ready:
        if google_proc is None and not google_starting:
            threading.Thread(target=start_google, daemon=True).start()
            wait_time = 0
            while not google_ready and wait_time < 30:
                time.sleep(1)
                wait_time += 1
            if not google_ready:
                return texts 
                
    final_results = {}
    current_batch_str = ""
    current_batch_map = {}
    
    with google_lock:
        if current_google_js_lang != src_lang or current_google_js_target_lang != target_lang:
            log_sys(f"[Google JS] Language changing: {src_lang} -> {target_lang}")
            try:
                google_proc.stdin.write(f"CHANGELANG@@{src_lang}@@{target_lang}\n")
                google_proc.stdin.flush()
                deadline = time.time() + 10.0
                while time.time() < deadline:
                    line = _read_node_line(timeout=0.5)
                    if not line: break
                    if "__LANG_CHANGED__" in line:
                        current_google_js_lang = src_lang
                        current_google_js_target_lang = target_lang
                        log_sys("[Google JS] Translation language changed.")
                        break
            except Exception as e:
                log_sys(f"[ERROR] [GoogleJS] Language change failed ({src_lang}->{target_lang}): {e}")
                
        for i, text in enumerate(texts):
            clean_text = text.replace('\n', ' ').strip()
            if not clean_text:
                final_results[i] = ""
                continue
                
            tag_num = len(current_batch_map) + 1
            entry = f"[{tag_num}]\\n{clean_text}\\n\\n"
            
            if len(current_batch_str) + len(entry) > 3000 and current_batch_str:
                translated_batch = _send_to_google_js(current_batch_str).replace("\\n", "\n")
                parsed = _parse_batch_response(translated_batch, current_batch_map)
                for k, v in parsed: final_results[k] = v
                
                tag_num = 1
                entry = f"[{tag_num}]\\n{clean_text}\\n\\n"
                current_batch_str = entry
                current_batch_map = {tag_num: (i, clean_text)}
            else:
                current_batch_str += entry
                current_batch_map[tag_num] = (i, clean_text)

        if current_batch_str:
            translated_batch = _send_to_google_js(current_batch_str).replace("\\n", "\n")
            parsed = _parse_batch_response(translated_batch, current_batch_map)
            for k, v in parsed: final_results[k] = v

    out_list = []
    for i in range(len(texts)):
        out_list.append(final_results.get(i, texts[i]))
        
    return out_list

def stop_google(force=False, skip_maintenance=False):
    global google_ready, google_starting, running_chrome_mode, _shutdown_completed
    with _chrome_lifecycle_lock:
        if force:
            browser_service_s1.stop(force=True, scan_orphans=False)
            browser_service_s2.stop(force=True, scan_orphans=False)
            _cleanup_orphan_browser_processes(force=True)
            _shutdown_completed = True
        else:
            if not is_chrome_needed():
                browser_service_s1.stop(scan_orphans=False)
                browser_service_s2.stop(scan_orphans=False)
                _cleanup_orphan_browser_processes(force=False)
            else:
                dual = getattr(state, "lunahook_dual_translate_enabled", False)
                if dual:
                    s1 = getattr(state, "lunahook_stage1_engine", "")
                    s2 = getattr(state, "lunahook_stage2_engine", "")
                    if s1 not in ("google", "yandex_chrome", "google2") and getattr(state, "translation_engine", "") not in ("google", "yandex_chrome"):
                        browser_service_s1.stop()
                    if s2 not in ("google", "yandex_chrome", "google2"):
                        browser_service_s2.stop(force=True)
                else:
                    browser_service_s2.stop(force=True)
                    if getattr(state, "translation_engine", "") not in ("google", "yandex_chrome"):
                        browser_service_s1.stop()

        _sync_global_flags()
    if not skip_maintenance and not state.shutdown_event.is_set():
        try:
            from config import get_writable_dir
            maintain_babil_chrome_profile(os.path.join(get_writable_dir(), "BabelChrome"))
            maintain_babil_chrome_profile(os.path.join(get_writable_dir(), "BabelChrome_S2"))
        except Exception:
            pass
    log_sys("[INFO] [BrowserJS] Browser translation services terminated & RAM freed.")

@atexit.register
def shutdown_engines():
    if _shutdown_completed:
        return
    terminate_babil_browser_services()
    if "core.local_llm_engine" in sys.modules:
        try:
            from core.local_llm_engine import LocalLLMEngine
            inst = getattr(LocalLLMEngine, "_instance", None)
            if inst is not None and inst.is_model_loaded():
                inst.unload_model_fast()
        except Exception:
            pass

def set_chrome_daemon_mode(enabled: bool):
    state.chrome_daemon_mode = enabled
    config.save_config()
    try:
        from core.window_utils import apply_daemon_mode_to_chrome
        if browser_service_s1.chrome_proc and hasattr(browser_service_s1.chrome_proc, "pid"):
            apply_daemon_mode_to_chrome(browser_service_s1.chrome_proc.pid, daemon_mode=enabled)
        if browser_service_s2.chrome_proc and hasattr(browser_service_s2.chrome_proc, "pid"):
            apply_daemon_mode_to_chrome(browser_service_s2.chrome_proc.pid, daemon_mode=enabled)
        mode_str = "Enabled (Hidden from Taskbar)" if enabled else "Disabled (Visible on Taskbar)"
        log_sys(f"[INFO] [ChromeDaemon] Daemon mode: {mode_str}")
    except Exception as e:
        log_sys(f"[WARN] [ChromeDaemon] Error updating daemon mode: {e}")


def translate_lunahook_step(text: str, engine: str = "google_api", src_lang: str = "ja", target_lang: str = "en", stage: int = 1) -> str:
    """
    Translates text for LunaHook pipeline using specified engine and language pair.
    All system engines supported:
      - 'local_*' / 'local_llm': Vulkan Offline Local AI (GGUF)
      - 'google_api': Direct ultra-fast HTTP Google Translate API
      - 'google_web_rpc': Google Web RPC (batchexecute HTTP)
      - 'ts_google' / 'translators': Google via Translators library
      - 'ts_bing': Bing via Translators library
      - 'ts_yandex': Yandex via Translators library
      - 'google' / 'google2': Google Chrome JS
      - 'yandex_chrome': Yandex Chrome JS
    """
    if not text or not text.strip():
        return text

    sl = src_lang or "auto"
    tl = target_lang or "tr"

    # 0. QuickMT (CPU Offline CTranslate2 NMT, 0 VRAM)
    if engine.startswith("quickmt_"):
        from core.quickmt_engine import get_quickmt_engine
        return get_quickmt_engine().translate(text, pair_id=engine[len("quickmt_"):])

    # 1. Local AI Models (Vulkan Offline GGUF)
    if engine.startswith("local_") or engine == "local_llm" or engine.endswith(".gguf"):
        from core.local_llm_engine import get_local_engine
        model_name = engine[len("local_"):] if engine.startswith("local_") else None
        return get_local_engine().translate(text, src_lang=sl, target_lang=tl, model_name=model_name)

    # 2. Browser JS Engines (Chrome / Yandex via CDP)
    if engine in ("google", "google2", "yandex_chrome"):
        target_mode = "yandex_chrome" if engine == "yandex_chrome" else "google"
        return raw_browser_js_translate(text, src_lang=sl, target_lang=tl, engine=target_mode, stage=stage)

    # 3. Translators library engines (Google, Bing, Yandex)
    if engine in ("ts_google", "translators"):
        try:
            res = translate_translators(text, translator="google", src_lang=sl, target_lang=tl)
            if res and not res.startswith("[System]") and res.strip() != text.strip():
                return res
        except Exception:
            pass
        return translate_fast_api(text, src_lang=sl, target_lang=tl)

    if engine == "ts_bing":
        try:
            res = translate_translators(text, translator="bing", src_lang=sl, target_lang=tl)
            if res and not res.startswith("[System]") and res.strip() != text.strip():
                return res
        except Exception:
            pass
        return translate_fast_api(text, src_lang=sl, target_lang=tl)

    if engine == "ts_yandex":
        try:
            res = translate_translators(text, translator="yandex", src_lang=sl, target_lang=tl)
            if res and not res.startswith("[System]") and res.strip() != text.strip():
                return res
        except Exception:
            pass
        return translate_fast_api(text, src_lang=sl, target_lang=tl)

    # 4. Google Web RPC (batchexecute HTTP)
    if engine == "google_web_rpc":
        try:
            res = translate_google_web_rpc(text, src_lang=sl, target_lang=tl)
            if res and not res.startswith("[System]") and not res.startswith("[Sistem]") and res.strip() != text.strip():
                return res
        except Exception:
            pass
        return translate_fast_api(text, src_lang=sl, target_lang=tl)

    # 5. Google Quick API (translate_a/single) - default
    try:
        res = translate_fast_api(text, src_lang=sl, target_lang=tl)
        if res and not res.startswith("[System]") and not res.startswith("[Sistem]"):
            return res
    except Exception:
        pass
    return translate_google_web_rpc(text, src_lang=sl, target_lang=tl)
