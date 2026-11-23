import re
import state
from datetime import datetime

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

def log_sys(msg):
    try:
        ts = _ts()
        formatted = f"[{ts}] {msg}\n" if msg else "\n"
        state.ui_queue.put(lambda: state.app_instance.append_sys(formatted) if state.app_instance else None)
    except Exception:
        pass

def log_ocr(msg, is_raw=False):
    if is_raw and msg:
        state.ocr_counter += 1
        state.ocr_history.append({
            "id": state.ocr_counter,
            "time": _ts(),
            "text": msg.strip()
        })
        if len(state.ocr_history) > 2000:
            del state.ocr_history[:-2000]
        try:
            state.ui_queue.put(lambda: state.app_instance.update_ocr_count(state.ocr_counter) if state.app_instance else None)
        except Exception:
            pass

            
    try:
        ts = _ts()
        if not msg or msg.startswith("-"):
            formatted = f"{msg}\n"
        else:
            formatted = f"[{ts}] {msg}\n"
        state.ui_queue.put(lambda: state.app_instance.append_ocr(formatted) if state.app_instance else None)
    except Exception:
        pass

def log_trans(msg):
    clean_msg = _sanitize_trans_text(msg)
    if clean_msg and not clean_msg.startswith("-"):
        state.trans_counter += 1
        state.trans_history.append({
            "id": state.trans_counter,
            "time": _ts(),
            "text": clean_msg
        })
        if len(state.trans_history) > 2000:
            del state.trans_history[:-2000]
        try:
            state.ui_queue.put(lambda: state.app_instance.update_trans_count(state.trans_counter) if state.app_instance else None)
        except Exception:
            pass

    try:
        ts = _ts()
        if not clean_msg or clean_msg.startswith("-"):
            formatted = f"{clean_msg}\n"
        else:
            formatted = f"[{ts}] {clean_msg}\n"
        state.ui_queue.put(lambda: state.app_instance.append_trans(formatted) if state.app_instance else None)
    except Exception:
        pass

