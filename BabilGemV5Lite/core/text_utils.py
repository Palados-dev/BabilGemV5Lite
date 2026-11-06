import math
import numpy as np

def is_cjk_char(ch):
    """Checks if character is Chinese/Japanese/Korean (Kanji, Hiragana, Katakana, Hanzi, Hangul)."""
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF or   # CJK Unified Ideographs (Kanji/Hanzi)
        0x3400 <= code <= 0x4DBF or   # CJK Extension A
        0x3040 <= code <= 0x309F or   # Hiragana
        0x30A0 <= code <= 0x30FF or   # Katakana
        0x31F0 <= code <= 0x31FF or   # Katakana Phonetic Extensions
        0xFF65 <= code <= 0xFF9F or   # Halfwidth Katakana
        0xAC00 <= code <= 0xD7AF or   # Hangul Syllables
        0x1100 <= code <= 0x11FF or   # Hangul Jamo
        0x3000 <= code <= 0x303F      # CJK Symbols and Punctuation
    )

def is_latin_or_alnum(ch):
    code = ord(ch)
    return (
        (0x0041 <= code <= 0x005A) or  # A-Z
        (0x0061 <= code <= 0x007A) or  # a-z
        (0x0030 <= code <= 0x0039) or  # 0-9
        (0x00C0 <= code <= 0x024F)     # Extended Latin (Turkish, European accents)
    )

def get_box_geometry(box):
    """Returns (x_min, y_min, x_max, y_max, width, height, center_x, center_y)."""
    pts = np.array(box[0])
    x_min = float(np.min(pts[:, 0]))
    x_max = float(np.max(pts[:, 0]))
    y_min = float(np.min(pts[:, 1]))
    y_max = float(np.max(pts[:, 1]))
    w = max(1.0, x_max - x_min)
    h = max(1.0, y_max - y_min)
    cx = (x_min + x_max) / 2.0
    cy = (y_min + y_max) / 2.0
    return x_min, y_min, x_max, y_max, w, h, cx, cy

def box_edge_distance(b1_geom, b2_geom):
    """Calculates true edge-to-edge Euclidean gap between two bounding boxes."""
    x1_min, y1_min, x1_max, y1_max = b1_geom[0], b1_geom[1], b1_geom[2], b1_geom[3]
    x2_min, y2_min, x2_max, y2_max = b2_geom[0], b2_geom[1], b2_geom[2], b2_geom[3]
    
    dx = max(0.0, x1_min - x2_max, x2_min - x1_max)
    dy = max(0.0, y1_min - y2_max, y2_min - y1_max)
    return math.hypot(dx, dy)

def find_text_clusters(boxes, max_link_dist=None):
    """Groups boxes into spatial clusters where adjacent boxes are within edge-to-edge max_link_dist."""
    n = len(boxes)
    if n == 0:
        return []
    geoms = [get_box_geometry(b) for b in boxes]
    
    if max_link_dist is None:
        heights = [g[5] for g in geoms]
        median_h = float(np.median(heights)) if heights else 24.0
        max_link_dist = max(75.0, median_h * 2.5)
        
    adj = {i: [] for i in range(n)}
    
    for i in range(n):
        for j in range(i + 1, n):
            dist = box_edge_distance(geoms[i], geoms[j])
            if dist <= max_link_dist:
                adj[i].append(j)
                adj[j].append(i)
                
    visited = set()
    clusters = []
    for i in range(n):
        if i not in visited:
            cluster = []
            queue = [i]
            visited.add(i)
            while queue:
                curr = queue.pop(0)
                cluster.append(curr)
                for neighbor in adj[curr]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            clusters.append(cluster)
    return clusters

