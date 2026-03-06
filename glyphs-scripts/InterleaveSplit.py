# MenuTitle: Interleave Split
# -*- coding: utf-8 -*-

"""
Interleave Split (UI)

功能：
- 將目前圖層「已選取路徑」逐一從中間切成兩個路徑。
- 依設定方向做錯開，並可指定錯開距離。
- 介面採勾選式，不使用一問一答對話框。
"""

from GlyphsApp import Glyphs, GSLayer, Message, OFFCURVE
from Foundation import NSPoint
try:
    from vanilla import FloatingWindow, TextBox, CheckBox, EditText, Button
except Exception:
    Message("Interleave Split", "找不到 vanilla 模組，請先在 Glyphs 的 Plugin Manager 安裝 Vanilla。")
    raise


PREF_PREFIX = "com.codex.interleaveSplit."


def mid_x(bounds):
    return bounds.origin.x + bounds.size.width * 0.5


def mid_y(bounds):
    return bounds.origin.y + bounds.size.height * 0.5


def center_of_path(path):
    b = path.bounds
    return (mid_x(b), mid_y(b))


def parse_float(value, fallback=100.0):
    try:
        return float(value)
    except Exception:
        return fallback


def selected_paths(layer):
    # 支援路徑被選取，或路徑內任一節點被選取。
    result = []
    for path in layer.paths:
        if path.selected or any(n.selected for n in path.nodes):
            result.append(path)
    return result


def oncurve_points(path):
    pts = []
    for n in path.nodes:
        if n.type != OFFCURVE:
            pts.append((float(n.position.x), float(n.position.y)))
    return pts


def polyline_lengths(points):
    lengths = []
    total = 0.0
    count = len(points)
    for i in range(count):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % count]
        dx = x2 - x1
        dy = y2 - y1
        seg_len = (dx * dx + dy * dy) ** 0.5
        lengths.append(seg_len)
        total += seg_len
    return lengths, total


def point_at_length(points, seg_lengths, distance):
    total = sum(seg_lengths)
    if total <= 0:
        return points[0]

    d = distance % total
    acc = 0.0
    count = len(points)
    for i in range(count):
        seg_len = seg_lengths[i]
        if acc + seg_len >= d:
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % count]
            if seg_len <= 1e-8:
                return (x1, y1)
            t = (d - acc) / seg_len
            return (x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        acc += seg_len
    return points[-1]


def best_halfway_cut_points(path):
    pts = oncurve_points(path)
    if len(pts) < 3:
        return None, None

    seg_lengths, total_len = polyline_lengths(pts)
    if total_len <= 1e-8:
        return None, None

    pb = path.bounds
    cx = mid_x(pb)
    cy = mid_y(pb)

    # 在路徑上取多個候選起點，找出「中點接近中心且切線最短」的一組半圈切點。
    # 這樣可避免矩形被選到對角線切法。
    sample_count = 96
    best_score = None
    best_pair = None
    for i in range(sample_count):
        s = (total_len * i) / float(sample_count)
        p1 = point_at_length(pts, seg_lengths, s)
        p2 = point_at_length(pts, seg_lengths, s + total_len * 0.5)
        mx = (p1[0] + p2[0]) * 0.5
        my = (p1[1] + p2[1]) * 0.5
        center_score = (mx - cx) ** 2 + (my - cy) ** 2
        chord_dx = p2[0] - p1[0]
        chord_dy = p2[1] - p1[1]
        chord_len2 = chord_dx * chord_dx + chord_dy * chord_dy
        # 先看中心，再用 chord 長度當 tie-breaker
        score = (center_score, chord_len2)
        if best_score is None or score < best_score:
            best_score = score
            best_pair = (p1, p2)

    if not best_pair:
        return None, None
    return best_pair


def midpoint_of_segment(a, b):
    return ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)


def edge_segments(path):
    pts = oncurve_points(path)
    segs = []
    count = len(pts)
    if count < 2:
        return segs
    for i in range(count):
        a = pts[i]
        b = pts[(i + 1) % count]
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        segs.append(
            {
                "a": a,
                "b": b,
                "dx": dx,
                "dy": dy,
                "absdx": abs(dx),
                "absdy": abs(dy),
                "len2": dx * dx + dy * dy,
                "mid": midpoint_of_segment(a, b),
            }
        )
    return segs


