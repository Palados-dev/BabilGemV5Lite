import os
import sys
import time
import threading
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Add application directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import state
state.config_loaded = True
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import core.ocr_engine as ocr_engine
from core.lunahook_service import LunaHookService
from core.text_utils import group_text_lines


def create_test_image_with_text(text, font_size=36, img_size=(400, 120)):
    """Generates a synthetic dialogue crop containing target text with drop shadow."""
    img = Image.new("RGB", img_size, (230, 230, 235))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("msgothic.ttc", font_size)
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()

    # Draw dark shadow and text glyph
    draw.text((42, 37), text, fill=(50, 50, 50), font=font)
    draw.text((40, 35), text, fill=(10, 10, 10), font=font)
    return np.array(img)


def test_short_text_box_detection():
    print("\n--- Test 1: Short Text Detection via detect_text_boxes_fast ---")
    test_cases = ["はい", "何？", "嘘", "Ah", "Huh...?", "えっ？"]
    
    for text in test_cases:
        img_np = create_test_image_with_text(text)
        ocr_data = ocr_engine.detect_text_boxes_fast(img_np)
        
        assert ocr_data is not None and len(ocr_data) > 0 and ocr_data[0] is not None, (
            f"Failed to detect bounding boxes for short text: '{text}'"
        )
        raw_boxes = ocr_data[0]
        assert len(raw_boxes) >= 1, f"Expected at least 1 box for '{text}', got {len(raw_boxes)}"
        
        # Verify box structure: [pts, (text, score)]
        b = raw_boxes[0]
        assert len(b) == 2, f"Box structure invalid: {b}"
        assert len(b[0]) == 4, f"Box points invalid: {b[0]}"
        
        # Group lines and verify mask generation
        groups = group_text_lines(raw_boxes)
        assert len(groups) >= 1, f"Line grouping failed for '{text}'"
        
        mask = ocr_engine.create_text_mask(img_np, groups)
        assert mask is not None, f"Mask creation returned None for '{text}'"
        nonzero = np.count_nonzero(mask)
        assert nonzero > 50, f"Mask for '{text}' has insufficient non-zero pixels ({nonzero})"
        
        # Perform inpaint and verify canvas modification
        clean = ocr_engine.perform_inpaint(img_np, mask)
        assert clean.shape == img_np.shape, "Inpaint output shape mismatch"
        diff = np.abs(img_np.astype(int) - clean.astype(int))
        assert np.sum(diff) > 0, f"Inpaint failed to modify pixels for '{text}'"
        
        print(f"  [PASS] Short text '{text}' detected ({len(raw_boxes)} boxes, mask {nonzero} px)")
    
    print("All short text detection and inpainting cases PASSED!")


def test_safety_fallback_on_empty_frame():
    print("\n--- Test 2: Safety Fallback When No Text Boxes Are Detected ---")
    while not state.ui_queue.empty():
        state.ui_queue.get_nowait()
        
    state.lunahook_current_sequence_id = 5
    blank_img = np.ones((100, 300, 3), dtype=np.uint8) * 240
    ocr_data = ocr_engine.detect_text_boxes_fast(blank_img)
    
    # Blank image should produce no boxes
    boxes = ocr_data[0] if (ocr_data and ocr_data[0]) else []
    assert len(boxes) == 0, f"Expected 0 boxes on blank frame, got {len(boxes)}"
    
    # InpaintContext with has_boxes=False
    ctx = ocr_engine.InpaintContext(
        frame=blank_img,
        clean_img=None,
        text_groups=[],
        geom=[50, 50, 300, 100],
        seq_id=5,
        has_boxes=False
    )
    
    # Track calls to render_text_to_luna_box (must NOT be called)
    routed_to_box = []
    orig_render_box = ocr_engine.render_text_to_luna_box
    ocr_engine.render_text_to_luna_box = lambda text, seq_id=None: routed_to_box.append((text, seq_id))
    try:
        ocr_engine.finish_lunahook_inpaint_render("Fallback Translation", ctx, seq_id=5)
        assert len(routed_to_box) == 0, "Must NOT route to Subtitle Box when no boxes are detected in inpaint mode"
        assert state.lunahook_inpaint_visible is True, "Must remain in inpaint mode when no boxes detected"
        assert not state.ui_queue.empty(), "UI queue must receive inpaint show callback"
    finally:
        ocr_engine.render_text_to_luna_box = orig_render_box
        
    print("Safety inpaint render on empty/no-box frames PASSED!")


