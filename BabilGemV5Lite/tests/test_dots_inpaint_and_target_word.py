import os
import sys
import unittest
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

import state
import config
from core.lunahook_service import is_only_dots, LunaHookService
import core.ocr_engine as ocr_engine
from core.ocr_engine import create_text_mask, perform_inpaint, InpaintContext, _process_words_for_learning
from core.input_sim import _do_word_translate, _find_best_word_match

USER_IMG1_PATH = ""
USER_IMG3_PATH = ""


class TestDotsInpaintAndTargetWord(unittest.TestCase):
    def setUp(self):
        config.load_config()
        state.ui_queue = __import__("queue").Queue()

    def test_01_is_only_dots_classification(self):
        """Validates that pure silence/dot lines are accurately distinguished from lines with dialogue."""
        positive_cases = [
            "「……」",
            "「…………」",
            "…………",
            "……",
            "......",
            "...",
            "拓巳「……」",
            "綾瀬\n「…………」",
            "【拓巳】「……」",
            "[拓巳] …………",
            '[Ayase] "......"',
            "綾瀬: ……",
            "――",
            "──",
            "。。。",
            "・",
            "···",
            "",
            "   ",
            "\n\t",
            "『拓巳』「……」",
            "拓巳「」",
            "(……)",
            "[……]",
            "【……】",
        ]
        for text in positive_cases:
            self.assertTrue(is_only_dots(text), f"Expected True for '{text}'")

        negative_cases = [
            "「拓巳……」",
            "拓巳",
            "あ……",
            "Hello...",
            "はい",
            '[Ayase] "What is that?"',
            "拓巳「誰だ？」",
            "何？",
            "(Help)",
            "[Run]",
            "(Attack)",
            "(Yes)",
            "[Ayase]",
            "拓巳:",
            "【Choices】",
        ]
        for text in negative_cases:
            self.assertFalse(is_only_dots(text), f"Expected False for '{text}'")

    def test_02_trailing_dots_row_expansion_on_user_image(self):
        """Verifies that trailing dots outside the DBNet bounding box are captured and cleanly inpainted on actual game image."""
        if not os.path.exists(USER_IMG1_PATH):
            self.skipTest("User image 1 not found on disk")

        img1 = cv2.imread(USER_IMG1_PATH)
        self.assertIsNotNone(img1)

        # DBNet bounding box in img1 covers [75, 16] to [314, 86], but trailing dots extend to x=380
        raw_box = [[[75.0, 16.0], [314.0, 17.0], [314.0, 86.0], [75.0, 85.0]], ("", 1.0)]
        groups = [[raw_box]]

        # Generate mask with row baseline expansion
        mask = create_text_mask(img1, groups, is_only_dots=False)
        self.assertIsNotNone(mask)

        # Verify that trailing dots region (x=314 to 380) has significant mask coverage
        trailing_mask_count = cv2.countNonZero(mask[16:86, 314:385])
        self.assertGreater(trailing_mask_count, 500, f"Expected >500 mask pixels in trailing dots region, got {trailing_mask_count}")

        # Inpaint and verify that extreme stroke pixels (0 or 255) are eliminated
        clean = perform_inpaint(img1, mask)
        trailing_clean = clean[16:86, 314:380]
        # In the original image, text strokes reached 0 and 255; in clean inpaint, extremes must be gone
        trailing_gray = cv2.cvtColor(trailing_clean, cv2.COLOR_BGR2GRAY)
        min_val, max_val = trailing_gray.min(), trailing_gray.max()
        self.assertGreater(min_val, 15, f"Expected inpaint to eliminate black outline (min > 15), got min={min_val}")
        self.assertLess(max_val, 245, f"Expected inpaint to eliminate white stroke (max < 245), got max={max_val}")

    def test_03_inter_box_dots_inpainting_on_user_image_3(self):
        """Verifies that inter-box gap dots in pure silence diags are masked and inpainted cleanly."""
        if not os.path.exists(USER_IMG3_PATH):
            self.skipTest("User image 3 not found on disk")

        img3 = cv2.imread(USER_IMG3_PATH)
        self.assertIsNotNone(img3)

        # Two fragmented DBNet boxes leaving a gap between 366 and 453 where dots reside
        box_a = [[[213.0, 24.0], [366.0, 21.0], [367.0, 52.0], [213.0, 55.0]], ("", 1.0)]
        box_b = [[[453.0, 28.0], [481.0, 28.0], [481.0, 52.0], [453.0, 52.0]], ("", 1.0)]
        groups = [[box_a, box_b]]

        mask = create_text_mask(img3, groups, is_only_dots=True)
        gap_mask_count = cv2.countNonZero(mask[20:55, 366:453])
        self.assertGreater(gap_mask_count, 100, f"Expected gap dots to be masked, got {gap_mask_count} pixels")

        clean = perform_inpaint(img3, mask)
        gap_clean = clean[20:55, 366:453]
        # img3 dialogue background is cyan (B > 110, G > 95, R ~ 0); verify dominant blue channel eliminates black outline
        self.assertGreater(gap_clean[:, :, 0].min(), 5)
        self.assertLess(gap_clean.max(), 250)

    def test_04_zero_box_pure_dots_fallback(self):
        """Verifies that when text_groups is empty, create_text_mask returns an empty mask to avoid hallucinated orange artifacts."""
        frame = np.full((150, 600, 3), (40, 140, 210), dtype=np.uint8)

        # Call create_text_mask with empty text_groups
        mask = create_text_mask(frame, [], is_only_dots=True)
        self.assertEqual(cv2.countNonZero(mask), 0, "Expected empty mask when text_groups is empty to prevent orange smudges on hair/face")

    def test_05_lunahook_silence_translation_bypass(self):
        """Verifies that is_only_dots lines bypass translation API completely and render clean background."""
        svc = LunaHookService.get_instance()
        svc._current_sequence_id = 42

        # Configure state
        state.lunahook_mode = True
        state.lunahook_render_mode = "inpaint"
        state.lunahook_send_to_box = True
        state.lunahook_current_sequence_id = 42

        # Set up a fake dialogue frame (200x50)
        fake_frame = np.full((50, 200, 3), (120, 80, 40), dtype=np.uint8)
        state.lunahook_inpaint_region = [100, 100, 300, 150]

        # Mock capture_screen to return our fake frame
        orig_capture = ocr_engine.capture_screen
        ocr_engine.capture_screen = lambda **kwargs: fake_frame.copy()

        try:
            # Set pending text as pure dots
            svc.pending_text = "「…………」"
            svc.pending_thread = {"name": "TestHook"}

            # Track whether translation step was invoked
            trans_invoked = []
            import core.translation as trans_mod
            orig_trans_step = trans_mod.translate_lunahook_step
            trans_mod.translate_lunahook_step = lambda *args, **kwargs: trans_invoked.append(args)

            try:
                svc._perform_translation(seq_id=42)
                # Translation API must NOT be called for silence
                self.assertEqual(len(trans_invoked), 0, "Translation step should NOT be called for pure dots/silence")

                # UI queue must have received the show inpaint callback with clean background
                callbacks = []
                while not state.ui_queue.empty():
                    callbacks.append(state.ui_queue.get())
                self.assertGreater(len(callbacks), 0, "UI queue must contain render callbacks")

                # State translations must be cleared
                self.assertEqual(state.last_translated_text, "")
                self.assertEqual(state.last_turkish_translation, "")
            finally:
                trans_mod.translate_lunahook_step = orig_trans_step
        finally:
            ocr_engine.capture_screen = orig_capture

    def test_06_target_word_english_to_turkish_lookup(self):
        """Verifies that Target Word in LunaHook mode translates English words to Turkish via fast API."""
        state.lunahook_mode = True
        state.lunahook_dual_translate_enabled = False
        state.source_lang = "ja"
        state.target_lang = "en"
        state.lunahook_stage2_tgt = "tr"
        state.word_learning_enabled = True
        state.in_game_word_translate = True

        # 1. Update vocabulary with English text
        sample_english = '[Takumi] "Don\'t speak such nonsense, you monster."'
        _process_words_for_learning(sample_english, force=True)

        self.assertIn("nonsense", state.word_pool)
        self.assertIn("monster", state.word_pool)

        # 2. Mock overlay instance to capture notification cards
        class MockOverlay:
            def __init__(self):
                self.messages = []
            def show_message(self, msg, delay=1.5):
                self.messages.append(msg)

        mock_overlay = MockOverlay()
        state.overlay_instance = mock_overlay

        # 3. Test typing prefix 'non' matching 'nonsense'
        status, match_word, prefix, matches = _find_best_word_match("non", state.word_pool)
        self.assertIn(status, ["unique", "exact"])
        self.assertEqual(match_word, "nonsense")

        # 4. Perform word translate
        state.translation_engine = "google"
        state.lunahook_stage1_engine = "google"
        _do_word_translate(match_word)

        # Drain UI queue
        while not state.ui_queue.empty():
            cb = state.ui_queue.get()
            try:
                cb()
            except Exception as e:
                self.fail(f"UI callback error: {e}")

        self.assertGreater(len(mock_overlay.messages), 0, "Overlay notification must be shown")
        displayed = mock_overlay.messages[0]
        print(f"Target word displayed message: {displayed}")
        self.assertTrue(displayed.startswith("[nonsense] ->"), f"Message format incorrect: {displayed}")
        # Translation of nonsense in Turkish is typically 'saçmalık' or 'anlamsız'
        tr_part = displayed.split("->")[1].strip().lower()
        self.assertTrue(any(cand in tr_part for cand in ["saçma", "saçmalık", "anlamsız"]), f"Expected Turkish translation of nonsense, got '{tr_part}'")

    def test_07_lunahook_page_target_word_decoupling(self):
        """Verifies that LunaHookPage target word checkbox is decoupled from dual translation state."""
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if not app:
            app = QApplication(sys.argv)

        class MockToolsPage:
            def _get_trans_engines_map(self):
                return {"google_api": "Google API", "google": "Chrome"}
            def _fmt_engine_disp(self, eng):
                return eng

        class MockMainWindow:
            def __init__(self):
                self.pages = {"tools": MockToolsPage()}
            def _get_trans_engines_map(self):
                return {"google_api": "Google API", "google": "Chrome"}
            def _fmt_engine_disp(self, eng):
                return eng
            def refresh_dashboard(self):
                pass
            def update_status(self):
                pass

        mock_main = MockMainWindow()
        from ui.pages.lunahook_page import LunaHookPage
        page = LunaHookPage(main_window=mock_main)

        # Check that target word checkbox is enabled even when dual translate is False
        state.lunahook_dual_translate_enabled = False
        page.populate_lunahook_dual_settings()
        self.assertTrue(page.lunahook_target_word_cb.isEnabled(), "Target Word checkbox must remain enabled when dual translate is off")

        # Toggling dual translate off must NOT disable or uncheck target word
        page.lunahook_target_word_cb.setChecked(True)
        self.assertTrue(state.word_learning_enabled)

        page.on_lunahook_dual_enable_toggled(False)
        self.assertTrue(page.lunahook_target_word_cb.isEnabled())
        self.assertTrue(page.lunahook_target_word_cb.isChecked())
        self.assertTrue(state.word_learning_enabled)

    def test_08_ui_app_target_word_decoupling(self):
        """Verifies that BabilApp._sync_settings does NOT disable or uncheck lunahook_target_word_cb."""
        from PySide6.QtWidgets import QApplication, QCheckBox
        app = QApplication.instance()
        if not app:
            app = QApplication(sys.argv)

        from ui.app import BabilApp
        dummy_cb = QCheckBox("Target Word")
        dummy_app = type("DummyApp", (), {
            "lunahook_target_word_cb": dummy_cb,
            "target_word_cb": QCheckBox("Target Word OCR"),
        })()

        state.word_learning_enabled = True
        state.lunahook_dual_translate_enabled = False

        # Execute sync settings logic
        BabilApp._sync_settings(dummy_app)

        self.assertTrue(dummy_cb.isEnabled(), "Target Word checkbox must remain enabled in BabilApp")
        self.assertTrue(dummy_cb.isChecked(), "Target Word checkbox must remain checked when state.word_learning_enabled is True")

    def test_09_silence_clean_overlay_hide(self):
        """Verifies that finish_lunahook_inpaint_render cleanly hides overlay on silence without artifacts."""
        state.lunahook_current_sequence_id = 99
        state.last_rendered_envelopes = [(50, 40, 450, 100)]
        fake_clean = np.full((150, 500, 3), 180, dtype=np.uint8)
        ctx = InpaintContext(
            frame=fake_clean,
            clean_img=fake_clean,
            text_groups=[],
            geom=[100, 200, 500, 150],
            seq_id=99,
            has_boxes=False
        )

        state.accumulated_inpaint_canvas = "stale_canvas"
        while not state.ui_queue.empty():
            state.ui_queue.get_nowait()

        ocr_engine.finish_lunahook_inpaint_render("", ctx, seq_id=99, is_only_dots=True)

        self.assertIsNone(state.accumulated_inpaint_canvas)
        self.assertFalse(state.lunahook_inpaint_visible)
        self.assertEqual(state.accumulated_envelopes, [])
        self.assertFalse(state.ui_queue.empty(), "UI queue must receive hide overlay callback")

    def test_10_target_word_turkish_keyboard_normalization(self):
        """Verifies that Turkish keyboard inputs (ı, ş, ç, ğ, etc.) match English and target words correctly."""
        from core.input_sim import _normalize_tr_chars, _find_best_word_match
        self.assertEqual(_normalize_tr_chars("ınformasyon"), "informasyon")
        self.assertEqual(_normalize_tr_chars("şapka"), "sapka")
        self.assertEqual(_normalize_tr_chars("ÇİÇEK"), "cicek")

        pool = ["information", "sumei", "school", "monster"]
        # Turkish keyboard typing 'ınf' should match 'information'
        status, match_word, prefix, matches = _find_best_word_match("ınf", pool)
        self.assertEqual(status, "unique")
        self.assertEqual(match_word, "information")

        # Typing 'sum' matches 'sumei'
        status, match_word, prefix, matches = _find_best_word_match("sum", pool)
        self.assertEqual(status, "unique")
        self.assertEqual(match_word, "sumei")

    def test_11_target_word_pool_reset_per_cycle(self):
        """Verifies that vocabulary and typing buffer reset per translation cycle and do not leak across sentences."""
        state.word_pool = []
        state.word_map = {}
        state.typing_buffer = "sum"
        state.word_learning_enabled = True

        sentence1 = "The Sumei academy badge is famous."
        _process_words_for_learning(sentence1, force=True)
        self.assertIn("sumei", state.word_pool)
        self.assertIn("academy", state.word_pool)
        self.assertEqual(state.typing_buffer, "")

        # Simulate user typing a prefix
        state.typing_buffer = "so"

        sentence2 = "Do not speak nonsense."
        _process_words_for_learning(sentence2, force=True)
        # Sentence 1 words must be completely cleared when Sentence 2 arrives
        self.assertIn("nonsense", state.word_pool)
        self.assertNotIn("sumei", state.word_pool)
        self.assertNotIn("academy", state.word_pool)
        self.assertNotIn("sumei", state.word_map)
        self.assertEqual(state.typing_buffer, "")

        # When silence or empty text is processed, word pool is cleared
        _process_words_for_learning("", force=True)
        self.assertEqual(state.word_pool, [])
        self.assertEqual(state.word_map, {})
        self.assertEqual(state.typing_buffer, "")

    def test_12_lunahook_stamps_full_selected_region(self):
        """Verifies that the entire user-selected inpaint region is stamped with full alpha to prevent typewriter text overflow."""
        img_h, img_w = 400, 600
        clean_img = np.full((img_h, img_w, 3), 120, dtype=np.uint8)

        # Single dialogue line located near top of dialogue region (y: 30 to 70)
        box = [[np.array([[50, 30], [250, 30], [250, 70], [50, 70]], dtype=np.int32), ("す、すみませんっ", 0.95)]]
        text_groups = [box]

        res_pil, envelope = ocr_engine.draw_lunahook_inpaint_text(
            clean_img, "[Yui] I-I'm sorry.", text_groups=text_groups, target_font_size=20, detected_char_h=30
        )

        self.assertEqual(res_pil.mode, "RGBA")
        arr = np.array(res_pil)

        # Envelope must cover the entire user-selected region
        self.assertEqual(envelope, (0, 0, img_w, img_h))

        # Entire canvas must have full opacity (alpha == 255) to prevent procedural shrinking
        self.assertTrue((arr[:, :, 3] == 255).all())

    def test_13_target_word_single_char_prefix_debounced(self):
        """Verifies that single-character unique matches are debounced rather than triggered instantly."""
        from core.input_sim import _find_best_word_match
        pool = ["sorry", "monster", "academy"]
        # Prefix 's' uniquely matches 'sorry'
        status, target_word, prefix, matches = _find_best_word_match("s", pool)
        self.assertEqual(status, "unique")
        self.assertEqual(target_word, "sorry")
        self.assertEqual(len(prefix), 1)

        # Prefix 'so' also matches 'sorry' with prefix length 2
        status2, target_word2, prefix2, matches2 = _find_best_word_match("so", pool)
        self.assertEqual(status2, "unique")
        self.assertEqual(target_word2, "sorry")
        self.assertEqual(len(prefix2), 2)

    def test_14_learned_text_idempotence_preserves_typing_buffer(self):
        """Verifies that re-processing identical text (e.g. repeated OCR frame) does NOT wipe the typing buffer."""
        state.word_pool = []
        state.typing_buffer = ""
        state.last_learned_text = ""
        state.word_learning_enabled = True

        sentence = "I am sorry for the delay."
        _process_words_for_learning(sentence, force=True)
        self.assertIn("sorry", state.word_pool)
        self.assertEqual(state.last_learned_text, sentence)

        # Simulate user currently typing 'so'
        state.typing_buffer = "so"

        # Another cycle with identical text (same screen frame)
        _process_words_for_learning(sentence, force=True)
        # Buffer must NOT be wiped
        self.assertEqual(state.typing_buffer, "so")

        # When a different sentence arrives, buffer is wiped
        _process_words_for_learning("New sentence arrives.", force=True)
        self.assertEqual(state.typing_buffer, "")
        self.assertNotIn("sorry", state.word_pool)

    def test_15_stale_word_eviction_prevents_old_so_and_rimi_matches(self):
        """Verifies that stale words from past dialogues ('so', 'rimi') cannot match in a new sentence ('sorry')."""
        from core.input_sim import _find_best_word_match
        state.word_pool = []
        state.word_map = {}
        state.word_learning_enabled = True

        # Dialogue 1 had "rimi" and "so"
        _process_words_for_learning("Rimi is so fast.", force=True)
        self.assertIn("rimi", state.word_pool)
        self.assertIn("so", state.word_pool)

        # Dialogue 2 only has "sorry"
        _process_words_for_learning("[Yui] I-I'm sorry.", force=True)
        self.assertIn("sorry", state.word_pool)
        self.assertNotIn("rimi", state.word_pool)
        self.assertNotIn("so", state.word_pool)

        # Typing 'r' should have NO match (status 'none') since 'rimi' was evicted
        status_r, target_r, prefix_r, matches_r = _find_best_word_match("r", state.word_pool)
        self.assertEqual(status_r, "none")
        self.assertIsNone(target_r)

        # Typing 'so' matches 'sorry' (prefix 'so', len 2), not old 'so'
        status_so, target_so, prefix_so, matches_so = _find_best_word_match("so", state.word_pool)
        self.assertEqual(status_so, "unique")
        self.assertEqual(target_so, "sorry")
        self.assertEqual(prefix_so, "so")


if __name__ == "__main__":
    unittest.main()
