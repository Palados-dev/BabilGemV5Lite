# -*- coding: utf-8 -*-
"""
Tower of Babel - Base Page Component
Provides the base class for all application pages, including standardized card frames,
dynamic cross-page attribute lookups, and method dispatch.
"""

from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel

METHOD_TO_PAGE_MAP = {'_qt_auto': 'dashboard', '_qt_live': 'dashboard', '_qt_live_inpaint': 'dashboard', '_qt_target_word': 'dashboard', '_qt_bgclean': 'dashboard', '_qt_autohide': 'dashboard', '_qt_manga_aot': 'dashboard', '_qt_lama': 'dashboard', '_qt_cv2inpaint': 'dashboard', '_qt_box_translate': 'dashboard', '_qt_tsuki': 'dashboard', 'switch_to_fluid_split': 'dashboard', 'refresh_dashboard': 'dashboard', 'on_mouse_wheel_adjust_change': 'dashboard', 'on_ui_lang_change': 'dashboard', '_get_screenshot_formats_map': 'settings', '_get_screenshot_cg_formats_map': 'settings', '_get_format_safe_zone': 'settings', '_update_screenshot_quality_label': 'settings', '_update_screenshot_cg_quality_label': 'settings', '_update_screenshot_speed_label': 'settings', '_update_screenshot_cg_speed_label': 'settings', '_update_screenshot_safe_zones': 'settings', 'on_screenshot_format_change': 'settings', 'on_screenshot_cg_mode_toggle': 'settings', 'on_screenshot_cg_format_change': 'settings', 'on_screenshot_cg_quality_slider': 'settings', '_update_screenshot_cg_format_desc': 'settings', 'on_screenshot_speed_slider': 'settings', '_update_screenshot_speed_ui': 'settings', 'on_screenshot_cg_speed_slider': 'settings', '_update_screenshot_cg_speed_ui': 'settings', 'on_screenshot_quality_slider': 'settings', '_update_screenshot_format_desc': 'settings', 'on_screenshot_raw_browse': 'settings', 'on_screenshot_raw_clear_path': 'settings', 'on_screenshot_raw_open_folder': 'settings', 'on_screenshot_raw_path_changed': 'settings', 'on_screenshot_proc_browse': 'settings', 'on_screenshot_proc_clear_path': 'settings', 'on_screenshot_proc_open_folder': 'settings', 'on_screenshot_proc_path_changed': 'settings', '_update_screenshot_path_status': 'settings', 'on_ocr_tier_change': 'settings', '_on_rapid_fast_change': 'settings', '_on_smart_bg_filter_change': 'settings', '_on_vertical_sign_filter_change': 'settings', '_update_ocr_engine_desc': 'settings', 'on_target_word_cb': 'settings', 'on_target_word_block_cb': 'settings', 'populate_excluded_keys_ui': 'settings', 'start_listen_excluded_key': 'settings', 'start_listen_add_excluded_key': 'settings', 'remove_excluded_key': 'settings', 'clear_all_excluded_keys': 'settings', 'on_wl_interval_slider': 'settings', 'on_word_delay_slider': 'settings', '_refresh_appearance_ui': 'appearance', '_create_preset_card': 'appearance', '_create_token_customizer_widget': 'appearance', 'on_theme_branch_change': 'appearance', 'on_select_preset': 'appearance', 'on_reset_theme_colors': 'appearance', 'on_reset_all_theme': 'appearance', 'on_pick_token_color': 'appearance', 'on_live_subtitle_cb': 'livesub', 'on_live_inpaint_cb': 'livesub', 'on_live_keep_visible_cb': 'livesub', 'on_live_tsuki_mode_cb': 'livesub', 'on_live_ocr_slider': 'livesub', 'on_live_text_color_change': 'livesub', 'on_live_stroke_cb': 'livesub', 'on_live_subtitle_font_size_slider': 'livesub', 'refresh_anime4k_hotkey_labels': 'anime4k', '_update_anime4k_gpu_badge': 'anime4k', '_update_anime4k_btn_theme': 'anime4k', '_update_borderless_btn_theme': 'anime4k', 'populate_anime4k_windows': 'anime4k', 'on_anime4k_window_changed': 'anime4k', 'on_anime4k_enable_changed': 'anime4k', 'on_anime4k_fill_changed': 'anime4k', 'on_anime4k_ss_changed': 'anime4k', 'on_anime4k_mode_changed': 'anime4k', 'on_anime4k_fps_changed': 'anime4k', 'launch_anime4k_scale': 'anime4k', 'on_borderless_shortcut_clicked': 'anime4k', 'on_borderless_shortcut_cleared': 'anime4k', 'toggle_borderless_fullscreen_action': 'anime4k', 'listen_hook': 'keybinds', 'start_listen_global': 'keybinds', 'start_listen_profile': 'keybinds', 'start_listen_sim': 'keybinds', 'add_sim': 'keybinds', 'delete_sim': 'keybinds', 'clear_global_bind': 'keybinds', 'clear_profile_bind': 'keybinds', 'populate_keybinds': 'keybinds', 'apply_keybindings': 'keybinds', '_build_textractor': 'lunahook', '_update_textractor_install_status': 'lunahook', 'on_textractor_mode_toggled': 'lunahook', 'on_textractor_install_clicked': 'lunahook', 'on_lunahook_browse_clicked': 'lunahook', 'on_lunahook_game_cleared': 'lunahook', 'on_lunahook_file_dropped': 'lunahook', 'on_lunahook_launch_clicked': 'lunahook', 'populate_textractor_processes': 'lunahook', 'on_textractor_proc_changed': 'lunahook', '_refresh_saved_hooks_combo': 'lunahook', 'on_textractor_attach_clicked': 'lunahook', 'on_textractor_detach_clicked': 'lunahook', 'on_lunahook_delay_changed': 'lunahook', 'on_textractor_send_hook_clicked': 'lunahook', 'on_textractor_del_hook_clicked': 'lunahook', 'on_textractor_stream_changed': 'lunahook', 'on_textractor_box_toggled': 'lunahook', 'on_textractor_auto_reconn_toggled': 'lunahook', 'on_lunahook_auto_hide_toggled': 'lunahook', 'on_lunahook_render_mode_changed': 'lunahook', 'on_lunahook_inpaint_engine_changed': 'lunahook', 'on_lunahook_select_region_clicked': 'lunahook', 'on_textractor_edit_box_clicked': 'lunahook', 'populate_lunahook_dual_settings': 'lunahook', '_check_and_start_dual_chrome': 'lunahook', 'on_lunahook_dual_enable_toggled': 'lunahook', 'on_lunahook_target_word_toggled': 'lunahook', 'on_lunahook_dual_mode_changed': 'lunahook', 'on_lunahook_dual_s1_changed': 'lunahook', 'on_lunahook_dual_s2_changed': 'lunahook', 'on_lunahook_dual_shortcut_clicked': 'lunahook', 'refresh_lunahook_shortcut_btn': 'lunahook', 'populate_lunahook_regex_table': 'lunahook', 'on_lunahook_regex_master_toggled': 'lunahook', 'on_lunahook_regex_toggle_clicked': 'lunahook', 'on_lunahook_regex_add_clicked': 'lunahook', 'on_lunahook_regex_del_clicked': 'lunahook', 'on_lunahook_copy_latest': 'lunahook', 'on_lunahook_copy_all': 'lunahook', 'on_lunahook_clear_log': 'lunahook', '_filter_lunahook_logs': 'lunahook', '_render_log_entry_html': 'lunahook', '_on_service_thread_discovered': 'lunahook', '_on_service_text_received': 'lunahook', '_on_service_status_changed': 'lunahook', 'copy_log_item': 'logs', 'append_sys': 'logs', 'append_ocr': 'logs', 'show_ocr_history_modal': 'logs', 'show_trans_history_modal': 'logs', 'update_ocr_count': 'logs', 'update_trans_count': 'logs', 'append_trans': 'logs', 'trigger_auto': 'logs', 'trigger_input_lock': 'logs', 'on_lang_change': 'tools', 'on_target_lang_change': 'tools', 'on_select_chrome_button': 'tools', 'on_clear_chrome_cache_click': 'tools', 'on_auto_start_chrome_cb': 'tools', 'on_chrome_daemon_cb': 'tools', '_get_trans_engines_map': 'tools', 'on_trans_engine_change': 'tools', '_fmt_engine_disp': 'tools', '_update_trans_engine_desc': 'tools', 'on_browse_models_folder': 'tools', 'refresh_local_models_ui': 'tools', '_async_switch_local_model': 'tools', 'on_local_model_changed': 'tools', 'on_purge_local_vram': 'tools', '_update_vram_status_ui': 'tools', 'on_model_download_click': 'tools', 'on_delete_active_model_click': 'tools', 'confirm_delete_model': 'tools', 'on_custom_model_download_click': 'tools', 'toggle_local_model_vram': 'tools', 'on_auto_load_local_model_cb': 'tools', 'update_font_combo': 'tools', 'on_fav_font_click': 'tools', 'on_text_font_bold_change': 'tools', 'on_text_font_change': 'tools', 'pick_trans_text_color': 'tools', 'pick_trans_stroke_color': 'tools', 'on_trans_stroke_change': 'tools', 'on_trans_stroke_width_change': 'tools', 'on_inpaint_font_auto_toggled': 'tools', 'on_inpaint_font_size_changed': 'tools', 'update_trans_preview': 'tools', 'add_new_profile': 'tools', 'rename_current_profile': 'tools', 'delete_profile': 'tools', 'change_profile': 'tools', 'trigger_engine': 'tools', 'toggle_engine_service': 'tools', 'show_profile_details_modal': 'tools', '_set_box_tab': 'tools', 'on_luna_font_change': 'tools', 'on_luna_font_bold_change': 'tools', 'on_luna_box_style_change': 'tools', 'on_luna_accent_change': 'tools', 'on_luna_opacity_change': 'tools', 'on_luna_font_size_change': 'tools', 'on_luna_text_color_change': 'tools', 'on_luna_stroke_change': 'tools', 'on_enable_luna_box_edit': 'tools', 'on_reset_luna_box_geom': 'tools', 'on_live_sub_box_style_change': 'tools', 'on_live_sub_bg_mode_change': 'tools', 'on_live_sub_border_color_change': 'tools', 'on_enable_live_sub_edit': 'tools', 'on_reset_live_sub_geom': 'tools', '_update_pm_desc': 'tools', 'on_placement_mode_changed': 'tools', 'on_custom_mult_changed': 'tools', 'on_custom_ratio_changed': 'tools', 'on_auto_hide_cb': 'tools', 'on_auto_hide_slider': 'tools'}


