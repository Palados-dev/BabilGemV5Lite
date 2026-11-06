import state
from datetime import datetime

def _ts():
    return datetime.now().strftime("%H:%M:%S")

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
    if msg and not msg.startswith("-"):
        state.trans_counter += 1
        state.trans_history.append({
            "id": state.trans_counter,
            "time": _ts(),
            "text": msg.strip()
        })
        try:
            state.ui_queue.put(lambda: state.app_instance.update_trans_count(state.trans_counter) if state.app_instance else None)
        except Exception:
            pass

    try:
        ts = _ts()
        if not msg or msg.startswith("-"):
            formatted = f"{msg}\n"
        else:
            formatted = f"[{ts}] {msg}\n"
        state.ui_queue.put(lambda: state.app_instance.append_trans(formatted) if state.app_instance else None)
    except Exception:
        pass