def segment_midpoint_cut_points(path, split_mode):
    segs = edge_segments(path)
    if len(segs) < 2:
        return None

    if split_mode == "x":
        # 左右切開：找最像「上/下」的兩條邊（較水平）
        candidates = [s for s in segs if s["absdx"] >= s["absdy"]]
        if len(candidates) < 2:
            candidates = segs[:]
        top_seg = max(candidates, key=lambda s: (s["mid"][1], s["len2"]))
        bottom_seg = min(candidates, key=lambda s: (s["mid"][1], -s["len2"]))
        return (midpoint_of_segment(top_seg["a"], top_seg["b"]), midpoint_of_segment(bottom_seg["a"], bottom_seg["b"]))
    else:
        # 上下切開：找最像「左/右」的兩條邊（較垂直）
        candidates = [s for s in segs if s["absdy"] >= s["absdx"]]
        if len(candidates) < 2:
            candidates = segs[:]
        right_seg = max(candidates, key=lambda s: (s["mid"][0], s["len2"]))
        left_seg = min(candidates, key=lambda s: (s["mid"][0], -s["len2"]))
        return (midpoint_of_segment(right_seg["a"], right_seg["b"]), midpoint_of_segment(left_seg["a"], left_seg["b"]))


def split_one_path(path, split_mode):
    # 先用使用者指定的上下/左右邊中點切；失敗再 fallback 到半圈法
    cut_pair = segment_midpoint_cut_points(path, split_mode)
    if not cut_pair or not cut_pair[0] or not cut_pair[1]:
        cut_pair = best_halfway_cut_points(path)
    if not cut_pair or not cut_pair[0] or not cut_pair[1]:
        return None
    p1xy, p2xy = cut_pair
    x1, y1 = p1xy
    x2, y2 = p2xy

    dx = x2 - x1
    dy = y2 - y1
    seg_len = (dx * dx + dy * dy) ** 0.5
    if seg_len <= 1e-8:
        return None

    # cutBetweenPoints 對「端點剛好落在輪廓上」不穩，改為把切線延長到圖層外。
    # 方向仍由半圈切點決定，因此切割位置維持在路徑長度中點邏輯。
    pb = path.bounds
    pad = max(pb.size.width, pb.size.height, 1000) + 4000
    ux = dx / seg_len
    uy = dy / seg_len
    p1 = NSPoint(x1 - ux * pad, y1 - uy * pad)
    p2 = NSPoint(x2 + ux * pad, y2 + uy * pad)

    temp = GSLayer()
    temp.paths.append(path.copy())
    temp.cutBetweenPoints(p1, p2)
    temp.connectAllOpenPaths()
    temp.cleanUpPaths()

    if len(temp.paths) < 2:
        return None

    return [p.copy() for p in temp.paths]


def move_piece(pieces, split_mode, positive_direction, distance):
    if split_mode == "x":
        # 左右切開：正向移右半邊，負向移左半邊
        key_fn = lambda p: center_of_path(p)[0]
        if positive_direction:
            piece = max(pieces, key=key_fn)
            dx, dy = abs(distance), 0.0
        else:
            piece = min(pieces, key=key_fn)
            dx, dy = -abs(distance), 0.0
    else:
        # 上下切開：正向移上半邊，負向移下半邊
        key_fn = lambda p: center_of_path(p)[1]
        if positive_direction:
            piece = max(pieces, key=key_fn)
            dx, dy = 0.0, abs(distance)
        else:
            piece = min(pieces, key=key_fn)
            dx, dy = 0.0, -abs(distance)

    for n in piece.nodes:
        n.position = NSPoint(n.position.x + dx, n.position.y + dy)


def remove_path_from_layer(layer, path):
    # 優先使用 Glyphs 原生 API 移除 path
    if hasattr(layer, "removePath_"):
        try:
            layer.removePath_(path)
            return True
        except Exception:
            pass

    if hasattr(layer, "removeShape_"):
        try:
            layer.removeShape_(path)
            return True
        except Exception:
            pass

    return False