class BasePage(QWidget):
    """Base class for all Babil application pages."""

    def __init__(self, main_window=None, parent=None):
        qparent = parent if isinstance(parent, QWidget) else (main_window if isinstance(main_window, QWidget) else None)
        super().__init__(qparent)
        self.main_window = main_window

    def __getattr__(self, name):
        """Delegates attribute and method lookups to the main window orchestrator without recursion."""
        mw = self.__dict__.get("main_window")
        if mw is not None:
            if name in mw.__dict__ or hasattr(type(mw), name) or name in METHOD_TO_PAGE_MAP:
                return getattr(mw, name)
            if "pages" in mw.__dict__:
                for p in mw.pages.values():
                    if name in p.__dict__:
                        return getattr(p, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def _card(self, parent, title="", icon=""):
        """Creates a standardized card frame container with header and body layouts."""
        card = QFrame(parent)
        card.setObjectName("Card")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 14)
        card_layout.setSpacing(10)

        if title:
            hdr = QWidget()
            hl = QHBoxLayout(hdr)
            hl.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            card.hdr_label = lbl
            card.hdr_icon = icon
            hl.addWidget(lbl)
            hl.addStretch()
            if icon:
                il = QLabel(icon)
                il.setObjectName("CardIcon")
                card.hdr_icon_lbl = il
                hl.addWidget(il)
            else:
                card.hdr_icon_lbl = None
            card_layout.addWidget(hdr)
        else:
            card.hdr_label = None
            card.hdr_icon = ""
            card.hdr_icon_lbl = None

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.addWidget(body)
        card.body_layout = body_layout
        return card

    def retranslate_ui(self):
        """Retranslates all text strings on the page. Overridden by subclasses."""
        pass

    def apply_theme(self, theme_C=None):
        """Applies dynamic theme colors to the page widgets. Overridden by subclasses."""
        pass