def apply_smart_bg_filter(ocr_boxes, source_lang=None):
    """
    Applies the 3-Layer Smart Background & Signboard Filter:
    1. Dominant Language & Script Filter (prunes minority CJK shop signs in English games, or stray Latin junk in Japanese games).
    2. Vertical Signboard Filter (detects tall vertical signboards on buildings; toggleable for vertical games).
    3. Distant + Short Character Filter (removes isolated 1-3 character outlier boxes far from the main text).
    """
    if not ocr_boxes or len(ocr_boxes) <= 0:
        return ocr_boxes

    import state
    if not getattr(state, "smart_bg_filter_enabled", True):
        return ocr_boxes

    req_lang = (source_lang or getattr(state, "source_lang", "en")).lower()
    filter_vertical = getattr(state, "filter_vertical_signs", True)

    current_boxes = list(ocr_boxes)

    def extract_text(b):
        if isinstance(b[1], (tuple, list)):
            return str(b[1][0])
        return str(b[1])

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 1: Dominant Language & Script Filter
    # ──────────────────────────────────────────────────────────────────────────
    total_latin = 0
    total_cjk = 0
    total_cyrillic = 0
    for b in current_boxes:
        txt = extract_text(b)
        for ch in txt:
            if is_cjk_char(ch):
                total_cjk += 1
            elif is_latin_or_alnum(ch):
                total_latin += 1
            elif 0x0400 <= ord(ch) <= 0x04FF:
                total_cyrillic += 1

    total_chars = total_latin + total_cjk + total_cyrillic

    if total_chars > 0:
        latin_ratio = total_latin / total_chars
        cjk_ratio = total_cjk / total_chars

        filtered_boxes_l1 = []
        for b in current_boxes:
            txt = extract_text(b)
            box_cjk = sum(1 for c in txt if is_cjk_char(c))
            box_latin = sum(1 for c in txt if is_latin_or_alnum(c))
            box_total = box_cjk + box_latin

            # Scenario A: English / Latin Dominant Game (or source_lang == 'en' with dominant Latin text)
            if (latin_ratio >= 0.75 or req_lang in ["en", "fr", "de", "es", "it", "pt", "tr"]) and latin_ratio > 0.40:
                # If a box is purely or predominantly CJK (Japanese Kanji/Kana signs) without Latin letters:
                if box_cjk > 0 and box_latin == 0:
                    continue  # Filter out background CJK shop sign!
                if box_total > 0 and (box_cjk / box_total) >= 0.60:
                    continue

            # Scenario B: Japanese / CJK Dominant Game (or source_lang == 'ja' with dominant CJK text)
            elif (cjk_ratio >= 0.75 or req_lang in ["ja", "zh", "zh-cn", "zh-tw", "ko"]) and cjk_ratio > 0.40:
                # If a box is an isolated short Latin badge (<= 3 chars, e.g. "2F", "OK", "x", "||") without CJK context:
                if box_latin > 0 and box_cjk == 0 and len(txt.strip()) <= 3:
                    continue  # Filter out background Latin noise!

            filtered_boxes_l1.append(b)
        current_boxes = filtered_boxes_l1

    if not current_boxes:
        return ocr_boxes

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 2: Vertical Signboard Filter (Height >> Width on building signs)
    # ──────────────────────────────────────────────────────────────────────────
    if filter_vertical and len(current_boxes) > 1:
        filtered_boxes_l2 = []
        for b in current_boxes:
            txt = extract_text(b).strip()
            _, _, _, _, w, h, _, _ = get_box_geometry(b)
            aspect_ratio = h / w

            # Vertical signs typically have h/w >= 1.6 and are relatively short (<= 6 characters column)
            is_vertical_sign = (aspect_ratio >= 1.6) and (len(txt) <= 6)
            
            # Preserve dialogue if it has dialogue quotes/punctuation (e.g. 「...」 or "...")
            has_dialogue_punct = any(p in txt for p in ['"', '“', '”', '「', '」', '『', '』'])
            if is_vertical_sign and not has_dialogue_punct:
                continue  # Filter out vertical signboard!
            
            filtered_boxes_l2.append(b)
        current_boxes = filtered_boxes_l2

    if not current_boxes:
        return ocr_boxes

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 3: Outlier & Background Artifact Filter
    # ──────────────────────────────────────────────────────────────────────────
    if len(current_boxes) > 1:
        geoms = [get_box_geometry(b) for b in current_boxes]
        heights = [g[5] for g in geoms]
        median_h = float(np.median(heights)) if heights else 24.0
        
        # Dynamic link distance: links words within dialogue blocks (up to 2.5x font height)
        link_dist = max(75.0, median_h * 2.5)
        clusters = find_text_clusters(current_boxes, max_link_dist=link_dist)
        
        lengths = []
        import re
        for b in current_boxes:
            txt = extract_text(b).strip()
            clean_alnum = "".join(c for c in txt if is_latin_or_alnum(c) or is_cjk_char(c))
            lengths.append(len(clean_alnum))
            
        cluster_lengths = [sum(lengths[idx] for idx in c) for c in clusters]
        max_cluster_len = max(cluster_lengths) if cluster_lengths else 0
        
        # Identify indices of boxes that belong to large dialogue clusters (total cluster chars >= 10, or largest cluster)
        main_cluster_indices = set()
        for idx_c, c in enumerate(clusters):
            if cluster_lengths[idx_c] >= 10 or (max_cluster_len > 0 and cluster_lengths[idx_c] == max_cluster_len):
                main_cluster_indices.update(c)
        
        filtered_boxes_l3 = []
        for i, b in enumerate(current_boxes):
            txt = extract_text(b).strip()
            alnum_len = lengths[i]
            
            # Filter pure non-alphanumeric symbol junk without quotes
            has_dialogue_punct = any(p in txt for p in ['"', '“', '”', '「', '」', '『', '』', '—', '…'])
            if alnum_len == 0 and not has_dialogue_punct:
                continue

            # Check if it's a building floor / badge number (e.g. "2F", "3F", "1F", "B1")
            is_floor_badge = bool(re.match(r'^\d{1,2}[fF]$', txt))
            
            # Always preserve boxes in main dialogue cluster or with dialogue punctuation
            if i in main_cluster_indices or has_dialogue_punct:
                filtered_boxes_l3.append(b)
                continue

            if is_floor_badge:
                continue

            # Calculate true edge-to-edge distance to closest box in any main cluster
            min_dist_to_main = float('inf')
            for j in main_cluster_indices:
                dist = box_edge_distance(geoms[i], geoms[j])
                if dist < min_dist_to_main:
                    min_dist_to_main = dist
            
            # Outlier check: If an isolated box is far (> 90px or > 2.8x font height) from main dialogue,
            # and has short text (<= 7 chars, e.g. "kany", "107", "2F"), filter it!
            if min_dist_to_main > max(90.0, median_h * 2.8) and alnum_len <= 7:
                continue

            filtered_boxes_l3.append(b)
        current_boxes = filtered_boxes_l3

    return current_boxes if current_boxes else ocr_boxes