class InterleaveSplitController(object):
    def __init__(self):
        self.w = FloatingWindow((320, 210), "Interleave Split")

        self.w.desc = TextBox((15, 12, -15, 30), "將選取路徑從中間切成兩塊，並錯開。")

        self.w.cbSplitX = CheckBox((15, 46, 140, 22), "左右切開（X）", value=True, callback=self.onSplitMode)
        self.w.cbSplitY = CheckBox((165, 46, 140, 22), "上下切開（Y）", value=False, callback=self.onSplitMode)

        self.w.cbDirPos = CheckBox((15, 78, 140, 22), "正向位移", value=True, callback=self.onDirectionMode)
        self.w.cbDirNeg = CheckBox((165, 78, 140, 22), "負向位移", value=False, callback=self.onDirectionMode)

        self.w.distanceLabel = TextBox((15, 113, 80, 22), "距離：")
        self.w.distance = EditText((70, 110, 100, 24), "111")

        self.w.runButton = Button((15, 150, -15, 30), "切開並錯開", callback=self.run)

        self.loadPreferences()
        self.w.open()
        self.w.makeKey()

    def onSplitMode(self, sender):
        # 保持互斥
        if sender == self.w.cbSplitX and self.w.cbSplitX.get():
            self.w.cbSplitY.set(False)
        elif sender == self.w.cbSplitY and self.w.cbSplitY.get():
            self.w.cbSplitX.set(False)

        # 至少一個為真
        if not self.w.cbSplitX.get() and not self.w.cbSplitY.get():
            self.w.cbSplitX.set(True)

    def onDirectionMode(self, sender):
        # 保持互斥
        if sender == self.w.cbDirPos and self.w.cbDirPos.get():
            self.w.cbDirNeg.set(False)
        elif sender == self.w.cbDirNeg and self.w.cbDirNeg.get():
            self.w.cbDirPos.set(False)

        # 至少一個為真
        if not self.w.cbDirPos.get() and not self.w.cbDirNeg.get():
            self.w.cbDirPos.set(True)

    def loadPreferences(self):
        self.w.cbSplitX.set(bool(Glyphs.defaults.get(PREF_PREFIX + "splitX", True)))
        self.w.cbSplitY.set(bool(Glyphs.defaults.get(PREF_PREFIX + "splitY", False)))
        self.w.cbDirPos.set(bool(Glyphs.defaults.get(PREF_PREFIX + "dirPos", True)))
        self.w.cbDirNeg.set(bool(Glyphs.defaults.get(PREF_PREFIX + "dirNeg", False)))
        self.w.distance.set(str(Glyphs.defaults.get(PREF_PREFIX + "distance", "111")))

        # 防呆：確保互斥與至少一個為真
        self.onSplitMode(self.w.cbSplitX)
        self.onDirectionMode(self.w.cbDirPos)

    def savePreferences(self):
        Glyphs.defaults[PREF_PREFIX + "splitX"] = bool(self.w.cbSplitX.get())
        Glyphs.defaults[PREF_PREFIX + "splitY"] = bool(self.w.cbSplitY.get())
        Glyphs.defaults[PREF_PREFIX + "dirPos"] = bool(self.w.cbDirPos.get())
        Glyphs.defaults[PREF_PREFIX + "dirNeg"] = bool(self.w.cbDirNeg.get())
        Glyphs.defaults[PREF_PREFIX + "distance"] = self.w.distance.get()

    def run(self, sender):
        font = Glyphs.font
        if not font:
            Message("Interleave Split", "找不到目前字型。")
            return

        layer = font.selectedLayers[0] if font.selectedLayers else None
        if not layer:
            Message("Interleave Split", "找不到目前圖層。")
            return

        paths = selected_paths(layer)
        if not paths:
            Message("Interleave Split", "請先選取至少一條路徑（或路徑內節點）。")
            return

        split_mode = "x" if self.w.cbSplitX.get() else "y"
        positive_direction = bool(self.w.cbDirPos.get())
        distance = parse_float(self.w.distance.get(), 111.0)

        self.savePreferences()

        failed = 0
        processed = 0
        replacements = []

        for path in paths:
            pieces = split_one_path(path, split_mode)
            if not pieces or len(pieces) < 2:
                failed += 1
                continue

            move_piece(pieces, split_mode, positive_direction, distance)
            replacements.append((path, pieces))
            processed += 1

        if not replacements:
            Message(
                "Interleave Split",
                "沒有路徑成功切開。請確認選取的是閉合路徑，且中線可切成兩塊。",
            )
            return

        font.disableUpdateInterface()
        layer.beginChanges()
        try:
            for original, new_pieces in replacements:
                removed = remove_path_from_layer(layer, original)
                if not removed:
                    failed += 1
                    continue
                for p in new_pieces:
                    layer.paths.append(p)
            layer.cleanUpPaths()
        finally:
            layer.endChanges()
            font.enableUpdateInterface()

        msg = "成功處理 %d 條路徑" % processed
        if failed:
            msg += "，%d 條失敗" % failed

        Glyphs.showNotification("Interleave Split 完成", msg)


# 保持全域引用，避免視窗被釋放
InterleaveSplitControllerInstance = InterleaveSplitController()
