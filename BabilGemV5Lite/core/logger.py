import re
import threading
from datetime import datetime
import state

_sink_lock = threading.Lock()
_log_sink = None


def _ts():
    return datetime.now().strftime("%H:%M:%S")


def _sanitize_trans_text(text):
    """Strip debug metadata tags (e.g. LunaHook prefixes or timings) from logged translation text."""
    if not text:
        return ""
    # Strip leading [LunaHook...] or nested brackets like [LunaHook S1 EN] [Google Chrome JS]
    cleaned = re.sub(r"^(?:\[LunaHook[^\]]*\]\s*)+(?:\[[^\]]+\]\s*)*", "", text, flags=re.IGNORECASE)
    # Strip trailing elapsed timing like [1.16s]
    cleaned = re.sub(r"\s*\[\d+(?:\.\d+)?s\]$", "", cleaned)
    return cleaned.strip()


def set_log_sink(sink_fn):
    """Register a thread-safe callback receiving (channel, payload_dict) for log events."""
    global _log_sink
    with _sink_lock:
        _log_sink = sink_fn


def clear_log_sink():
    """Clear the active log sink and restore legacy ui_queue routing."""
    global _log_sink
    with _sink_lock:
        _log_sink = None


def _get_log_sink():
    with _sink_lock:
        return _log_sink


def log_sys(msg):
    """Emit a system log message to the active sink or legacy UI queue."""
    try:
        ts = _ts()
        text = str(msg) if msg is not None else ""
        formatted = f"[{ts}] {text}\n" if text else "\n"
        sink = _get_log_sink()
        if sink is not None:
            sink("sys", {"ts": ts, "text": text, "formatted": formatted})
            return
        state.ui_queue.put(lambda: state.app_instance.append_sys(formatted) if state.app_instance else None)
    except Exception:
        pass


def log_ocr(msg, is_raw=False):
    """Record an OCR log entry and dispatch it to the active sink or legacy UI queue."""
    ts = _ts()
    text = str(msg) if msg is not None else ""
    if is_raw and text:
        state.ocr_counter += 1
        state.ocr_history.append({
            "id": state.ocr_counter,
            "time": ts,
            "text": text.strip(),
        })
        if len(state.ocr_history) > 2000:
            del state.ocr_history[:-2000]

    try:
        if not text or text.startswith("-"):
            formatted = f"{text}\n"
        else:
            formatted = f"[{ts}] {text}\n"

        sink = _get_log_sink()
        if sink is not None:
            sink("ocr", {
                "ts": ts,
                "text": text,
                "formatted": formatted,
                "is_raw": bool(is_raw),
                "count": state.ocr_counter,
            })
            return

        if is_raw and text:
            try:
                state.ui_queue.put(lambda: state.app_instance.update_ocr_count(state.ocr_counter) if state.app_instance else None)
            except Exception:
                pass
        state.ui_queue.put(lambda: state.app_instance.append_ocr(formatted) if state.app_instance else None)
    except Exception:
        pass


def log_trans(msg):
    """Sanitize and record a translation log entry to the active sink or legacy UI queue."""
    ts = _ts()
    clean_msg = _sanitize_trans_text(msg)
    if clean_msg and not clean_msg.startswith("-"):
        state.trans_counter += 1
        state.trans_history.append({
            "id": state.trans_counter,
            "time": ts,
            "text": clean_msg,
        })
        if len(state.trans_history) > 2000:
            del state.trans_history[:-2000]

    try:
        if not clean_msg or clean_msg.startswith("-"):
            formatted = f"{clean_msg}\n"
        else:
            formatted = f"[{ts}] {clean_msg}\n"

        sink = _get_log_sink()
        if sink is not None:
            sink("trans", {
                "ts": ts,
                "text": clean_msg,
                "formatted": formatted,
                "count": state.trans_counter,
            })
            return

        if clean_msg and not clean_msg.startswith("-"):
            try:
                state.ui_queue.put(lambda: state.app_instance.update_trans_count(state.trans_counter) if state.app_instance else None)
            except Exception:
                pass
        state.ui_queue.put(lambda: state.app_instance.append_trans(formatted) if state.app_instance else None)
    except Exception:
        pass