def test_parallel_inpaint_execution():
    print("\n--- Test 3: Parallel Inpaint ThreadPool Pipeline Execution ---")
    while not state.ui_queue.empty():
        state.ui_queue.get_nowait()

    svc = LunaHookService.__new__(LunaHookService)
    svc.debounce_lock = threading.RLock()
    svc._trans_lock = threading.Lock()
    svc._current_sequence_id = 1
    state.lunahook_current_sequence_id = 1
    svc._is_translating = False
    svc._is_stage2_translating = False
    svc.last_sent_text = ""
    svc.debounce_timer = None
    svc.pending_text = "はい"
    svc.pending_thread = None
    svc.text_callbacks = []

    from concurrent.futures import ThreadPoolExecutor
    svc._inpaint_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="LunaInpaint")

    # Set up test region and capture mock
    test_img = create_test_image_with_text("はい", font_size=32, img_size=(400, 150))
    region = [100, 200, 500, 350]
    geom = [100, 200, 400, 150]
    state.lunahook_inpaint_region = region
    state.lunahook_render_mode = "inpaint"
    state.lunahook_send_to_box = True

    from unittest.mock import patch
    with patch.object(ocr_engine, "capture_screen", return_value=test_img):
        # 1. Asynchronously prepare inpaint context on background thread
        future = svc._inpaint_pool.submit(ocr_engine.prepare_lunahook_inpaint_context, 1)
        
        # Verify background task produces valid InpaintContext
        ctx = future.result(timeout=5.0)
        assert ctx is not None, "InpaintContext should not be None"
        assert ctx.has_boxes is True, "InpaintContext should have detected boxes"
        assert ctx.clean_img is not None, "clean_img must be populated"
        assert ctx.geom == geom, f"Expected geom {geom}, got {ctx.geom}"
        assert state.lunahook_clean_bg is not None, "Clean background must be cached for Stage 2"

        # 2. Complete inpaint rendering
        ocr_engine.finish_lunahook_inpaint_render("Evet", ctx, seq_id=1)
        
        # Verify overlay show task was placed in ui_queue
        assert not state.ui_queue.empty(), "UI show task should be in queue"
        while not state.ui_queue.empty():
            task = state.ui_queue.get_nowait()
            task()

        assert state.lunahook_inpaint_visible is True, "Overlay visibility should be True"
        assert state.accumulated_inpaint_canvas is not None, "Canvas should be generated"

    svc._inpaint_pool.shutdown(wait=False)
    print("Parallel inpaint ThreadPool pipeline execution PASSED!")


def test_dual_mode_auto_cache_reuse():
    print("\n--- Test 4: Dual Mode Auto Stage 2 Cache Consistency ---")
    while not state.ui_queue.empty():
        state.ui_queue.get_nowait()

    region = [100, 200, 500, 350]
    geom = [100, 200, 400, 150]
    clean_bg = np.zeros((150, 400, 3), dtype=np.uint8)

    state.lunahook_inpaint_region = region
    state.lunahook_clean_bg = clean_bg
    state.lunahook_last_geom = geom
    state.lunahook_last_text_groups = []
    state.last_detected_char_h = 24
    state.last_rendered_envelopes = [(10, 10, 390, 140)]
    state.lunahook_current_sequence_id = 7
    state.lunahook_render_mode = "inpaint"
    state.lunahook_send_to_box = True

    # Call render_lunahook_inpaint with is_stage2=True
    ocr_engine.render_lunahook_inpaint("Evet, kesinlikle.", is_stage2=True, seq_id=7)

    assert not state.ui_queue.empty(), "Stage 2 show task should be enqueued"
    while not state.ui_queue.empty():
        task = state.ui_queue.get_nowait()
        task()

    assert state.lunahook_inpaint_visible is True, "Stage 2 overlay must be visible"
    print("Dual Mode Stage 2 cache reuse PASSED!")