def group_text_lines(ocr_result):
    if not ocr_result: return []
    
    import state
    mode = getattr(state, "placement_mode", "Dialogue Box")

    heights = [abs(line[0][3][1] - line[0][0][1]) for line in ocr_result]
    median_h = np.median(heights) if heights else 20
    
    sorted_left_to_right = sorted(ocr_result, key=lambda x: min(x[0][0][0], x[0][3][0]))
    
    raw_lines = []
    for box in sorted_left_to_right:
        min_y = min(box[0][0][1], box[0][1][1])
        max_y = max(box[0][2][1], box[0][3][1])
        h = max_y - min_y
        
        placed = False
        for line in raw_lines:
            line_min_y = np.mean([min(b[0][0][1], b[0][1][1]) for b in line])
            line_max_y = np.mean([max(b[0][2][1], b[0][3][1]) for b in line])
            
            overlap_min = max(min_y, line_min_y)
            overlap_max = min(max_y, line_max_y)
            overlap_height = max(0, overlap_max - overlap_min)
            
            box_height = h
            line_height = line_max_y - line_min_y
            
            if overlap_height > 0.35 * min(box_height, line_height):
                line.append(box)
                line.sort(key=lambda x: min(x[0][0][0], x[0][3][0]))
                placed = True
                break
        if not placed:
            raw_lines.append([box])
            
    raw_lines = sorted(raw_lines, key=lambda line: min([min(b[0][0][1], b[0][1][1]) for b in line]))
    
    if mode in ("Accurate", "Accurate Flow"):
        return raw_lines
    
    groups = []
    if not raw_lines: return groups
    
    if len(raw_lines) == 1:
        return [raw_lines[0]]
    
    # Dialogue Box Mode (Default): Collects all dialogue lines into a unified block
    # without breaking sentences or penalizing indent / quote alignment.
    current_group = list(raw_lines[0])
    max_dialogue_gap = max(140, int(median_h * 4.5))
    
    for i in range(1, len(raw_lines)):
        prev_bottom = max([max(b[0][2][1], b[0][3][1]) for b in current_group])
        curr_top = min([min(b[0][0][1], b[0][1][1]) for b in raw_lines[i]])
        gap = max(0, curr_top - prev_bottom)
        
        if gap <= max_dialogue_gap:
            current_group.extend(raw_lines[i])
        else:
            groups.append(current_group)
            current_group = list(raw_lines[i])
            
    groups.append(current_group)
    return groups