def test_outdated_sequence_drop():
    print("\n--- Test 5: Outdated Sequence ID Abort in Parallel Inpaint ---")
    state.lunahook_current_sequence_id = 20
    test_img = create_test_image_with_text("何？", font_size=32)
    state.lunahook_inpaint_region = [0, 0, 400, 120]

    from unittest.mock import patch
    with patch.object(ocr_engine, "capture_screen", return_value=test_img):
        # Request for old seq_id=15 when current is 20
        ctx = ocr_engine.prepare_lunahook_inpaint_context(seq_id=15)
        assert ctx is None, "prepare_lunahook_inpaint_context must return None on outdated seq_id"

    print("Outdated sequence ID drop in parallel inpaint PASSED!")


def test_clear_does_not_wipe_newer_cache():
    print("\n--- Test 6: Clear Inpaint Race Condition Guard ---")
    while not state.ui_queue.empty():
        state.ui_queue.get_nowait()

    svc = LunaHookService.__new__(LunaHookService)
    svc.debounce_lock = threading.RLock()
    svc._trans_lock = threading.Lock()
    svc.debounce_timer = None
    svc._current_sequence_id = 1
    state.lunahook_current_sequence_id = 1
    state.lunahook_inpaint_visible = True
    svc.last_sent_text = "Old sentence"

    # Sequence 1 triggers debounce dispatch, queuing _clear_inpaint(seq=1)
    state.lunahook_render_mode = "inpaint"
    svc._debounce_and_dispatch({}, "New sentence 2")

    # Sequence 2 runs prepare_lunahook_inpaint_context and caches background
    dummy_clean = np.ones((100, 200, 3), dtype=np.uint8) * 128
    state.lunahook_clean_bg = dummy_clean
    state.lunahook_clean_bg_seq_id = 2
    state.lunahook_current_sequence_id = 2

    # UI thread now executes the queued _clear_inpaint from sequence 1
    assert not state.ui_queue.empty(), "Clear task should be in queue"
    clear_task = state.ui_queue.get_nowait()
    clear_task()

    # Cancel background timer to prevent test thread leak
    if svc.debounce_timer:
        svc.debounce_timer.cancel()

    # Verify that sequence 2's clean background was NOT wiped
    assert state.lunahook_clean_bg is not None, "Newer sequence clean_bg must not be wiped by old clear task"
    assert state.lunahook_clean_bg_seq_id == 2, "clean_bg_seq_id must remain 2"
    print("Clear inpaint race condition guard PASSED!")


def test_timeout_fallback_to_box():
    print("\n--- Test 7: Timeout / Missing Inpaint Context Fallback ---")
    svc = LunaHookService.__new__(LunaHookService)
    svc._current_sequence_id = 10
    state.lunahook_current_sequence_id = 10
    state.lunahook_render_mode = "inpaint"
    state.lunahook_send_to_box = True
    fake_frame = np.full((100, 300, 3), 180, dtype=np.uint8)
    state.lunahook_inpaint_region = [50, 50, 350, 150]
    orig_capture = ocr_engine.capture_screen
    ocr_engine.capture_screen = lambda **kwargs: fake_frame.copy()

    routed_to_box = []
    orig_render_box = ocr_engine.render_text_to_luna_box
    ocr_engine.render_text_to_luna_box = lambda text, seq_id=None: routed_to_box.append((text, seq_id))
    try:
        # Pass inpaint_ctx=None representing timed out future
        svc._dispatch_output_to_screen("Fallback Text on Timeout", seq_id=10, is_stage2=False, inpaint_ctx=None)
        assert len(routed_to_box) == 0, "Must NOT route to subtitle box when in inpaint mode!"
        assert state.lunahook_inpaint_visible is True, "Must remain in inpaint mode when inpaint context is None"
    finally:
        ocr_engine.render_text_to_luna_box = orig_render_box
        ocr_engine.capture_screen = orig_capture

    print("Timeout / missing inpaint context fallback PASSED!")


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    test_short_text_box_detection()
    test_safety_fallback_on_empty_frame()
    test_parallel_inpaint_execution()
    test_dual_mode_auto_cache_reuse()
    test_outdated_sequence_drop()
    test_clear_does_not_wipe_newer_cache()
    test_timeout_fallback_to_box()
    print("\n==============================================")
    print(">>> ALL LUNAHOOK INPAINT TESTS PASSED SUCCESSFULLY! <<<")
    print("==============================================")

