# -*- coding: utf-8 -*-
"""
HSV 色彩空間即時調整工具（含濾波與最後平滑化）
==========================================

功能
----
1. 開啟任意 RGB 影像（支援中文路徑、PNG 透明背景、手機照片的 EXIF 方向）。
2. 將影像轉為 HSV 色彩空間，分別顯示 H（色相）、S（飽和度）、V（明度）三張通道影像。
3. 以滑桿即時調整 H／S／V，原圖、輸出結果與三張通道影像同步更新。
4. ② 濾波：均值、高斯、中值、雙邊、銳化（Unsharp Masking），參數可即時調整。
5. ③ 形態學運算：侵蝕、膨脹、斷開、閉合、梯度、頂帽、黑帽；可作用於彩色、灰階或二值化影像。
6. ④ 最後平滑化：在流程最後再做一次平滑（均值、高斯、中值、雙邊）。
7. 滑鼠移到任一影像上，所有面板標示同一位置，狀態列顯示該像素處理前後的
   RGB／HSV 數值（另附 OpenCV 8-bit 格式，方便撰寫 cv2.inRange）。
8. 以原始解析度輸出結果影像，以及 H、S、V 三張通道影像。
9. 轉灰階 Demo（可勾選）：多顯示一格由輸出影像轉成的灰階影像，可比較 6 種轉換公式。
10. Mask 疊圖（可勾選）：由最終輸出產生 Mask，以半透明上色／輪廓線／去背方式疊在原始 RGB 影像上。
11. 直方圖 Demo（可勾選）：RGB／HSV／灰階直方圖與統計值，可比較原始與輸出，滑鼠可讀取像素數。
12. ① 直方圖等化（可勾選）：HE（Histogram Equalization，全域）或 CLAHE（限制對比度自適應），
    並多顯示一格處理前後對照。
13. 每次啟動時可選擇介面語言：English 或繁體中文（英文翻譯在 lang_en.py）。
14. 改善前後對照 Demo（預設顯示）：左側原始影像、右側套用全部步驟後的結果，分隔線可用滑鼠拖曳。
15. ⑤ 去背（可勾選）：以 GrabCut 或 Otsu 找出主體，輸出只保留主體；存檔另輸出透明背景的 PNG。
16. 一鍵自動改善：依影像內容自動設定亮度、對比、去雜訊與去背的參數，之後仍可手動微調。
17. 極端背景（全白／全黑）不列入等化、自動亮度與直方圖的統計；零星的深點、亮點不會被當成主體。

處理流程
--------
    原圖 RGB → HSV 調整 → ① 直方圖等化 → ② 濾波 → ③ 形態學 → ④ 最後平滑化 → ⑤ 去背
    → 輸出 RGB → 分解成 H、S、V 通道影像

HSV 調整公式（H 以「度」表示，S、V 以 0~1 表示）
    H' = (H + ΔH) mod 360
    S' = clip(S × a + b, 0, 1)
    V' = clip(V × c + d, 0, 1) ^ γ

執行方式
--------
    pip install -r requirements.txt
    python hsv_live_editor.py              # 啟動後按「開啟影像…」
    python hsv_live_editor.py 照片.jpg     # 啟動時直接載入影像
"""

from __future__ import annotations

import math
import sys
import traceback
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field, replace
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageTk

from lang_en import EN, HELP_TEXT_EN

_RESAMPLE = getattr(Image, "Resampling", Image)  # 相容 Pillow < 9.1

# =============================================================================
# 介面語言
# =============================================================================

_lang = "zh"  # "zh"：繁體中文；"en"：English


def set_language(code: str) -> None:
    """設定介面語言；必須在建立 HSVEditorApp 之前呼叫。"""
    global _lang
    _lang = code


def tr(text: str) -> str:
    """把介面文字轉成目前語言；程式內以中文撰寫，英文由 lang_en.EN 查表，查不到時顯示原文。"""
    return EN.get(text, text) if _lang == "en" else text


# =============================================================================
# 影像處理核心（與 UI 無關，也可在其他程式中 import 使用）
# =============================================================================

_F0, _F1 = np.float32(0.0), np.float32(1.0)


@dataclass(frozen=True)
class HSVParams:
    """HSV 調整參數；預設值代表「不做任何調整」。"""

    hue_shift: float = 0.0   # ΔH：色相位移（度）
    sat_gain: float = 1.0    # a ：飽和度倍率
    sat_offset: float = 0.0  # b ：飽和度偏移
    val_gain: float = 1.0    # c ：明度倍率
    val_offset: float = 0.0  # d ：明度偏移
    val_gamma: float = 1.0   # γ ：明度 Gamma（<1 變亮、>1 變暗）


def to_uint8(x: np.ndarray) -> np.ndarray:
    """把 0~1 的浮點影像四捨五入轉成 0~255 的 uint8（大於 1 的值截為 255）。

    cv2.convertScaleAbs 比 NumPy 寫法快 10 倍以上；它會先取絕對值，
    因此輸入必須 ≥ 0（本程式傳入的值都已限制在 0~1）。
    """
    return cv2.convertScaleAbs(x, alpha=255.0)


def rgb_to_hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """uint8 RGB 影像 → (H, S, V) 三個 float32 通道。

    以 float32 計算，避免 OpenCV 8-bit 模式把 H 壓成 0~179 而損失精度：
    H ∈ [0, 360)（度）、S ∈ [0, 1]、V ∈ [0, 1]。
    """
    hsv = cv2.cvtColor(rgb.astype(np.float32) * np.float32(1.0 / 255.0), cv2.COLOR_RGB2HSV)
    h, s, v = cv2.split(hsv)  # 拆成連續記憶體的單通道，後續運算較快
    return h, s, v


def hsv_to_rgb(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    """(H, S, V) float32 通道 → uint8 RGB 影像。"""
    return to_uint8(cv2.cvtColor(cv2.merge((h, s, v)), cv2.COLOR_HSV2RGB))


def adjust_hsv(h: np.ndarray, s: np.ndarray, v: np.ndarray, p: HSVParams):
    """依參數調整 H、S、V（公式見檔案開頭說明）；參數為預設值的步驟會直接略過。"""
    if p.hue_shift:
        h = h + np.float32(p.hue_shift)
        h -= np.float32(360.0) * np.floor(h * np.float32(1.0 / 360.0))  # 環狀取餘數，比 np.mod 快
    if p.sat_gain != 1.0 or p.sat_offset:
        s = np.clip(s * np.float32(p.sat_gain) + np.float32(p.sat_offset), _F0, _F1)
    if p.val_gain != 1.0 or p.val_offset:
        v = np.clip(v * np.float32(p.val_gain) + np.float32(p.val_offset), _F0, _F1)
    if p.val_gamma != 1.0:
        v = cv2.pow(v, p.val_gamma)
    return h, s, v


def hue_to_image(h: np.ndarray, mode: str = "gray") -> np.ndarray:
    """把色相通道轉成可顯示的影像。

    gray ：0°~360° 線性對應到 0~255 灰階（單通道）。
    color：固定 S = V = 1 顯示純色相，一眼看出每個像素「是什麼顏色」。
    """
    if mode == "color":
        ones = np.ones_like(h)
        return hsv_to_rgb(h, ones, ones)
    return to_uint8(h * (1.0 / 360.0))


# ----------------------------------------------------------------------------- 濾波

FILTER_METHODS = {  # 方法代碼 → 顯示名稱
    "none": "無",
    "mean": "均值濾波（Mean / Box）",
    "gaussian": "高斯濾波（Gaussian）",
    "median": "中值濾波（Median）",
    "bilateral": "雙邊濾波（Bilateral，保留邊緣）",
    "unsharp": "銳化（Unsharp Masking）",
}
SMOOTH_METHODS = ("none", "mean", "gaussian", "median", "bilateral")  # 最後平滑化可用的方法

FILTER_FIELDS = {  # 各方法會用到的參數
    "none": (),
    "mean": ("ksize",),
    "gaussian": ("ksize", "sigma"),
    "median": ("ksize",),
    "bilateral": ("ksize", "sigma_color", "sigma_space"),
    "unsharp": ("sigma", "amount"),
}

# 註：說明文字刻意不含空白，因為 Tk 換行時會優先在空白處斷行，中英混排會斷得很難看
FILTER_DESCRIPTIONS = {
    "none": "不處理。",
    "mean": "以k×k鄰域的平均值取代中心像素；簡單快速，但邊緣也會一起變模糊。",
    "gaussian": "以高斯權重加權平均，越靠近中心權重越大；σ越大越模糊，效果比均值自然。",
    "median": "取k×k鄰域的中位數；去除椒鹽（脈衝）雜訊效果最好，且較能保留邊緣。",
    "bilateral": "同時考慮空間距離（σs）與顏色差異（σc）的加權平均：平滑區域、保留邊緣，"
                 "常用於磨皮；k很大時運算較慢。",
    "unsharp": "輸出＝原圖＋強度×（原圖−高斯模糊）；強化細節與邊緣，σ決定強化的細節尺度。",
}


def _gauss_ksize(sigma: float) -> int:
    """依 σ 決定高斯核大小（涵蓋 ±3σ）。"""
    return 2 * math.ceil(3.0 * sigma) + 1


@dataclass(frozen=True)
class FilterParams:
    """單一濾波步驟的參數；method="none" 代表不處理。"""

    method: str = "none"
    ksize: int = 5             # 核大小／雙邊濾波的鄰域直徑（奇數）
    sigma: float = 1.5         # 高斯 σ（高斯濾波、銳化）
    sigma_color: float = 50.0  # 雙邊濾波：色彩相似度 σc
    sigma_space: float = 5.0   # 雙邊濾波：空間距離 σs
    amount: float = 1.0        # 銳化強度

    def radius(self) -> int:
        """影響的鄰域半徑（像素），用於分塊處理與單點查詢時決定邊界要多取幾格。"""
        if self.method in ("mean", "gaussian", "median", "bilateral"):
            return self.ksize // 2
        if self.method == "unsharp":
            return _gauss_ksize(self.sigma) // 2
        return 0

    def scaled(self, s: float) -> FilterParams:
        """預覽用：把空間參數乘上縮放比例 s，讓「縮小後再濾波」近似「原圖濾波後再縮小」。"""
        if s >= 1.0 or self.method == "none":
            return self
        return replace(self,
                       ksize=2 * round((self.ksize - 1) / 2 * s) + 1,
                       sigma=max(self.sigma * s, 0.01),
                       sigma_space=max(self.sigma_space * s, 0.01))


def apply_filter(rgb: np.ndarray, f: FilterParams) -> np.ndarray:
    """對 uint8 RGB 影像套用一個濾波步驟。"""
    k = f.ksize
    if f.method == "mean" and k > 1:
        return cv2.blur(rgb, (k, k))
    if f.method == "gaussian" and k > 1:
        return cv2.GaussianBlur(rgb, (k, k), f.sigma)
    if f.method == "median" and k > 1:
        return cv2.medianBlur(rgb, k)
    if f.method == "bilateral" and k > 1:
        return cv2.bilateralFilter(rgb, k, f.sigma_color, f.sigma_space)
    if f.method == "unsharp" and f.amount > 0:
        g = _gauss_ksize(f.sigma)
        blurred = cv2.GaussianBlur(rgb, (g, g), f.sigma)
        # 原圖 + 強度×(原圖 − 模糊) = (1+強度)×原圖 − 強度×模糊；uint8 會自動飽和截斷
        return cv2.addWeighted(rgb, 1.0 + f.amount, blurred, -f.amount, 0)
    return rgb


# ----------------------------------------------------------------------------- 直方圖等化

# 代碼 → (顯示名稱, 說明)；說明不含空白，讓 Tk 換行時不會斷得零碎
EQUALIZE_METHODS = {
    "he": ("HE 全域直方圖等化",
           "用整張影像的累積直方圖當對照表，把亮度均勻拉開到0~255；不需要參數，"
           "但光線不均時易過度增強，並放大雜訊。"),
    "clahe": ("CLAHE 限制對比度自適應等化",
              "把影像切成小格，各格分別等化並限制放大倍率；適合光線不均的影像，雜訊也較不明顯。"),
}
# 代碼 → (顯示名稱, 說明)；說明不含空白，讓 Tk 換行時不會斷得零碎
EQUALIZE_CHANNELS = {
    "v": ("HSV 明度 V（色相、飽和度不變）",
          "只增強V再與原本的H、S合併，顏色的種類與純度不變；最適合搭配本工具的HSV分析。"),
    "lab": ("Lab 亮度 L*（最接近人眼感受）",
            "在CIE Lab空間只增強L*，a*、b*不變；彩色照片的明暗變化看起來最自然。"),
    "rgb": ("R、G、B 各通道分別（會偏色）",
            "三個通道各自等化，彼此比例會改變，所以顏色會跑掉；僅供對照，說明為何要先分離亮度。"),
}


@dataclass(frozen=True)
class EqualizeParams:
    """直方圖等化步驟的參數；clip_limit 與 tiles 只用於 CLAHE。"""

    enabled: bool = False
    method: str = "clahe"    # "he"：全域直方圖等化；"clahe"：限制對比度自適應直方圖等化
    clip_limit: float = 2.0  # 對比限制：直方圖每階高度上限為平均值的幾倍；0＝不限制
    tiles: int = 8           # 把影像切成 tiles × tiles 格，各格分別做直方圖等化
    channel: str = "v"       # 作用通道（見 EQUALIZE_CHANNELS）
    skip_background: bool = True  # 極端背景（全白／全黑）不列入統計，避免大片背景主導對照表


_WORK_SIZE = 320  # 判斷背景與主體時的工作尺寸（長邊像素）：先縮小再判斷，看的是整體而不是個別像素


def _shrink(rgb: np.ndarray) -> np.ndarray:
    """縮到工作尺寸；原本就比較小的影像維持原尺寸。"""
    s = min(1.0, _WORK_SIZE / max(rgb.shape[:2]))
    if s == 1.0:
        return rgb
    size = (max(1, round(rgb.shape[1] * s)), max(1, round(rgb.shape[0] * s)))
    return cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)


def _border_ring(h: int, w: int, ratio: float) -> np.ndarray:
    """畫面最外圈（寬度為短邊的 ratio 倍）為 True 的布林陣列。"""
    b = max(1, round(min(h, w) * ratio))
    ring = np.ones((h, w), bool)
    ring[b:h - b, b:w - b] = False
    return ring


def keep_main_regions(mask: np.ndarray, min_ratio: float) -> np.ndarray:
    """只保留面積達到「最大區塊 × min_ratio」的區塊，去掉零星小點。"""
    if min_ratio <= 0:
        return mask
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 2:
        return mask
    area = stats[:, cv2.CC_STAT_AREA]
    keep = area >= area[1:].max() * min_ratio
    keep[0] = False
    return (keep.astype(np.uint8) * 255)[labels]


def extreme_background(rgb: np.ndarray) -> np.ndarray | None:
    """找出與畫面邊緣相連的極端背景（接近全白或全黑），回傳工作尺寸的 Mask（255＝背景）；沒有則為 None。

    門檻由畫面外圈的整體亮度（中位數與離散程度）決定，所以略帶陰影或雜訊的白底、黑底也適用；
    不與邊緣相連的亮處與暗處（反光、瞳孔）屬於主體，背景裡零星的深點則仍算背景。
    """
    small = _shrink(rgb)
    h, w = small.shape[:2]
    if min(h, w) < 16:
        return None
    small = cv2.medianBlur(small, 5)  # 先去掉零星的深點、亮點，只看整體的明暗
    ring = _border_ring(h, w, 0.015)
    found = np.zeros((h, w), bool)
    # 「極端程度」越大越接近純白／純黑：白色要求三個通道都高，黑色要求三個通道都低
    for level, limit in ((small.min(axis=2), 215), (255 - small.max(axis=2), 230)):
        edge = level[ring]
        edge = edge[edge >= limit]
        if edge.size < 0.15 * np.count_nonzero(ring):
            continue
        mid = float(np.median(edge))
        tol = min(max(4.5 * float(np.median(np.abs(edge - mid))), 10.0), 40.0)
        labels = cv2.connectedComponents((level >= mid - tol).astype(np.uint8))[1]
        touch = np.unique(labels[ring])
        region = np.isin(labels, touch[touch > 0]).astype(np.uint8)
        # 背景與主體的交界要有明確落差；漸層（例如紙張的陰影）沒有真正的邊界，硬切會留下接痕
        near, far = (cv2.dilate(region, morph_kernel("ellipse", k)) for k in (11, 21))
        beside = level[(far > 0) & (near == 0)]
        if beside.size and np.median(beside) > mid - tol - 20:
            continue
        found |= region > 0
    if np.count_nonzero(found) < 0.05 * found.size:
        return None
    subject = keep_main_regions(np.where(found, 0, 255).astype(np.uint8), 0.05)
    if cv2.countNonZero(subject) < 0.005 * subject.size:  # 幾乎整張都是背景，沒有可統計的主體
        return None
    return cv2.bitwise_not(subject)


def statistics_region(rgb: np.ndarray, ep: EqualizeParams) -> np.ndarray | None:
    """等化要統計的範圍（與 rgb 同尺寸，255＝統計）；None 代表整張影像都要統計。"""
    bg = extreme_background(rgb) if ep.enabled and ep.skip_background else None
    if bg is None:
        return None
    return np.where(cv2.resize(bg, rgb.shape[1::-1], interpolation=cv2.INTER_LINEAR) > 127,
                    0, 255).astype(np.uint8)


def _equalize_hist(gray: np.ndarray, region: np.ndarray | None) -> np.ndarray:
    """全域直方圖等化；有 region 時只用範圍內的像素建立對照表，再套用到整張影像。"""
    if region is None:
        return cv2.equalizeHist(gray)
    hist = cv2.calcHist([gray], [0], region, [256], [0, 256]).ravel()
    first = int(np.flatnonzero(hist)[0])
    total = float(hist.sum() - hist[first])
    if total <= 0:
        return gray
    cdf = np.cumsum(hist, dtype=np.float64) - hist[first]
    return cv2.LUT(gray, np.round(np.maximum(cdf, 0) * (255.0 / total)).astype(np.uint8))


def _clahe(gray: np.ndarray, ep: EqualizeParams, region: np.ndarray | None) -> np.ndarray:
    """CLAHE；有 region 時各格只統計範圍內的像素，範圍外（極端背景）維持原值。

    OpenCV 的 CLAHE 不支援 Mask，所以先把各格的背景換成「與該格主體相同的亮度分布」，
    各格的直方圖就等於只統計主體；主體太少的格子改用整張影像的主體分布，不讓少數幾點主導。
    """
    clahe = cv2.createCLAHE(clipLimit=ep.clip_limit, tileGridSize=(ep.tiles, ep.tiles))
    if region is None:
        return clahe.apply(gray)
    rows, cols = gray.shape
    th, tw = -(-rows // ep.tiles), -(-cols // ep.tiles)
    overall = cv2.calcHist([gray], [0], region, [256], [0, 256]).ravel()
    filled = gray.copy()
    for y in range(0, rows, th):
        for x in range(0, cols, tw):
            part = np.s_[y:y + th, x:x + tw]
            hole = region[part] == 0
            n = int(np.count_nonzero(hole))
            if n == 0:
                continue
            hist = cv2.calcHist([np.ascontiguousarray(gray[part])], [0],
                                np.ascontiguousarray(region[part]), [256], [0, 256]).ravel()
            if hole.size - n < 0.1 * hole.size:
                hist = overall
            cdf = np.cumsum(hist, dtype=np.float64)
            levels = np.searchsorted(cdf, (np.arange(n) + 0.5) / n * cdf[-1])  # 等間隔取分位數
            filled[part][hole] = np.minimum(levels, 255).astype(np.uint8)
    return np.where(region > 0, clahe.apply(filled), gray)


def apply_equalize(rgb: np.ndarray, ep: EqualizeParams, chunk_rows: int = 512,
                   region: np.ndarray | None = None) -> np.ndarray:
    """對 uint8 RGB 影像做直方圖等化（HE 或 CLAHE）。

    兩種方法的灰階對照表都由「整張影像」決定（HE 用全部像素、CLAHE 用每格的位置與內容），
    所以必須一次傳入整張影像，不能像濾波那樣分塊或只取局部計算。
    region：已算好的 statistics_region(rgb, ep)，可避免重複計算。
    """
    if not ep.enabled:
        return rgb
    if region is None:
        region = statistics_region(rgb, ep)

    def equalize(gray: np.ndarray) -> np.ndarray:
        return _equalize_hist(gray, region) if ep.method == "he" else _clahe(gray, ep, region)

    if ep.channel == "rgb":
        return cv2.merge([equalize(c) for c in cv2.split(rgb)])
    old = to_gray(rgb, "value" if ep.channel == "v" else "lab")
    new = equalize(old)
    out = np.empty_like(rgb)
    for y in range(0, rgb.shape[0], chunk_rows):  # 合併顏色是逐像素運算，可分塊以節省記憶體
        part = slice(y, y + chunk_rows)
        if ep.channel == "v":
            # H、S 不變、V 變成 V'，等同 R、G、B 同乘 V'/V；比來回轉換 HSV 快且沒有轉換誤差
            gain = new[part].astype(np.float32) / np.maximum(old[part], 1)
            out[part] = cv2.multiply(rgb[part], cv2.merge((gain, gain, gain)), dtype=cv2.CV_8U)
            black = old[part] == 0  # 純黑（V＝0）沒有比例可言，直接設為灰階 V'
            out[part][black] = new[part][black][:, None]
        else:
            lab = cv2.cvtColor(rgb[part].astype(np.float32) * np.float32(1.0 / 255.0), cv2.COLOR_RGB2Lab)
            lab[..., 0] = new[part].astype(np.float32) * np.float32(100.0 / 255.0)
            # 亮度提高後可能超出 RGB 色域，必須先截斷（to_uint8 不接受負值）
            out[part] = to_uint8(np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), _F0, _F1))
    return out


def local_contrast(gray: np.ndarray, region: np.ndarray | None = None) -> float:
    """局部對比：各像素鄰域（邊長約為影像短邊的 1/16）灰階標準差的平均。

    用來比較等化前後的效果；整張影像的標準差會受大範圍明暗影響，
    光線不均的影像做完 CLAHE 後反而可能下降，不適合單獨用來評估。
    region：只平均範圍內（255）的像素；None 代表整張影像。
    """
    k = max(3, min(gray.shape) // 16 | 1)
    mean = cv2.boxFilter(gray, cv2.CV_32F, (k, k))
    var = cv2.sqrBoxFilter(gray, cv2.CV_32F, (k, k)) - mean * mean  # 變異數＝平方的平均−平均的平方
    return float(cv2.mean(np.sqrt(np.maximum(var, 0)), region)[0])


def split_compare(before: np.ndarray, after: np.ndarray, ratio: float = 0.5) -> np.ndarray:
    """前後對照圖：左側 ratio 比例顯示 before，其餘顯示 after，交界畫一條分隔線。"""
    cols = after.shape[1]
    x = round(cols * ratio)
    out = after.copy()
    out[:, :x] = before[:, :x]
    if 0 < x < cols:
        half = max(1, round(cols / 500))
        out[:, max(0, x - half):x + half] = (255, 224, 102)
    return out


# ----------------------------------------------------------------------------- 形態學運算

# 代碼 → (顯示名稱, OpenCV 運算代碼, 說明)；說明不含空白，讓 Tk 換行時不會斷得零碎
MORPH_OPS = {
    "none": ("無", None, "不做形態學運算。"),
    "erode": ("侵蝕 Erosion", cv2.MORPH_ERODE,
              "A⊖B：取結構元素範圍內的最小值；亮區縮小、去除小亮點，物體變細。"),
    "dilate": ("膨脹 Dilation", cv2.MORPH_DILATE,
               "A⊕B：取結構元素範圍內的最大值；亮區擴大、填補小暗洞，物體變粗。"),
    "open": ("斷開 Opening", cv2.MORPH_OPEN,
             "A∘B＝(A⊖B)⊕B：先侵蝕再膨脹；去除比結構元素小的亮雜點、斷開細小連接，大物體形狀不變。"),
    "close": ("閉合 Closing", cv2.MORPH_CLOSE,
              "A•B＝(A⊕B)⊖B：先膨脹再侵蝕；填補物體內比結構元素小的暗洞與細縫、連接相近的物體。"),
    "gradient": ("形態學梯度 Gradient", cv2.MORPH_GRADIENT,
                 "(A⊕B)−(A⊖B)：膨脹減侵蝕，得到物體的輪廓（邊緣）。"),
    "tophat": ("頂帽 Top-hat", cv2.MORPH_TOPHAT,
               "A−(A∘B)：原圖減斷開，留下比結構元素小的亮細節；常用於校正不均勻照明。"),
    "blackhat": ("黑帽 Black-hat", cv2.MORPH_BLACKHAT,
                 "(A•B)−A：閉合減原圖，留下比結構元素小的暗細節（暗點、暗紋）。"),
}
MORPH_SHAPES = {"rect": ("矩形", cv2.MORPH_RECT), "ellipse": ("橢圓", cv2.MORPH_ELLIPSE),
                "cross": ("十字", cv2.MORPH_CROSS)}
MORPH_TARGETS = {"color": "彩色（RGB 各通道分別運算）", "gray": "灰階", "binary": "二值化（黑白）"}
_MORPH_TWICE = ("open", "close", "tophat", "blackhat")  # 內部會連做侵蝕與膨脹兩次的運算
_MORPH_DETAIL = ("gradient", "tophat", "blackhat")      # 結果是「差值」的運算


@dataclass(frozen=True)
class MorphParams:
    """形態學運算步驟的參數；op="none" 且 target="color" 代表不處理。"""

    op: str = "none"
    shape: str = "rect"         # 結構元素形狀
    ksize: int = 5              # 結構元素大小（奇數）
    iterations: int = 1         # 迭代次數
    target: str = "color"       # color：RGB 各通道分別運算；gray：灰階；binary：二值化
    threshold: float = 128.0    # 二值化門檻（target="binary"）
    invert: bool = False        # 二值化後反相（物體比背景暗時使用）
    gray_method: str = "bt601"  # 灰階／二值化時使用的灰階公式

    def radius(self) -> int:
        """影響的鄰域半徑（像素）。"""
        if self.op == "none":
            return 0
        r = (self.ksize // 2) * self.iterations
        return 2 * r if self.op in _MORPH_TWICE else r

    def scaled(self, s: float) -> MorphParams:
        """預覽用：結構元素依縮放比例縮小（同濾波）。

        梯度／頂帽／黑帽的結果是細節差值，結構元素縮成 1×1 會變成全黑，
        所以至少保留 3×3，讓預覽仍看得到細節。
        """
        if s >= 1.0 or self.op == "none":
            return self
        k = 2 * round((self.ksize - 1) / 2 * s) + 1
        if self.op in _MORPH_DETAIL and self.ksize >= 3:
            k = max(k, 3)
        return replace(self, ksize=k)


def morph_kernel(shape: str, ksize: int) -> np.ndarray:
    """產生結構元素（0／1 的 uint8 矩陣）。"""
    return cv2.getStructuringElement(MORPH_SHAPES[shape][1], (ksize, ksize))


def otsu_threshold(gray: np.ndarray) -> float:
    """以 Otsu 法自動求最佳二值化門檻（讓前景與背景兩類的類間變異數最大）。"""
    return float(cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0])


def apply_morph(rgb: np.ndarray, mp: MorphParams) -> np.ndarray:
    """對 uint8 RGB 影像做形態學運算；灰階／二值化的結果會轉回 3 通道以便後續處理。"""
    if mp.op == "none" and mp.target == "color":
        return rgb
    img = rgb
    if mp.target != "color":
        img = to_gray(rgb, mp.gray_method)
        if mp.target == "binary":
            mode = cv2.THRESH_BINARY_INV if mp.invert else cv2.THRESH_BINARY
            img = cv2.threshold(img, mp.threshold, 255, mode)[1]
    if mp.op != "none":
        img = cv2.morphologyEx(img, MORPH_OPS[mp.op][1], morph_kernel(mp.shape, mp.ksize),
                               iterations=mp.iterations)
    return img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)


# ----------------------------------------------------------------------------- 去背

# 代碼 → (顯示名稱, 說明)；說明不含空白，讓 Tk 換行時不會斷得零碎
BACKGROUND_METHODS = {
    "grabcut": ("GrabCut（自動找主體，適合照片）",
                "假設畫面最外圈是背景，反覆估計主體與背景的顏色分布來切割；由原始影像計算，"
                "每張影像只需算一次（約1秒內）。"),
    "otsu": ("Otsu 二值化（快，適合單純背景）",
             "由等化、濾波後的灰階自動決定門檻分成兩類，並把占畫面外圈較多的一類當成背景；"
             "背景是全白或全黑時，直接以背景的亮度為準。"),
}
BACKGROUND_FILLS = {"black": ("黑色", (0, 0, 0)), "white": ("白色", (255, 255, 255))}


@dataclass(frozen=True)
class BackgroundParams:
    """去背步驟的參數；Mask 為 255 的像素保留，其餘填上背景色。"""

    enabled: bool = False
    method: str = "grabcut"   # 見 BACKGROUND_METHODS
    clean: float = 1.0        # 整理 Mask 的結構元素大小（影像短邊的百分比），0＝不整理
    min_region: float = 5.0   # 面積小於「最大主體」此百分比的區塊視為雜點，0＝全部保留
    fill_holes: bool = True   # 填滿主體內部的孔洞
    invert: bool = False      # 主體與背景判斷相反時使用
    fill: tuple[int, int, int] = (0, 0, 0)  # 背景色（RGB）


def _grabcut_labels(small: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """GrabCut 的初始標記：外圈是背景；外圈顏色大致一致時，其中明顯不同的部分可能是碰到邊緣的主體。"""
    labels = np.where(ring, cv2.GC_BGD, cv2.GC_PR_FGD).astype(np.uint8)
    edge = cv2.cvtColor(small, cv2.COLOR_RGB2Lab)[ring].astype(np.float32)
    dist = np.linalg.norm(edge - np.median(edge, axis=0), axis=1)
    spread = float(np.median(dist))
    tol = min(max(4.0 * spread, 20.0), 45.0)
    if spread <= 12.0 and (dist <= tol).mean() >= 0.6:
        labels[ring] = np.where(dist <= tol, cv2.GC_BGD, cv2.GC_PR_FGD)
    return labels


def grabcut_segment(rgb: np.ndarray) -> np.ndarray:
    """以 GrabCut 自動找出主體，回傳縮小尺寸的 Mask（255＝主體）；找不到時全部為 0。"""
    small = _shrink(rgb)
    h, w = small.shape[:2]
    nothing = np.zeros((h, w), np.uint8)
    if min(h, w) < 16:
        return nothing
    labels = _grabcut_labels(small, _border_ring(h, w, 0.015))
    background = extreme_background(rgb)
    if background is not None:
        labels[(background > 0) & (labels == cv2.GC_PR_FGD)] = cv2.GC_PR_BGD
    cv2.setRNGSeed(0)  # GrabCut 內部以亂數初始化，固定種子讓每次結果相同
    try:
        cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), labels, None, np.zeros((1, 65)), np.zeros((1, 65)),
                    3, cv2.GC_INIT_WITH_MASK)
    except cv2.error:  # 例如整張同色，無法估計顏色分布
        return nothing
    mask = np.where((labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    if not 0.005 <= cv2.countNonZero(mask) / mask.size <= 0.95:
        return nothing
    # 主體至少要有一個成形的區塊；只剩零星小點或細線（例如文件上的字）不算找到主體
    solid = cv2.morphologyEx(mask, cv2.MORPH_OPEN, morph_kernel("ellipse", 3))
    areas = cv2.connectedComponentsWithStats(solid)[2][1:, cv2.CC_STAT_AREA]
    return mask if areas.size and areas.max() >= 0.002 * mask.size else nothing


def refine_mask(seg: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    """把小尺寸的 Mask 放大到 rgb 的大小，並以引導濾波（Guided Filter）讓邊界貼齊影像邊緣。"""
    h, w = rgb.shape[:2]
    r = max(1, round(1.5 * w / seg.shape[1]))
    k = (2 * r + 1, 2 * r + 1)
    guide = to_gray(rgb).astype(np.float32) * np.float32(1.0 / 255.0)
    coarse = cv2.resize(seg, (w, h), interpolation=cv2.INTER_LINEAR).reshape(h, w)
    coarse = coarse.astype(np.float32) * np.float32(1.0 / 255.0)
    mean_g, mean_c = cv2.blur(guide, k), cv2.blur(coarse, k)
    var = cv2.blur(guide * guide, k) - mean_g * mean_g
    a = (cv2.blur(guide * coarse, k) - mean_g * mean_c) / (var + np.float32(1e-3))
    b = mean_c - a * mean_g
    return np.where(cv2.blur(a, k) * guide + cv2.blur(b, k) > 0.5, 255, 0).astype(np.uint8)


def background_mask(original: np.ndarray, filtered: np.ndarray, bp: BackgroundParams,
                    seg: np.ndarray | None = None) -> tuple[np.ndarray, str]:
    """產生去背用的 Mask（255＝保留的主體），回傳 (Mask, 實際使用的方法)。

    original：原始影像，GrabCut 使用；filtered：等化、濾波後的影像，Otsu 使用。
    seg：已算好的 grabcut_segment(原圖)，可避免重複計算。GrabCut 找不到主體時自動改用 Otsu。
    """
    h, w = original.shape[:2]
    method = bp.method
    if method == "grabcut":
        seg = grabcut_segment(original) if seg is None else seg
        if seg.any():
            mask = refine_mask(seg, original)
        else:
            method = "otsu"
    if method == "otsu":
        background = extreme_background(original)
        if background is not None and (background[_border_ring(*background.shape, 0.015)] > 0).mean() > 0.5:
            # 外圈大多是全白／全黑：不屬於背景的都是主體。只分兩類的門檻會把主體的暗部（或亮部）也當成背景
            mask = refine_mask(cv2.bitwise_not(background), original)
        else:
            mask = cv2.threshold(to_gray(filtered), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
            if (mask[_border_ring(h, w, 0.04)] > 0).mean() > 0.5:  # 外圈多半是亮的 → 背景較亮
                mask = cv2.bitwise_not(mask)
    if bp.invert:
        mask = cv2.bitwise_not(mask)
    k = 2 * round(min(h, w) * bp.clean / 200.0) + 1
    if k > 1:  # 斷開去除背景雜點、閉合補起主體縫隙
        kernel = morph_kernel("ellipse", k)
        mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel), cv2.MORPH_CLOSE, kernel)
    mask = keep_main_regions(mask, bp.min_region / 100.0)  # 看整體：零星的深點或亮點不算主體
    if bp.fill_holes:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        mask = cv2.drawContours(np.zeros_like(mask), contours, -1, 255, cv2.FILLED)
    return mask, method


def fill_background(rgb: np.ndarray, mask: np.ndarray, color: tuple[int, int, int]) -> np.ndarray:
    """把 Mask 以外的像素換成背景色。"""
    out = rgb.copy()
    out[mask == 0] = color
    return out


# ----------------------------------------------------------------------------- 完整流程

@dataclass(frozen=True)
class Pipeline:
    """完整處理流程的參數：HSV 調整 → ① 直方圖等化 → ② 濾波 → ③ 形態學 → ④ 最後平滑化 → ⑤ 去背。"""

    hsv: HSVParams = field(default_factory=HSVParams)
    filt: FilterParams = field(default_factory=FilterParams)
    smooth: FilterParams = field(default_factory=FilterParams)
    morph: MorphParams = field(default_factory=MorphParams)
    equalize: EqualizeParams = field(default_factory=EqualizeParams)
    background: BackgroundParams = field(default_factory=BackgroundParams)

    @property
    def needs_whole_image(self) -> bool:
        """是否含有必須以整張影像計算的步驟（直方圖等化、去背）。"""
        return self.equalize.enabled or self.background.enabled

    def margin(self) -> int:
        """各鄰域運算疊加後的總影響半徑（不含直方圖等化與去背，它們需要整張影像）。"""
        return self.filt.radius() + self.morph.radius() + self.smooth.radius()

    def scaled(self, s: float) -> Pipeline:
        # 直方圖等化（格數、對比限制）與去背的參數都是相對於影像大小的比例，預覽時不需要縮放
        return replace(self, filt=self.filt.scaled(s), morph=self.morph.scaled(s),
                       smooth=self.smooth.scaled(s))


def pipeline_front(h: np.ndarray, s: np.ndarray, v: np.ndarray, p: Pipeline) -> np.ndarray:
    """直方圖等化之前的步驟：HSV 調整（逐像素運算）。"""
    return hsv_to_rgb(*adjust_hsv(h, s, v, p.hsv))


def pipeline_tail(rgb: np.ndarray, p: Pipeline) -> np.ndarray:
    """濾波之後的步驟：③ 形態學 → ④ 最後平滑化。"""
    return apply_filter(apply_morph(rgb, p.morph), p.smooth)


def pipeline_back(rgb: np.ndarray, p: Pipeline) -> np.ndarray:
    """直方圖等化之後的步驟：② 濾波 → ③ 形態學 → ④ 最後平滑化。"""
    return pipeline_tail(apply_filter(rgb, p.filt), p)


def run_pipeline(h: np.ndarray, s: np.ndarray, v: np.ndarray, p: Pipeline) -> np.ndarray:
    """由整張原圖的 H、S、V 通道執行完整流程，回傳輸出的 uint8 RGB 影像。"""
    enhanced = apply_equalize(pipeline_front(h, s, v, p), p.equalize)
    out = pipeline_back(enhanced, p)
    if p.background.enabled:
        mask, _ = background_mask(hsv_to_rgb(h, s, v), apply_filter(enhanced, p.filt), p.background)
        out = fill_background(out, mask, p.background.fill)
    return out


def channel_images(rgb: np.ndarray, hue_mode: str = "gray"):
    """把 RGB 影像分解成可顯示的 (H 圖, S 圖, V 圖)。"""
    h, s, v = rgb_to_hsv(rgb)
    return hue_to_image(h, hue_mode), to_uint8(s), to_uint8(v)


def _row_chunks(rows: int, chunk_rows: int, margin: int):
    """分塊處理用的列範圍：依序產生 (要讀取的列, 結果中要保留的列, 要寫入的列)。

    每塊上下多讀 margin 列，讓鄰域運算在分塊交界處的結果與整張一起計算完全相同。
    """
    for y in range(0, rows, chunk_rows):
        y0, y1 = max(0, y - margin), min(rows, y + chunk_rows + margin)
        n = min(chunk_rows, rows - y)
        yield slice(y0, y1), slice(y - y0, y - y0 + n), slice(y, y + n)


def process_front(rgb: np.ndarray, p: Pipeline, chunk_rows: int = 512) -> np.ndarray:
    """以原始解析度分塊計算直方圖等化之前的步驟（HSV 調整），回傳 uint8 RGB。"""
    out = np.empty_like(rgb)
    for src, keep, dst in _row_chunks(rgb.shape[0], chunk_rows, 0):
        out[dst] = pipeline_front(*rgb_to_hsv(rgb[src]), p)[keep]
    return out


def process_back(rgb: np.ndarray, p: Pipeline, hue_mode: str = "gray", chunk_rows: int = 512,
                 mask: np.ndarray | None = None):
    """以原始解析度分塊計算 ② 濾波 → ③ 形態學 → ④ 最後平滑化，回傳 (輸出 RGB, H 圖, S 圖, V 圖)。

    mask：⑤ 去背用的 Mask（見 background_mask），None 代表不去背。
    """
    rows, cols = rgb.shape[:2]
    outs = (np.empty_like(rgb),
            np.empty((rows, cols, 3) if hue_mode == "color" else (rows, cols), np.uint8),
            np.empty((rows, cols), np.uint8),
            np.empty((rows, cols), np.uint8))
    for src, keep, dst in _row_chunks(rows, chunk_rows, p.margin()):
        out = pipeline_back(rgb[src], p)[keep]
        if mask is not None:
            out = fill_background(out, mask[dst], p.background.fill)
        for target, img in zip(outs, (out, *channel_images(out, hue_mode))):
            target[dst] = img
    return outs


def process_image(rgb: np.ndarray, p: Pipeline, hue_mode: str = "gray", chunk_rows: int = 512):
    """以原始解析度處理整張影像，回傳 (輸出 RGB, H 圖, S 圖, V 圖)。

    分塊計算以控制大圖的記憶體用量；直方圖等化與去背需要整張影像，所以在分塊之外計算。
    """
    enhanced, mask = apply_equalize(process_front(rgb, p, chunk_rows), p.equalize), None
    if p.background.enabled:
        mask, _ = background_mask(rgb, apply_filter(enhanced, p.filt), p.background)
    return process_back(enhanced, p, hue_mode, chunk_rows, mask)


def recommend_pipeline(rgb: np.ndarray, seg: np.ndarray) -> Pipeline:
    """「一鍵自動改善」的建議參數：依主體的明暗決定 Gamma 與 CLAHE 強度，再加上輕度去雜訊與去背。

    rgb：（預覽）影像；seg：grabcut_segment 的結果，只統計主體的亮度，避免受大片背景影響。
    找不到明顯主體時（例如文件、紋理）不去背，以免把內容當成背景刪掉。
    """
    v = to_gray(rgb, "value")
    background = extreme_background(rgb)
    if seg.any():
        v = v[refine_mask(seg, rgb) > 0]
    elif background is not None:  # 沒有明確主體時，至少不讓全白／全黑的背景影響亮度統計
        v = v[cv2.resize(background, rgb.shape[1::-1], interpolation=cv2.INTER_NEAREST) == 0]
    lo, mid, hi = (float(x) / 255 for x in np.percentile(v, (5, 50, 95))) if v.size else (0.0, 0.5, 1.0)
    # 主體偏暗時提亮，讓亮度中位數接近 0.6（mid ^ γ = 0.6）；只提亮不調暗，並限制幅度以免放大太多雜訊
    gamma = math.log(0.6) / math.log(min(max(mid, 0.02), 0.98))
    return Pipeline(hsv=HSVParams(val_gamma=round(min(max(gamma, 0.5), 1.0), 2)),
                    filt=FilterParams("bilateral", ksize=5, sigma_color=30.0),
                    equalize=EqualizeParams(enabled=True, clip_limit=3.0 if hi - lo < 0.45 else 2.0),
                    background=BackgroundParams(enabled=bool(seg.any())))


# ----------------------------------------------------------------------------- 轉灰階

# 代碼 → (顯示名稱, 公式, 說明)；說明文字不含空白，讓 Tk 換行時不會斷得零碎
GRAY_METHODS = {
    "bt601": ("加權平均 BT.601（OpenCV 預設）", "Y=0.299R+0.587G+0.114B",
              "依人眼對綠色最敏感、藍色最不敏感來加權；cv2.COLOR_RGB2GRAY就是這個公式。"),
    "bt709": ("加權平均 BT.709（HDTV／sRGB）", "Y=0.2126R+0.7152G+0.0722B",
              "高畫質電視與sRGB標準採用的權重，綠色比重比BT.601更高。"),
    "average": ("平均值", "Y=(R+G+B)/3",
                "最直覺但不符合人眼感知：純紅、純綠、純藍會變成一樣亮。"),
    "value": ("HSV 明度 V", "Y=max(R,G,B)",
              "等同本工具的V通道；所有鮮豔的純色都會變成最亮的白。"),
    "lightness": ("HSL 亮度 L", "Y=(max(R,G,B)+min(R,G,B))/2",
                  "取最大值與最小值的平均；純色一律變成中間灰。"),
    "lab": ("CIE L*（Lab 感知亮度）", "L*=116·f(Y/Yn)−16 → 0~255",
            "考慮人眼對亮度的非線性感知，明暗分布最接近肉眼所見。"),
}
_GRAY_WEIGHTS = {"bt709": (0.2126, 0.7152, 0.0722), "average": (1 / 3, 1 / 3, 1 / 3)}


def to_gray(rgb: np.ndarray, method: str = "bt601") -> np.ndarray:
    """uint8 RGB 影像 → uint8 灰階影像（方法見 GRAY_METHODS）。"""
    if method == "bt601":
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if method in _GRAY_WEIGHTS:
        return cv2.transform(rgb, np.array([_GRAY_WEIGHTS[method]], np.float32))
    if method == "value":
        r, g, b = cv2.split(rgb)
        return np.maximum(np.maximum(r, g), b)  # 同 rgb.max(axis=2)，但快數倍
    if method == "lightness":
        total = rgb.max(axis=2).astype(np.uint16) + rgb.min(axis=2)
        return ((total + 1) // 2).astype(np.uint8)
    if method == "lab":  # OpenCV 8-bit 的 L 通道已換算成 L*×255/100
        return cv2.extractChannel(cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab), 0)
    raise ValueError(f"未知的灰階方法：{method}")


# ----------------------------------------------------------------------------- Mask 疊圖

OVERLAY_MODES = {
    "fill": "半透明上色",
    "contour": "輪廓線",
    "both": "上色＋輪廓線",
    "cutout": "只保留 Mask 區域（去背）",
}


@dataclass(frozen=True)
class OverlayParams:
    """Mask 疊圖參數：Mask 由輸出影像的「灰階 > 門檻」決定，再疊到原始 RGB 影像上。"""

    mode: str = "fill"
    color: tuple[int, int, int] = (255, 40, 40)  # 疊圖顏色（RGB）
    alpha: float = 0.45                         # 上色的不透明度
    thickness: int = 2                          # 輪廓線粗細（原始解析度的像素）
    threshold: float = 127.0                    # 灰階 > 門檻者為 Mask
    invert: bool = False                        # 反轉 Mask


def make_mask(rgb: np.ndarray, threshold: float = 127.0, invert: bool = False) -> np.ndarray:
    """由影像產生二值 Mask（uint8，255＝Mask）：灰階 > 門檻者為 Mask，invert 時相反。"""
    mode = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
    return cv2.threshold(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), threshold, 255, mode)[1]


def overlay_mask(base: np.ndarray, mask: np.ndarray, op: OverlayParams, scale: float = 1.0) -> np.ndarray:
    """把 Mask 疊到 base（原始 RGB 影像）上；scale 用於預覽時等比例縮小輪廓線粗細。"""
    if op.mode == "cutout":
        return cv2.bitwise_and(base, base, mask=mask)  # Mask 以外變黑
    out = base.copy()
    if op.mode in ("fill", "both"):
        tint = cv2.addWeighted(base, 1.0 - op.alpha, np.full_like(base, op.color), op.alpha, 0)
        np.copyto(out, tint, where=mask[..., None] > 0)
    if op.mode in ("contour", "both"):
        # RETR_LIST 會連物體內部的洞一起描邊，方便檢查閉合有沒有把洞補起來
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(out, contours, -1, tuple(int(c) for c in op.color),
                         max(1, round(op.thickness * scale)), cv2.LINE_AA)
    return out


# ----------------------------------------------------------------------------- 直方圖

HIST_SOURCES = {"output": "輸出影像", "orig": "原始影像", "compare": "比較：原始（藍灰填色）vs 輸出（彩色線）"}
_HIST_COMPARE_FILL = (105, 120, 160)  # 比較模式中原始影像的填色（藍灰，與各通道顏色都分得開）
HIST_SPACES = {"rgb": "RGB（R、G、B 各一張）", "hsv": "HSV（H、S、V 各一張）", "gray": "灰階（使用「灰階」分頁的公式）"}
_HIST_COLORS = {"R": (255, 95, 95), "G": (95, 220, 115), "B": (100, 155, 255), "H": (255, 190, 70),
                "S": (205, 125, 255), "V": (235, 235, 235), "Gray": (220, 220, 220)}
_HIST_TICKS = {  # 種類 → [(bin 位置, 刻度文字)]
    "u8": [(0, "0"), (64, "64"), (128, "128"), (192, "192"), (255, "255")],
    "unit": [(0, "0"), (64, "0.25"), (128, "0.5"), (191, "0.75"), (255, "1")],
    "hue": [(0, "0"), (45, "90"), (90, "180"), (135, "270"), (180, "360")],
}


@dataclass(frozen=True)
class ChannelHist:
    """單一通道的直方圖與統計值。"""

    name: str           # R／G／B／H／S／V／Gray
    counts: np.ndarray  # 各 bin 的像素數
    kind: str           # "u8"：0~255；"unit"：0~1（以 256 階表示）；"hue"：0°~360°（每 bin 2°）
    stat: str           # 統計摘要（ASCII，可直接畫在圖上）


def _calc_hist(img: np.ndarray, bins: int, mask: np.ndarray | None = None) -> np.ndarray:
    return cv2.calcHist([img], [0], mask, [bins], [0, bins]).ravel()


def compute_histograms(rgb: np.ndarray, space: str = "rgb", gray_method: str = "bt601",
                       mask: np.ndarray | None = None) -> list[ChannelHist]:
    """計算 uint8 RGB 影像在指定色彩空間的各通道直方圖與統計值。

    mask：只統計 255 的像素（去背時只看主體，否則填上的黑色或白色背景會蓋過其他數值）。
    """
    if mask is not None and not mask.any():
        mask = None
    note = "" if mask is None else "  (subject)"
    if space == "gray":
        g = to_gray(rgb, gray_method)
        m, s = (float(x[0, 0]) for x in cv2.meanStdDev(g, mask=mask))
        return [ChannelHist("Gray", _calc_hist(g, 256, mask), "u8", f"mean {m:.1f}  std {s:.1f}{note}")]
    if space == "rgb":
        means, stds = cv2.meanStdDev(rgb, mask=mask)
        return [ChannelHist(name, _calc_hist(np.ascontiguousarray(rgb[..., i]), 256, mask), "u8",
                            f"mean {means[i, 0]:.1f}  std {stds[i, 0]:.1f}{note}")
                for i, name in enumerate("RGB")]
    # HSV 用 OpenCV 8-bit 格式統計：H 0~179（每階 2°）、S／V 0~255，與 cv2.inRange 的數值一致
    h, s, v = cv2.split(cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV))
    ang = (h if mask is None else h[mask > 0]).astype(np.float32) * np.float32(np.pi / 90.0)  # H×2° 轉弧度
    circ = round(math.degrees(math.atan2(float(np.sin(ang).mean()), float(np.cos(ang).mean()))), 1) % 360.0
    ms, ss = (float(x[0, 0]) / 255 for x in cv2.meanStdDev(s, mask=mask))
    mv, sv = (float(x[0, 0]) / 255 for x in cv2.meanStdDev(v, mask=mask))
    return [ChannelHist("H", _calc_hist(h, 180, mask), "hue", f"circular mean {circ:.1f} deg{note}"),
            ChannelHist("S", _calc_hist(s, 256, mask), "unit", f"mean {ms:.3f}  std {ss:.3f}{note}"),
            ChannelHist("V", _calc_hist(v, 256, mask), "unit", f"mean {mv:.3f}  std {sv:.3f}{note}")]


def _hist_ceiling(kind: str, vals: list[np.ndarray]) -> tuple[float, bool]:
    """直方圖縱軸的上限與是否有截斷。

    大片全黑／全白的背景會在兩端形成極高的尖峰，把其他數值壓成一條線；
    尖峰遠高於中間的數值時，縱軸改以中間的數值為準，超出的部分截斷。
    """
    top = max(float(v.max()) for v in vals) or 1.0
    inner = slice(1, None) if kind == "hue" else slice(13, -13)
    middle = max(float(v[inner].max()) for v in vals)
    if middle > 0 and top > 3.0 * middle:
        return 1.15 * middle, True
    return top, False


def hist_bin_label(kind: str, b: int) -> str:
    """直方圖第 b 個 bin 代表的數值（滑鼠讀值用）。"""
    if kind == "hue":
        return f"H ≈ {b * 2}°"
    if kind == "unit":
        return tr("{value:.3f}（第 {b} 階）").format(value=b / 255, b=b)
    return f"{b}"


def draw_histograms(main: list[ChannelHist], size: tuple[int, int],
                    compare: list[ChannelHist] | None = None, log: bool = False, scale: float = 1.0):
    """把直方圖畫成 RGB 影像，每個通道一張子圖上下排列。

    compare：另一組直方圖（例如原始影像），以藍灰色填色畫在底層方便比較。
    回傳 (影像, 版面)；版面記錄各子圖位置與數據，供滑鼠讀值使用。
    """
    w, h = size
    img = np.full((h, w, 3), (30, 31, 35), np.uint8)
    font, fs = cv2.FONT_HERSHEY_SIMPLEX, 0.36 * scale
    lw = max(1, round(scale))
    pad, text_h = round(6 * scale), round(13 * scale)
    band = h / len(main)
    layout = []
    for i, ch in enumerate(main):
        top, bottom = round(i * band), round((i + 1) * band)
        x0, x1 = pad, w - pad
        y0, y1 = top + pad + text_h, bottom - text_h - pad
        if x1 - x0 < 10 or y1 - y0 < 10:
            continue
        color = _HIST_COLORS[ch.name]
        n = len(ch.counts)
        # 格線與刻度
        for b, label in _HIST_TICKS[ch.kind]:
            x = round(x0 + b / n * (x1 - x0))
            cv2.line(img, (x, y0), (x, y1), (52, 54, 60), 1)
            (tw, _), _ = cv2.getTextSize(label, font, fs, 1)
            cv2.putText(img, label, (min(max(x - tw // 2, 0), w - tw), y1 + text_h), font, fs,
                        (150, 150, 155), 1, cv2.LINE_AA)
        cv2.rectangle(img, (x0, y0), (x1, y1), (70, 72, 80), 1)
        # 縱軸正規化（兩組資料共用同一尺度才能比較）
        series = [c.counts for c in ((compare[i],) if compare else ())] + [ch.counts]
        vals = [np.log1p(c) if log else c for c in series]
        ymax, clipped = (max(float(v.max()) for v in vals) or 1.0, False) if log else _hist_ceiling(ch.kind, vals)
        xs = x0 + (np.arange(n) + 0.5) / n * (x1 - x0)

        def polyline(v):
            ys = y1 - np.minimum(v / ymax, 1.0) * (y1 - y0)
            return np.round(np.stack([xs, ys], 1)).astype(np.int32)

        def fill(pts, rgb, alpha):
            layer = img.copy()
            poly = np.vstack([[[x0, y1]], pts, [[x1, y1]]]).astype(np.int32)
            cv2.fillPoly(layer, [poly], rgb, cv2.LINE_AA)
            cv2.addWeighted(layer, alpha, img, 1 - alpha, 0, dst=img)

        if compare:
            fill(polyline(vals[0]), _HIST_COMPARE_FILL, 0.6)
        pts = polyline(vals[-1])
        fill(pts, color, 0.25)
        cv2.polylines(img, [pts], False, color, lw, cv2.LINE_AA)
        suffix = "  (log)" if log else "  (peak clipped)" if clipped else ""
        cv2.putText(img, f"{ch.name}  {ch.stat}{suffix}", (x0 + 2, top + pad + text_h - 3),
                    font, fs, color, 1, cv2.LINE_AA)
        layout.append({"name": ch.name, "kind": ch.kind, "rect": (x0, y0, x1, y1), "band": (top, bottom),
                       "counts": ch.counts, "compare": compare[i].counts if compare else None})
    return img, layout


def process_pixel(rgb: np.ndarray, x: int, y: int, p: Pipeline) -> np.ndarray:
    """計算單一像素的輸出 RGB，結果與整張處理相同。

    一般只需處理周圍 margin 範圍，速度很快；啟用直方圖等化或去背時必須處理整張影像，會比較慢。
    """
    if p.needs_whole_image:
        return process_image(rgb, p)[0][y, x].copy()
    rows, cols = rgb.shape[:2]
    m = p.margin()
    y0, x0 = max(0, y - m), max(0, x - m)
    crop = rgb[y0:min(rows, y + m + 1), x0:min(cols, x + m + 1)]
    return run_pipeline(*rgb_to_hsv(crop), p)[y - y0, x - x0].copy()


# ----------------------------------------------------------------------------- 檔案

def load_rgb_image(path: str | Path) -> np.ndarray:
    """讀取影像並轉為 uint8 RGB（支援中文路徑；透明區域鋪白底；依 EXIF 自動轉正）。"""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im.convert("RGBA"))
        return np.array(im.convert("RGB"))


def save_image(arr: np.ndarray, path: Path) -> None:
    """儲存 uint8 影像（JPEG 使用高品質設定）。"""
    im = Image.fromarray(arr)
    if path.suffix.lower() in (".jpg", ".jpeg"):
        im.save(path, quality=95, subsampling=0)
    else:
        im.save(path)


def gray_ramp(width: int, height: int) -> np.ndarray:
    """0→1 的灰階色帶（圖例用）。"""
    row = np.linspace(0, 255, width).round().astype(np.uint8)
    return np.repeat(row[None, :], height, axis=0)


def hue_ramp(width: int, height: int) -> np.ndarray:
    """0°→360° 的色相環色帶（圖例用）。"""
    hue = np.linspace(0, 360, width, endpoint=False, dtype=np.float32)[None, :]
    return np.repeat(hue_to_image(hue, "color"), height, axis=0)


# =============================================================================
# 使用者介面
# =============================================================================

APP_TITLE = "HSV 即時調整工具"
CANVAS_BG = "#2b2d31"
NOTE_FG = "#555555"

FORMULA_TEXT = (
    "H' = (H + ΔH) mod 360\n"
    "S' = clip(S·a + b, 0, 1)\n"
    "V' = clip(V·c + d, 0, 1) ^ γ"
)

PIPELINE_TEXT = (
    "流程：HSV調整→①直方圖等化→②濾波→\n"
    "③形態學→④平滑化→⑤去背→輸出\n"
    "下排H、S、V面板顯示的是「輸出影像」的通道。"
)

STATUS_HINT = (
    "將滑鼠移到任一影像上，可查看該像素處理前後的 RGB／HSV 數值。\n"
    "提示：滑桿可用方向鍵或滑鼠滾輪微調（按住 Shift 為 10 倍），F1 開啟使用說明。"
)

HELP_TEXT = """【HSV 是什麼】
H（Hue，色相）：顏色在色相環上的角度。0°＝紅、60°＝黃、120°＝綠、180°＝青、240°＝藍、300°＝洋紅。
S（Saturation，飽和度）：顏色的純度，0＝灰色，1＝最鮮豔。
V（Value，明度）：R、G、B 三者中的最大值，0＝黑。

【處理流程】
原圖 → HSV 調整 → ① 直方圖等化 → ② 濾波 → ③ 形態學 → ④ 最後平滑化 → ⑤ 去背 → 輸出影像。
每一步預設都是關閉的，所以剛開啟影像時輸出會和原圖相同。想快速看到效果，請按左上方的「一鍵自動改善」：它會依影像自動設定亮度（Gamma）、對比（CLAHE）、去雜訊（雙邊濾波）與去背，設定好的數值都會顯示在各分頁，可以再手動微調。找不到明顯主體時（例如文件）不會去背。
下排 H、S、V 面板是由「輸出影像」分解出的通道，所以濾波、直方圖等化、形態學與平滑化的效果在通道上也看得到。

【改善前後對照 Demo】
上排專門有一格展示整套流程的成果（可用左上方的「顯示改善前後對照」關閉）：左側是原始影像，右側是依序套用全部步驟後的結果。在圖上按住滑鼠左右拖曳可移動分隔線，逐處檢查改善效果。

【直方圖等化 HE／CLAHE】
在「等化」分頁勾選後，會對影像做等化，下排多一格前後對照。等化是把擠在一起的亮度拉開，讓過暗、過亮或霧霧的影像看得出細節。
• HE（Histogram Equalization，全域直方圖等化）：用整張影像的累積直方圖 CDF 當對照表，新亮度＝(CDF−CDF最小值)÷(像素數−CDF最小值)×255。不需要參數，整體對比提升最明顯；但只有一個對照表，光線不均時亮區或暗區會失去細節，平坦區域的雜訊也會被放大。
• CLAHE（Contrast Limited Adaptive Histogram Equalization，限制對比度自適應直方圖等化）：針對 HE 的缺點改良。
　Adaptive（自適應）：把影像切成 n×n 格，各格分別等化，再以雙線性內插銜接，避免出現格子邊界。
　Contrast Limited（限制對比）：先把直方圖超過 clip limit 的部分削掉、平均分給所有階再等化，限制雜訊放大的倍率。
　clip limit 越大對比越強、雜訊也越明顯，常用 2~4；格數 n 越多越強調小範圍細節，常用 8。
• 彩色影像應只處理「亮度」（HSV 的 V 或 Lab 的 L*）；R、G、B 分別處理會偏色，可切換比較。
等化也會放大雜訊，所以下一步接 ② 濾波，把放大的雜訊去除；雜訊多時請把濾波調強一些。等化能拉開物體與背景的差異，所以排在形態學（二值化分割）之前。
• 排除全白／全黑的背景：背景是極端值時，它的像素數遠多於主體，會主導整個對照表，讓主體變得更暗或更亮、背景的雜訊也被放大。勾選後會先找出與畫面邊緣相連的全白或全黑區域，只用其餘部分建立對照表；取消勾選就是教科書的標準做法。背景若是漸層（例如紙張上的陰影）則不會排除。
小實驗：開啟「直方圖」並選「比較」，再切換 HE 與 CLAHE，可看到 HE 把直方圖拉滿整個 0~255，CLAHE 則溫和得多。

【濾波方法】
• 均值：k×k 鄰域平均，簡單快速，但邊緣也會變模糊。
• 高斯：以高斯權重加權平均，σ 越大越模糊，效果比均值自然。
• 中值：取鄰域中位數，去除椒鹽雜訊效果最好，也較能保留邊緣。
• 雙邊：同時考慮距離（σs）與顏色差異（σc），平滑區域但保留邊緣。
• 銳化（Unsharp Masking）：原圖 + 強度 ×（原圖 − 高斯模糊），強化細節。

【形態學運算】（以結構元素 B 掃過影像 A）
• 侵蝕 A⊖B：取範圍內最小值，亮區縮小。　• 膨脹 A⊕B：取最大值，亮區擴大。
• 斷開＝先侵蝕再膨脹：去除小亮點。　• 閉合＝先膨脹再侵蝕：填補小暗洞與縫隙。
• 梯度＝膨脹−侵蝕：取輪廓。　• 頂帽＝原圖−斷開：取小亮細節。　• 黑帽＝閉合−原圖：取小暗細節。
「作用影像」可選彩色（RGB 各通道分別運算）、灰階或二值化。教科書的經典範例請選「二值化」：閉合可填補物體內的小洞，斷開可去除背景的小雜點。二值化門檻可用 Otsu 法自動決定（由預覽影像計算）。

【⑤ 去背】
在「去背」分頁勾選後，輸出影像只保留主體，其餘填上黑色或白色；存檔時另外輸出透明背景的 _nobg.png。
• GrabCut：以畫面最外圈當作背景，反覆估計主體與背景的顏色分布來切割，適合照片。外圈顏色大致一致時（例如白底），碰到邊緣的主體也能辨認；背景雜亂、或主體與背景顏色相近時，結果可能不完整。找不到主體時會自動改用 Otsu。
• Otsu 二值化：由等化、濾波後的灰階自動決定門檻，速度快，適合背景單純的影像。背景是全白或全黑時，直接以背景的亮度為準，主體的暗部不會被誤當成背景。
• 忽略小區塊：判斷主體時看的是整體，不是個別的點。面積小於最大主體 5%（可調整）的區塊視為雜點，所以零星的深點不會被當成主體；真正的主體有大有小時，請把數值調低。
• 整理 Mask：先斷開去除雜點，再閉合補起縫隙（就是形態學運算）。主體與背景判斷相反時，請勾選「反轉」。
和「形態學」分頁的「二值化」不同：二值化會把整個輸出變成黑白，去背則是把二值結果當成 Mask，保留主體原本的顏色。

【Mask 疊圖】
在「疊圖」分頁勾選後，上排會多一格疊圖：Mask＝最終輸出影像中「灰階 > 門檻」的像素，疊在原始 RGB 影像上，用來檢查分割結果是否貼合物體。啟用「去背」時，改為顯示去背的 Mask。
疊圖方式：半透明上色、輪廓線、上色＋輪廓線、只保留 Mask 區域（去背）。建議先在「形態學」分頁選「二值化」做出乾淨的 Mask。

【直方圖 Demo】
在「直方圖」分頁勾選後，上排會多一格直方圖，可選 RGB、HSV 或灰階，來源可選輸出、原始或兩者比較（原始＝藍灰填色，輸出＝彩色線）。滑鼠移到直方圖上可讀取該數值的像素數與比例。啟用去背時只統計主體（標示 subject）；兩端有極高的尖峰時會截斷（標示 peak clipped），才看得清楚其他數值。
小實驗：調整明度倍率 c，V 直方圖會左右伸縮；直方圖擠在一起代表對比低，分布越開對比越高。啟用直方圖等化並選「比較」，可看到直方圖被拉開。

【轉灰階 Demo】
在「灰階」分頁勾選後，下排會多一格灰階影像（由輸出影像轉換），可切換 6 種公式比較差異：
加權平均 BT.601（OpenCV 預設）、BT.709、平均值、HSV 明度 V、HSL 亮度 L、CIE L*。
小實驗：把色相 ΔH 轉一圈，「平均值」與「V」的灰階不會變，加權平均與 L* 則會明顯改變，因為人眼對不同顏色的亮度感受不同。

【操作方式】
• 拖曳滑桿即時調整；點一下滑桿後可用方向鍵微調，或在滑桿上滾動滑鼠滾輪（按住 Shift 為 10 倍步進）。
• 數字框可直接輸入數值，按 Enter 套用；↺ 重設單一參數，Ctrl+R 全部重設。
• 滑鼠移到任一影像上，所有面板會標示同一位置，狀態列顯示該像素處理前後的 RGB／HSV 數值，以及 OpenCV 8-bit 格式（H 0~179、S／V 0~255），方便撰寫 cv2.inRange。
• 「儲存結果」以原始解析度輸出 4 個檔案：輸出影像，以及加上 _H、_S、_V 後綴的通道影像（H 依目前顯示方式輸出）；有勾選轉灰階時多輸出 _gray，有勾選 Mask 疊圖時多輸出 _mask 與 _overlay，有勾選直方圖時多輸出 _hist，有啟用直方圖等化時多輸出 _he 或 _clahe（等化剛做完、濾波之前的影像），有勾選改善前後對照時多輸出 _compare，有啟用去背時多輸出 _nobg.png（透明背景）。

【注意事項】
• 啟用直方圖等化或去背時，狀態列的輸出數值取自預覽影像（這兩步需要整張影像才能計算），與存檔結果可能有些微差異。
• 預覽影像是縮小過的。為了讓預覽接近原圖效果，k、σ 會依縮放比例等比例縮小；大圖配上小的 k 時預覽變化不明顯屬正常現象，實際效果以存檔結果為準。
• H 是環狀數值：灰階顯示時 0° 為黑、接近 360° 為白，但兩者其實都是紅色。
• 黑、白、灰色像素（S≈0）沒有色相，OpenCV 將其 H 定為 0°（紅），所以調高 S 偏移 b 時這些區域會偏紅。"""


@dataclass(frozen=True)
class SliderSpec:
    key: str        # 對應參數的欄位名稱
    label: str
    lo: float
    hi: float
    step: float     # 數值會對齊到 lo + n × step
    default: float
    fmt: str        # 數值顯示格式


SLIDER_SPECS = (
    SliderSpec("hue_shift", "ΔH  色相位移（度）", -180, 180, 1, 0, "{:+.0f}"),
    SliderSpec("sat_gain", "a  飽和度倍率", 0, 3, 0.01, 1, "{:.2f}"),
    SliderSpec("sat_offset", "b  飽和度偏移", -1, 1, 0.01, 0, "{:+.2f}"),
    SliderSpec("val_gain", "c  明度倍率", 0, 3, 0.01, 1, "{:.2f}"),
    SliderSpec("val_offset", "d  明度偏移", -1, 1, 0.01, 0, "{:+.2f}"),
    SliderSpec("val_gamma", "γ  明度 Gamma（<1 變亮）", 0.2, 3, 0.01, 1, "{:.2f}"),
)

FILTER_SLIDER_SPECS = (
    SliderSpec("ksize", "k  核大小／鄰域直徑（奇數）", 1, 31, 2, 5, "{:.0f}"),
    SliderSpec("sigma", "σ  高斯標準差", 0.1, 10, 0.1, 1.5, "{:.1f}"),
    SliderSpec("sigma_color", "σc  色彩相似度", 1, 200, 1, 50, "{:.0f}"),
    SliderSpec("sigma_space", "σs  空間距離", 0.5, 50, 0.5, 5, "{:.1f}"),
    SliderSpec("amount", "銳化強度", 0, 5, 0.05, 1, "{:.2f}"),
)


class SliderRow:
    """一組參數控制：標題、數值輸入框、重設鈕，以及滑桿本體。"""

    def __init__(self, master, spec: SliderSpec, on_change: Callable[[], None]):
        self.spec = spec
        self._on_change = on_change
        self.var = tk.DoubleVar(value=spec.default)
        self.text = tk.StringVar()

        self.frame = frame = ttk.Frame(master)
        frame.pack(fill="x", pady=(0, 8))
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text=tr(spec.label)).grid(row=0, column=0, sticky="w")
        entry = ttk.Entry(frame, textvariable=self.text, width=7, justify="right")
        entry.grid(row=0, column=1, padx=(6, 2))
        ttk.Button(frame, text="↺", width=3, command=self.reset).grid(row=0, column=2)
        self.scale = ttk.Scale(frame, from_=spec.lo, to=spec.hi, variable=self.var,
                               orient="horizontal")
        self.scale.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(2, 0))

        for seq in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            entry.bind(seq, self._commit_text)
        self.scale.bind("<Button-1>", lambda e: self.scale.focus_set(), add="+")
        for seq, n in (("<Left>", -1), ("<Down>", -1), ("<Right>", 1), ("<Up>", 1),
                       ("<Shift-Left>", -10), ("<Shift-Down>", -10),
                       ("<Shift-Right>", 10), ("<Shift-Up>", 10)):
            self.scale.bind(seq, lambda e, n=n: self._nudge(n))
        self.scale.bind("<MouseWheel>", self._on_wheel)
        self.var.trace_add("write", self._on_var_change)
        self._sync_text()

    @property
    def value(self) -> float:
        """目前數值（已限制範圍並對齊到 lo + n × step）。"""
        sp = self.spec
        try:
            x = float(self.var.get())
        except (tk.TclError, ValueError):
            x = sp.default
        x = min(max(x, sp.lo), sp.hi)
        x = sp.lo + round((x - sp.lo) / sp.step) * sp.step
        return round(min(x, sp.hi), 6) + 0.0  # +0.0 去掉 -0.0

    def set(self, x: float) -> None:
        self.var.set(min(max(x, self.spec.lo), self.spec.hi))

    def reset(self) -> None:
        self.set(self.spec.default)

    def _nudge(self, n: int) -> str:
        self.set(self.value + n * self.spec.step)
        return "break"  # 取代 ttk.Scale 預設的按鍵行為

    def _on_wheel(self, event) -> str:
        n = 1 if event.delta > 0 else -1
        return self._nudge(n * 10 if event.state & 0x0001 else n)  # 0x0001 = Shift

    def _on_var_change(self, *_):
        self._sync_text()
        self._on_change()

    def _sync_text(self) -> None:
        self.text.set(self.spec.fmt.format(self.value))

    def _commit_text(self, _event=None) -> None:
        try:
            self.set(float(self.text.get()))
        except ValueError:
            pass
        self._sync_text()


class FilterStageUI:
    """一個濾波步驟的控制區：方法下拉選單、方法說明，以及該方法用到的參數滑桿。"""

    def __init__(self, master, title: str, methods: tuple[str, ...],
                 on_change: Callable[[], None], wrap: int):
        self.methods = methods
        self._on_change = on_change
        self.box = ttk.LabelFrame(master, text=title, padding=8)
        self.combo = ttk.Combobox(self.box, state="readonly",
                                  values=[tr(FILTER_METHODS[m]) for m in methods])
        self.combo.current(0)
        self.combo.pack(fill="x")
        self.combo.bind("<<ComboboxSelected>>", self._on_method)
        self.desc = ttk.Label(self.box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.desc.pack(anchor="w", pady=(4, 6))
        self.rows = {spec.key: SliderRow(self.box, spec, on_change) for spec in FILTER_SLIDER_SPECS}
        self._layout()

    @property
    def method(self) -> str:
        return self.methods[max(0, self.combo.current())]

    def load(self, f: FilterParams) -> None:
        """把參數填入控制項（一鍵自動改善用）。"""
        self.combo.current(self.methods.index(f.method))
        for key, row in self.rows.items():
            row.set(getattr(f, key))
        self._layout()
        self._on_change()

    def params(self) -> FilterParams:
        v = {key: row.value for key, row in self.rows.items()}
        return FilterParams(self.method, ksize=int(round(v["ksize"])), sigma=v["sigma"],
                            sigma_color=v["sigma_color"], sigma_space=v["sigma_space"],
                            amount=v["amount"])

    def reset(self) -> None:
        self.combo.current(0)
        for row in self.rows.values():
            row.reset()
        self._layout()
        self._on_change()

    def _on_method(self, _event=None) -> None:
        self.combo.selection_clear()
        self._layout()
        self._on_change()

    def _layout(self) -> None:
        """只顯示目前方法會用到的參數滑桿。"""
        method = self.method
        self.desc.configure(text=tr(FILTER_DESCRIPTIONS[method]))
        for row in self.rows.values():
            row.frame.pack_forget()
        for key in FILTER_FIELDS[method]:
            self.rows[key].frame.pack(fill="x", pady=(0, 8))


class EqualizeUI:
    """直方圖等化的控制區：啟用勾選、方法（HE／CLAHE）、參數、作用通道，以及前後對照 Demo。"""

    _TITLES = {"he": " HE Demo（前｜後） ", "clahe": " CLAHE Demo（前｜後） "}

    def __init__(self, master, enabled: tk.BooleanVar, on_toggle: Callable[[], None],
                 on_change: Callable[[], None], wrap: int):
        self.enabled = enabled
        self._on_change = on_change
        ttk.Checkbutton(master, text=tr("啟用直方圖等化（下排多顯示前後對照）"), variable=enabled,
                        command=on_toggle).pack(anchor="w")

        box = ttk.LabelFrame(master, text=tr(" ① 直方圖等化 "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        self.method = tk.StringVar(value="clahe")
        for key, (name, _) in EQUALIZE_METHODS.items():
            ttk.Radiobutton(box, text=tr(name), value=key, variable=self.method,
                            command=self._on_option).pack(anchor="w")
        self.method_desc = ttk.Label(box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.method_desc.pack(anchor="w", pady=(4, 8))
        self.clip = SliderRow(box, SliderSpec("clip_limit", "Clip Limit  對比限制（越大越強）",
                                              0.1, 10, 0.1, 2, "{:.1f}"), on_change)
        self.tiles = SliderRow(box, SliderSpec("tiles", "n  格數（切成 n×n 格）", 1, 32, 1, 8, "{:.0f}"), on_change)

        self._channel_label = ttk.Label(box, text=tr("作用通道"))
        self._channel_label.pack(anchor="w")
        self.channel = tk.StringVar(value="v")
        for key, (name, _) in EQUALIZE_CHANNELS.items():
            ttk.Radiobutton(box, text=tr(name), value=key, variable=self.channel,
                            command=self._on_option).pack(anchor="w")
        self.channel_desc = ttk.Label(box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.channel_desc.pack(anchor="w", pady=(4, 0))
        self.skip_background = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text=tr("排除全白／全黑的背景（不列入統計）"), variable=self.skip_background,
                        command=on_change).pack(anchor="w", pady=(8, 0))

        box = ttk.LabelFrame(master, text=tr(" 前後對照 Demo "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        self.split = SliderRow(box, SliderSpec("split", "分隔線位置（%，左前右後）",
                                               0, 100, 1, 50, "{:.0f}"), on_change)
        self.stats = ttk.Label(box, foreground=NOTE_FG, justify="left")
        self.stats.pack(anchor="w")

        ttk.Label(master, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("等化也會放大雜訊，可用下一步②濾波去除。\n"
                          "勾選時，存檔會多輸出_he或_clahe檔\n（等化剛做完、濾波之前的影像）。")
                  ).pack(anchor="w", pady=(10, 0))
        ttk.Button(master, text=tr("重設等化參數"), command=self.reset).pack(fill="x", pady=(8, 0))
        self._layout()

    def params(self) -> EqualizeParams:
        return EqualizeParams(enabled=self.enabled.get(), method=self.method.get(),
                              clip_limit=self.clip.value, tiles=int(round(self.tiles.value)),
                              channel=self.channel.get(), skip_background=self.skip_background.get())

    def load(self, ep: EqualizeParams) -> None:
        """把參數填入控制項（一鍵自動改善用）。"""
        self.enabled.set(ep.enabled)
        self.method.set(ep.method)
        self.channel.set(ep.channel)
        self.clip.set(ep.clip_limit)
        self.tiles.set(ep.tiles)
        self.skip_background.set(ep.skip_background)
        self._on_option()

    @property
    def panel_title(self) -> str:
        return tr(self._TITLES[self.method.get()])

    def show_stats(self, before: np.ndarray, after: np.ndarray, region: np.ndarray | None) -> None:
        """顯示增強前後的局部對比；region：實際列入統計的範圍（見 statistics_region）。"""
        a, b = (local_contrast(to_gray(im), region) for im in (before, after))
        ratio = tr("（{ratio:.2f} 倍）").format(ratio=b / a) if a >= 0.05 else ""
        text = tr("局部對比：{a:.1f} → {b:.1f}{ratio}").format(a=a, b=b, ratio=ratio)
        if region is not None:
            text += "\n" + tr("已排除極端背景：佔畫面 {ratio:.0%}").format(
                ratio=1 - cv2.countNonZero(region) / region.size)
        self.stats.configure(text=text)

    def reset(self) -> None:
        """參數回到預設值；保留目前選擇的方法。"""
        self.channel.set("v")
        self.skip_background.set(True)
        for row in (self.clip, self.tiles, self.split):
            row.reset()
        self._on_option()

    def _on_option(self) -> None:
        self._layout()
        self._on_change()

    def _layout(self) -> None:
        """更新說明文字；HE 沒有參數，所以只在 CLAHE 時顯示滑桿。"""
        self.method_desc.configure(text=tr(EQUALIZE_METHODS[self.method.get()][1]))
        self.channel_desc.configure(text=tr(EQUALIZE_CHANNELS[self.channel.get()][1]))
        for row in (self.clip, self.tiles):
            if self.method.get() == "clahe":
                row.frame.pack(fill="x", pady=(0, 8), before=self._channel_label)
            else:
                row.frame.pack_forget()


class MorphStageUI:
    """形態學運算的控制區：運算種類、結構元素（含圖示），以及作用影像（彩色／灰階／二值化）。"""

    def __init__(self, master, on_change: Callable[[], None], wrap: int, ui_scale: float):
        self._on_change = on_change
        self._ui_scale = ui_scale
        self._se_photo = None

        # ---- 運算與結構元素
        self.box = ttk.LabelFrame(master, text=tr(" ③ 形態學運算 "), padding=8)
        self.combo = ttk.Combobox(self.box, state="readonly",
                                  values=[tr(name) for name, _, _ in MORPH_OPS.values()])
        self.combo.current(0)
        self.combo.pack(fill="x")
        self.combo.bind("<<ComboboxSelected>>", self._on_op)
        self.desc = ttk.Label(self.box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.desc.pack(anchor="w", pady=(4, 6))
        row = ttk.Frame(self.box)
        row.pack(fill="x")
        ttk.Label(row, text=tr("結構元素")).pack(side="left")
        self.shape = tk.StringVar(value="rect")
        for key, (name, _) in MORPH_SHAPES.items():
            ttk.Radiobutton(row, text=tr(name), value=key, variable=self.shape,
                            command=self._on_se_change).pack(side="left", padx=(8, 0))
        self.se_view = ttk.Label(self.box, compound="left", foreground=NOTE_FG, justify="left")
        self.se_view.pack(anchor="w", pady=(6, 6))
        self.ksize = SliderRow(self.box, SliderSpec("ksize", "k  結構元素大小（奇數）", 1, 31, 2, 5, "{:.0f}"),
                               self._on_se_change)
        self.iters = SliderRow(self.box, SliderSpec("iterations", "迭代次數", 1, 10, 1, 1, "{:.0f}"),
                               on_change)

        # ---- 作用影像
        self.tbox = ttk.LabelFrame(master, text=tr(" 作用影像 "), padding=8)
        self.target = tk.StringVar(value="color")
        for key, name in MORPH_TARGETS.items():
            ttk.Radiobutton(self.tbox, text=tr(name), value=key, variable=self.target,
                            command=self._on_target).pack(anchor="w")
        self.bin_frame = ttk.Frame(self.tbox)  # 只有二值化時才顯示
        self.otsu = tk.BooleanVar(value=True)
        self.otsu_cb = ttk.Checkbutton(self.bin_frame, text=tr("自動門檻（Otsu 法）"), variable=self.otsu,
                                       command=self._on_target)
        self.otsu_label = ttk.Label(self.bin_frame, foreground=NOTE_FG)
        self.thresh = SliderRow(self.bin_frame, SliderSpec("threshold", "二值化門檻", 0, 255, 1, 128, "{:.0f}"),
                                on_change)
        self.invert = tk.BooleanVar(value=False)
        self.invert_cb = ttk.Checkbutton(self.bin_frame, text=tr("反相（物體比背景暗時勾選）"),
                                         variable=self.invert, command=on_change)
        self.note = ttk.Label(self.tbox, wraplength=wrap, foreground=NOTE_FG, justify="left",
                              text=tr("灰階與二值化使用「灰階」分頁選擇的公式。\n"
                                      "教科書經典範例請選「二值化」：閉合填補小洞、斷開去除小雜點。\n"
                                           "注意：二值化會讓輸出變成黑白；想保留顏色並去除背景，請用「去背」分頁。"))
        self.note.pack(anchor="w", pady=(8, 0))
        self._layout()

    @property
    def op(self) -> str:
        return list(MORPH_OPS)[max(0, self.combo.current())]

    @property
    def use_otsu(self) -> bool:
        return self.target.get() == "binary" and self.otsu.get()

    def params(self, gray_method: str, otsu_t: float) -> MorphParams:
        return MorphParams(
            op=self.op, shape=self.shape.get(), ksize=int(round(self.ksize.value)),
            iterations=int(round(self.iters.value)), target=self.target.get(),
            threshold=otsu_t if self.use_otsu else self.thresh.value,
            invert=self.invert.get(), gray_method=gray_method)

    def show_otsu(self, t: float) -> None:
        self.otsu_label.configure(text=tr("Otsu 自動門檻 = {t:.0f}（由預覽影像計算）").format(t=t))

    def reset(self) -> None:
        self.combo.current(0)
        self.shape.set("rect")
        self.target.set("color")
        self.otsu.set(True)
        self.invert.set(False)
        for row in (self.ksize, self.iters, self.thresh):
            row.reset()
        self._layout()
        self._on_change()

    def _on_op(self, _event=None) -> None:
        self.combo.selection_clear()
        self._layout()
        self._on_change()

    def _on_se_change(self) -> None:
        self._draw_se()
        self._on_change()

    def _on_target(self) -> None:
        self._layout()
        self._on_change()

    def _layout(self) -> None:
        self.desc.configure(text=tr(MORPH_OPS[self.op][2]))
        self._draw_se()
        for widget in (self.otsu_cb, self.otsu_label, self.thresh.frame, self.invert_cb):
            widget.pack_forget()
        if self.target.get() != "binary":
            self.bin_frame.pack_forget()
            return
        self.bin_frame.pack(fill="x", pady=(6, 0), before=self.note)
        self.otsu_cb.pack(anchor="w")
        if self.otsu.get():
            self.otsu_label.pack(anchor="w", pady=(2, 6))
        else:
            self.thresh.frame.pack(fill="x", pady=(4, 4))
        self.invert_cb.pack(anchor="w")

    def _draw_se(self) -> None:
        """把結構元素畫成放大的方格圖（白＝1、黑＝0）。"""
        k = int(round(self.ksize.value))
        se = morph_kernel(self.shape.get(), k)
        cell = max(3, min(int(14 * self._ui_scale), int(105 * self._ui_scale) // k))
        img = np.where(np.kron(se, np.ones((cell, cell), np.uint8)) > 0, 235, 55).astype(np.uint8)
        img[::cell, :] = 120
        img[:, ::cell] = 120
        img = np.pad(img, ((0, 1), (0, 1)), constant_values=120)
        self._se_photo = ImageTk.PhotoImage(Image.fromarray(img))
        name = tr(MORPH_SHAPES[self.shape.get()][0])
        self.se_view.configure(image=self._se_photo,
                               text=tr("  {k}×{k} {name}結構元素\n  （白＝1，黑＝0）").format(k=k, name=name))


class BackgroundUI:
    """去背的控制區：啟用勾選、方法、Mask 整理與背景色。"""

    def __init__(self, master, enabled: tk.BooleanVar, on_change: Callable[[], None], wrap: int):
        self.enabled = enabled
        self._on_change = on_change
        ttk.Checkbutton(master, text=tr("啟用去背（輸出只保留主體）"), variable=enabled,
                        command=on_change).pack(anchor="w")

        box = ttk.LabelFrame(master, text=tr(" ⑤ 去背 "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        self.method = tk.StringVar(value="grabcut")
        for key, (name, _) in BACKGROUND_METHODS.items():
            ttk.Radiobutton(box, text=tr(name), value=key, variable=self.method,
                            command=self._on_method).pack(anchor="w")
        self.desc = ttk.Label(box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.desc.pack(anchor="w", pady=(4, 8))
        self.clean = SliderRow(box, SliderSpec("clean", "整理 Mask（去雜點、補縫隙）", 0, 5, 0.1, 1, "{:.1f}"),
                               on_change)
        self.min_region = SliderRow(box, SliderSpec("min_region", "忽略小區塊（小於最大主體的 %）",
                                                    0, 50, 1, 5, "{:.0f}"), on_change)
        self.fill_holes = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text=tr("填滿主體內部的孔洞"), variable=self.fill_holes,
                        command=on_change).pack(anchor="w")
        self.invert = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text=tr("反轉（主體與背景相反時勾選）"), variable=self.invert,
                        command=on_change).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(anchor="w", pady=(6, 0))
        ttk.Label(row, text=tr("背景色")).pack(side="left")
        self.fill = tk.StringVar(value="black")
        for key, (name, _) in BACKGROUND_FILLS.items():
            ttk.Radiobutton(row, text=tr(name), value=key, variable=self.fill,
                            command=on_change).pack(side="left", padx=(8, 0))
        self.stats = ttk.Label(box, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.stats.pack(anchor="w", pady=(6, 0))

        ttk.Label(master, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("勾選時，存檔會多輸出透明背景的_nobg.png。\n"
                          "想檢查去背範圍，可到「疊圖」分頁勾選疊圖。")
                  ).pack(anchor="w", pady=(10, 0))
        ttk.Button(master, text=tr("重設去背參數"), command=self.reset).pack(fill="x", pady=(8, 0))
        self._update_text()

    def params(self) -> BackgroundParams:
        return BackgroundParams(enabled=self.enabled.get(), method=self.method.get(), clean=self.clean.value,
                                min_region=self.min_region.value, fill_holes=self.fill_holes.get(),
                                invert=self.invert.get(), fill=BACKGROUND_FILLS[self.fill.get()][1])

    def show_stats(self, ratio: float, used: str) -> None:
        text = tr("主體佔畫面 {ratio:.0%}").format(ratio=ratio)
        if used != self.method.get():
            text += "\n" + tr("GrabCut 找不到明顯的主體，已自動改用 Otsu。")
        self.stats.configure(text=text)

    def reset(self) -> None:
        self.method.set("grabcut")
        self.fill_holes.set(True)
        self.invert.set(False)
        self.fill.set("black")
        self.clean.reset()
        self.min_region.reset()
        self._on_method()

    def _on_method(self) -> None:
        self._update_text()
        self._on_change()

    def _update_text(self) -> None:
        self.desc.configure(text=tr(BACKGROUND_METHODS[self.method.get()][1]))


class OverlayUI:
    """Mask 疊圖的控制區：啟用勾選、疊圖方式、顏色、透明度、輪廓粗細與 Mask 門檻。"""

    def __init__(self, master, enabled: tk.BooleanVar, on_toggle: Callable[[], None],
                 on_change: Callable[[], None], wrap: int):
        self._on_change = on_change
        self.color = OverlayParams().color

        ttk.Checkbutton(master, text=tr("啟用 Mask 疊圖（上排多顯示一格）"), variable=enabled,
                        command=on_toggle).pack(anchor="w")
        ttk.Label(master, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("Mask＝最終輸出影像中「灰階＞門檻」的像素，\n疊在原始 RGB 影像上。\n"
                          "啟用「去背」時，改用去背的 Mask。")
                  ).pack(anchor="w", pady=(6, 0))

        self.box = box = ttk.LabelFrame(master, text=tr(" 疊圖方式 "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        self.mode = tk.StringVar(value="fill")
        for key, name in OVERLAY_MODES.items():
            ttk.Radiobutton(box, text=tr(name), value=key, variable=self.mode,
                            command=self._on_mode).pack(anchor="w")
        self.color_row = ttk.Frame(box)
        ttk.Label(self.color_row, text=tr("顏色")).pack(side="left")
        self.swatch = tk.Label(self.color_row, width=4, relief="solid", borderwidth=1)
        self.swatch.pack(side="left", padx=(8, 6))
        ttk.Button(self.color_row, text=tr("選擇顏色…"), command=self._pick_color).pack(side="left")
        self.alpha = SliderRow(box, SliderSpec("alpha", "α  不透明度（0＝透明）", 0, 1, 0.05, 0.45, "{:.2f}"),
                               on_change)
        self.thick = SliderRow(box, SliderSpec("thickness", "輪廓線粗細（像素）", 1, 15, 1, 2, "{:.0f}"),
                               on_change)

        box2 = ttk.LabelFrame(master, text=tr(" Mask 判定 "), padding=8)
        box2.pack(fill="x", pady=(10, 0))
        self.thresh = SliderRow(box2, SliderSpec("threshold", "門檻（灰階＞門檻＝Mask）", 0, 254, 1, 127, "{:.0f}"),
                                on_change)
        self.invert = tk.BooleanVar(value=False)
        ttk.Checkbutton(box2, text=tr("反轉 Mask（改取暗的區域）"), variable=self.invert,
                        command=on_change).pack(anchor="w")
        self.stats = ttk.Label(box2, foreground=NOTE_FG)
        self.stats.pack(anchor="w", pady=(4, 0))
        self._update_swatch()
        self._layout()

    def params(self) -> OverlayParams:
        return OverlayParams(mode=self.mode.get(), color=self.color, alpha=self.alpha.value,
                             thickness=int(round(self.thick.value)), threshold=self.thresh.value,
                             invert=self.invert.get())

    def show_stats(self, ratio: float) -> None:
        self.stats.configure(text=tr("Mask 佔比：{ratio:.1%}（由預覽影像估計）").format(ratio=ratio))

    def reset(self) -> None:
        self.mode.set("fill")
        self.color = OverlayParams().color
        self.invert.set(False)
        for row in (self.alpha, self.thick, self.thresh):
            row.reset()
        self._update_swatch()
        self._layout()
        self._on_change()

    def _on_mode(self) -> None:
        self._layout()
        self._on_change()

    def _layout(self) -> None:
        """只顯示目前疊圖方式用得到的設定。"""
        mode = self.mode.get()
        for widget in (self.color_row, self.alpha.frame, self.thick.frame):
            widget.pack_forget()
        if mode != "cutout":
            self.color_row.pack(fill="x", pady=(8, 6))
        if mode in ("fill", "both"):
            self.alpha.frame.pack(fill="x", pady=(0, 8))
        if mode in ("contour", "both"):
            self.thick.frame.pack(fill="x", pady=(0, 8))

    def _pick_color(self) -> None:
        rgb, _ = colorchooser.askcolor(color=self._hex(), parent=self.swatch.winfo_toplevel(),
                                       title=tr("選擇疊圖顏色"))
        if rgb:
            self.color = tuple(int(round(c)) for c in rgb)
            self._update_swatch()
            self._on_change()

    def _hex(self) -> str:
        return "#%02x%02x%02x" % self.color

    def _update_swatch(self) -> None:
        self.swatch.configure(background=self._hex())


class ScrollableFrame(ttk.Frame):
    """可垂直捲動的容器：螢幕較矮時控制面板不會被截斷；內容放在 .inner。"""

    def __init__(self, master, **inner_kw):
        super().__init__(master)
        bg = ttk.Style().lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=bg)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.inner = ttk.Frame(self.canvas, **inner_kw)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner.bind("<Configure>", self._on_inner_resize)
        self.canvas.bind("<Configure>", self._on_canvas_resize)

    def contains(self, widget) -> bool:
        while widget is not None:
            if widget is self:
                return True
            widget = getattr(widget, "master", None)
        return False

    def scroll(self, units: int) -> None:
        if self.vbar.winfo_ismapped():
            self.canvas.yview_scroll(units, "units")

    def _on_inner_resize(self, _event=None) -> None:
        w, h = self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()
        self.canvas.configure(width=w, scrollregion=(0, 0, w, h))
        self._update_scrollbar()

    def _on_canvas_resize(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self._update_scrollbar()

    def _update_scrollbar(self) -> None:
        """內容放得下時隱藏捲軸。"""
        if self.inner.winfo_reqheight() > self.canvas.winfo_height() > 1:
            self.vbar.grid()
        else:
            self.vbar.grid_remove()
            self.canvas.yview_moveto(0)


class ImagePanel:
    """顯示影像的面板：等比例縮放置中、十字游標，以及可選的數值色帶圖例。"""

    _DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, master, title: str, legend=None, ui_scale: float = 1.0):
        self.frame = ttk.LabelFrame(master, text=title, padding=4)
        self.geom: tuple[int, int, int, int] | None = None  # 影像在畫布上的 (x0, y0, 寬, 高)
        self._photo = None
        self._gap, self._arm = 4 * ui_scale, 14 * ui_scale

        self._legend_fn = None
        if legend is not None:  # 先 pack 圖例（底部），視窗縮小時才不會被擠掉
            lo_text, hi_text, self._legend_fn = legend
            bar = ttk.Frame(self.frame)
            bar.pack(side="bottom", fill="x", pady=(4, 0))
            ttk.Label(bar, text=lo_text).pack(side="left")
            ttk.Label(bar, text=hi_text).pack(side="right")
            # width=1：避免 Canvas 預設寬度（約 10 公分）撐大面板，破壞版面比例
            self._legend = tk.Canvas(bar, width=1, height=int(10 * ui_scale),
                                     highlightthickness=0, bg=CANVAS_BG)
            self._legend.pack(side="left", fill="x", expand=True, padx=4)
            self._legend_item = self._legend.create_image(0, 0, anchor="nw")
            self._legend_photo = None
            self._legend.bind("<Configure>", lambda e: self.draw_legend())

        self.canvas = tk.Canvas(self.frame, width=1, height=1, bg=CANVAS_BG,
                                highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="top", fill="both", expand=True)
        self._image_item = self.canvas.create_image(0, 0, anchor="nw")
        self._text_item = self.canvas.create_text(0, 0, fill="#9aa0a6", justify="center")
        self._marks = []  # 十字游標：黑色粗線墊底 + 黃色細線，任何背景都看得清楚
        for color, width in (("#000000", 3), ("#ffe066", 1)):
            for dx, dy in self._DIRS:
                item = self.canvas.create_line(0, 0, 0, 0, fill=color, width=width, state="hidden")
                self._marks.append((item, dx, dy))
        self.canvas.bind("<Configure>", self._center_text, add="+")

    def show(self, arr: np.ndarray) -> None:
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 2 or ch < 2:
            return
        ih, iw = arr.shape[:2]
        scale = min(cw / iw, ch / ih)
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))
        im = Image.fromarray(arr)
        if (dw, dh) != (iw, ih):
            # 小圖放大 2 倍以上用最近鄰，可看清每個像素；其餘用雙線性
            im = im.resize((dw, dh), _RESAMPLE.NEAREST if scale >= 2 else _RESAMPLE.BILINEAR)
        self._photo = ImageTk.PhotoImage(im)
        x0, y0 = (cw - dw) // 2, (ch - dh) // 2
        self.canvas.coords(self._image_item, x0, y0)
        self.canvas.itemconfigure(self._image_item, image=self._photo)
        self.geom = (x0, y0, dw, dh)

    def set_placeholder(self, text: str | None) -> None:
        self.canvas.itemconfigure(self._text_item, text=text or "")

    def show_marker(self, u: float, v: float) -> None:
        """在相對位置 (u, v)（0~1）畫十字游標。"""
        if self.geom is None:
            return
        x0, y0, dw, dh = self.geom
        x, y = x0 + u * dw, y0 + v * dh
        g, a = self._gap, self._arm
        for item, dx, dy in self._marks:
            self.canvas.coords(item, x + dx * g, y + dy * g, x + dx * a, y + dy * a)
            self.canvas.itemconfigure(item, state="normal")

    def hide_marker(self) -> None:
        for item, _, _ in self._marks:
            self.canvas.itemconfigure(item, state="hidden")

    def draw_legend(self) -> None:
        if self._legend_fn is None:
            return
        w, h = self._legend.winfo_width(), self._legend.winfo_height()
        if w < 2 or h < 2:
            return
        self._legend_photo = ImageTk.PhotoImage(Image.fromarray(self._legend_fn(w, h)))
        self._legend.itemconfigure(self._legend_item, image=self._legend_photo)

    def _center_text(self, event) -> None:
        self.canvas.coords(self._text_item, event.width / 2, event.height / 2)


class HSVEditorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.full_rgb: np.ndarray | None = None   # 原始解析度影像
        self.path: Path | None = None
        self.preview_rgb: np.ndarray | None = None  # 依畫面大小縮小的預覽影像
        self.preview_hsv = None                     # 預覽影像的 (H, S, V)，只在載入／縮放時計算
        self.preview_size = (0, 0)
        self.preview_scale = 1.0                    # 預覽寬度 ÷ 原圖寬度
        self._is_gray = False
        self._hover: tuple[int, int] | None = None  # 滑鼠目前指向的原圖像素座標
        self._otsu_t = 128.0  # 最近一次由預覽影像算出的 Otsu 門檻（存檔與像素查詢沿用）
        self._preview_out: np.ndarray | None = None  # 最近一次的預覽輸出（啟用直方圖等化時的像素查詢用）
        self._help_win: tk.Toplevel | None = None
        self._orig_dirty = True
        self._render_job = None
        self._resize_job = None

        self.hue_mode = tk.StringVar(value="gray")
        self.gray_enabled = tk.BooleanVar(value=False)
        self.equalize_enabled = tk.BooleanVar(value=False)
        self.background_enabled = tk.BooleanVar(value=False)
        self._seg: np.ndarray | None = None           # 目前影像的 GrabCut 結果（每張影像只算一次）
        self._preview_mask: np.ndarray | None = None  # 最近一次預覽的去背 Mask，未去背時為 None
        self.compare_enabled = tk.BooleanVar(value=True)  # 整個流程的成果，預設就顯示
        self._compare_ratio = 0.5  # 改善前後對照的分隔線位置（0~1）
        self.overlay_enabled = tk.BooleanVar(value=False)
        self.hist_enabled = tk.BooleanVar(value=False)
        self.hist_source = tk.StringVar(value="output")
        self.hist_space = tk.StringVar(value="rgb")
        self.hist_log = tk.BooleanVar(value=False)
        self._hist_layout: list[dict] = []
        self.info_var = tk.StringVar(value=tr("尚未載入影像"))
        self.scale_note = tk.StringVar(value="")
        self.status_var = tk.StringVar(value=tr(STATUS_HINT))

        self._setup_window()
        self._build_controls()
        self._build_panels()
        self._build_statusbar()
        self._bind_shortcuts()

    # ------------------------------------------------------------------ 介面建構
    def _setup_window(self) -> None:
        root = self.root
        root.title(tr(APP_TITLE))
        self.ui_scale = root.winfo_fpixels("1i") / 96.0  # 高 DPI 螢幕時 > 1
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w = min(int(1500 * self.ui_scale), int(sw * 0.92))
        h = min(int(940 * self.ui_scale), int(sh * 0.88))
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        root.minsize(int(900 * self.ui_scale), int(600 * self.ui_scale))
        families = set(tkfont.families(root))
        if _lang == "zh" and "Microsoft JhengHei UI" in families:  # Windows 繁中介面字型
            for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
                tkfont.nametofont(name).configure(family="Microsoft JhengHei UI")
        if "Consolas" in families:
            self.mono_font = tkfont.Font(family="Consolas", size=10)
        else:
            self.mono_font = tkfont.nametofont("TkFixedFont")
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

    def _build_controls(self) -> None:
        wrap = int(280 * self.ui_scale)
        left = ttk.Frame(self.root)  # 上方是可捲動的控制面板，下方按鈕固定不動、隨時看得到
        left.grid(row=0, column=0, sticky="ns")
        left.rowconfigure(0, weight=1)
        self.side = ScrollableFrame(left, padding=(10, 10, 4, 6))
        self.side.grid(row=0, column=0, sticky="nsew")
        side = self.side.inner

        box = ttk.LabelFrame(side, text=tr(" 影像檔案 "), padding=8)
        box.pack(fill="x")
        ttk.Button(box, text=tr("開啟影像…（Ctrl+O）"), command=self.open_image).pack(fill="x")
        ttk.Button(box, text=tr("儲存結果…（Ctrl+S）"), command=self.save_result).pack(fill="x", pady=(6, 0))
        ttk.Label(box, textvariable=self.info_var, wraplength=wrap, foreground=NOTE_FG,
                  justify="left").pack(anchor="w", pady=(6, 0))

        ttk.Button(side, text=tr("一鍵自動改善（亮度＋對比＋去背）"), command=self.auto_improve).pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(side, text=tr("顯示改善前後對照（原始｜全部處理後）"), variable=self.compare_enabled,
                        command=self._on_optional_toggle).pack(anchor="w", pady=(8, 0))

        notebook = ttk.Notebook(side)
        notebook.pack(fill="x", pady=(10, 0))
        tab_hsv = ttk.Frame(notebook, padding=8)
        tab_equalize = ttk.Frame(notebook, padding=8)
        tab_filter = ttk.Frame(notebook, padding=8)
        tab_morph = ttk.Frame(notebook, padding=8)
        tab_background = ttk.Frame(notebook, padding=8)
        tab_gray = ttk.Frame(notebook, padding=8)
        tab_overlay = ttk.Frame(notebook, padding=8)
        tab_hist = ttk.Frame(notebook, padding=8)
        for tab, name in ((tab_hsv, "HSV"), (tab_equalize, tr("等化")), (tab_filter, tr("濾波")), (tab_morph, tr("形態學")),
                          (tab_background, tr("去背")), (tab_gray, tr("灰階")), (tab_overlay, tr("疊圖")), (tab_hist, tr("直方圖"))):
            notebook.add(tab, text=name)

        # ---- 分頁一：HSV 調整
        self.sliders = {s.key: SliderRow(tab_hsv, s, self.request_render) for s in SLIDER_SPECS}
        ttk.Button(tab_hsv, text=tr("重設 HSV 參數"), command=self.reset_hsv).pack(fill="x")

        box = ttk.LabelFrame(tab_hsv, text=tr(" H 通道顯示方式 "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        ttk.Radiobutton(box, text=tr("灰階：0°~360° 對應黑~白"), value="gray",
                        variable=self.hue_mode, command=self._on_hue_mode).pack(anchor="w")
        ttk.Radiobutton(box, text=tr("彩色：純色相（S = V = 1）"), value="color",
                        variable=self.hue_mode, command=self._on_hue_mode).pack(anchor="w", pady=(2, 0))

        box = ttk.LabelFrame(tab_hsv, text=tr(" 調整公式 "), padding=8)
        box.pack(fill="x", pady=(10, 0))
        ttk.Label(box, text=FORMULA_TEXT, font=self.mono_font, justify="left").pack(anchor="w")

        # ---- 分頁二：直方圖等化
        self.equalize_ui = EqualizeUI(tab_equalize, self.equalize_enabled, self._on_optional_toggle,
                                self.request_render, wrap)

        # ---- 分頁三：濾波／平滑化
        ttk.Label(tab_filter, text=tr(PIPELINE_TEXT), wraplength=wrap, justify="left").pack(anchor="w")
        self.filter_ui = FilterStageUI(tab_filter, tr(" ② 濾波 "), tuple(FILTER_METHODS),
                                       self.request_render, wrap)
        self.filter_ui.box.pack(fill="x", pady=(8, 0))
        self.smooth_ui = FilterStageUI(tab_filter, tr(" ④ 最後平滑化 "), SMOOTH_METHODS,
                                       self.request_render, wrap)
        self.smooth_ui.box.pack(fill="x", pady=(10, 0))
        ttk.Label(tab_filter, textvariable=self.scale_note, wraplength=wrap, foreground=NOTE_FG,
                  justify="left").pack(anchor="w", pady=(8, 0))
        ttk.Button(tab_filter, text=tr("重設濾波與平滑化"), command=self.reset_filters).pack(fill="x", pady=(8, 0))

        # ---- 分頁四：形態學運算
        ttk.Label(tab_morph, text=tr(PIPELINE_TEXT), wraplength=wrap, justify="left").pack(anchor="w")
        self.morph_ui = MorphStageUI(tab_morph, self.request_render, wrap, self.ui_scale)
        self.morph_ui.box.pack(fill="x", pady=(8, 0))
        self.morph_ui.tbox.pack(fill="x", pady=(10, 0))
        ttk.Label(tab_morph, textvariable=self.scale_note, wraplength=wrap, foreground=NOTE_FG,
                  justify="left").pack(anchor="w", pady=(8, 0))
        ttk.Button(tab_morph, text=tr("重設形態學"), command=self.morph_ui.reset).pack(fill="x", pady=(8, 0))

        # ---- 分頁五：去背
        self.background_ui = BackgroundUI(tab_background, self.background_enabled, self.request_render, wrap)

        # ---- 分頁六：轉灰階 Demo
        ttk.Checkbutton(tab_gray, text=tr("啟用轉灰階（下排多顯示一格灰階影像）"), variable=self.gray_enabled,
                        command=self._on_optional_toggle).pack(anchor="w")
        ttk.Label(tab_gray, text=tr("轉換公式")).pack(anchor="w", pady=(10, 2))
        self.gray_combo = ttk.Combobox(tab_gray, state="readonly",
                                       values=[tr(name) for name, _, _ in GRAY_METHODS.values()])
        self.gray_combo.current(0)
        self.gray_combo.pack(fill="x")
        self.gray_combo.bind("<<ComboboxSelected>>", self._on_gray_method)
        self.gray_formula = ttk.Label(tab_gray, font=self.mono_font, justify="left")
        self.gray_formula.pack(anchor="w", pady=(8, 2))
        self.gray_desc = ttk.Label(tab_gray, wraplength=wrap, foreground=NOTE_FG, justify="left")
        self.gray_desc.pack(anchor="w")
        ttk.Label(tab_gray, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("灰階影像由「輸出影像」轉換，HSV調整、濾波、平滑化都會影響結果。\n"
                          "勾選時，存檔會多輸出一個 _gray 灰階檔。\n"
                          "小實驗：轉動色相ΔH，比較「平均值」與「加權平均」的灰階變化。")
                  ).pack(anchor="w", pady=(10, 0))
        self._update_gray_text()

        # ---- 分頁七：Mask 疊圖 Demo
        self.overlay_ui = OverlayUI(tab_overlay, self.overlay_enabled, self._on_optional_toggle,
                                    self.request_render, wrap)
        ttk.Label(tab_overlay, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("勾選時，存檔會多輸出 _mask（黑白遮罩）與 _overlay（疊圖）兩個檔案。")
                  ).pack(anchor="w", pady=(10, 0))
        ttk.Button(tab_overlay, text=tr("重設疊圖設定"), command=self.overlay_ui.reset).pack(fill="x", pady=(8, 0))

        # ---- 分頁八：直方圖 Demo
        ttk.Checkbutton(tab_hist, text=tr("啟用直方圖 Demo（上排多顯示一格）"), variable=self.hist_enabled,
                        command=self._on_optional_toggle).pack(anchor="w")
        for title, var, options in ((tr(" 資料來源 "), self.hist_source, HIST_SOURCES),
                                    (tr(" 色彩空間 "), self.hist_space, HIST_SPACES)):
            box = ttk.LabelFrame(tab_hist, text=title, padding=8)
            box.pack(fill="x", pady=(10, 0))
            for key, name in options.items():
                ttk.Radiobutton(box, text=tr(name), value=key, variable=var,
                                command=self.request_render).pack(anchor="w")
        ttk.Checkbutton(tab_hist, text=tr("縱軸用對數刻度（看清楚數量很少的數值）"), variable=self.hist_log,
                        command=self.request_render).pack(anchor="w", pady=(10, 0))
        ttk.Label(tab_hist, wraplength=wrap, foreground=NOTE_FG, justify="left",
                  text=tr("直方圖：橫軸是數值、縱軸是該數值的像素數。\n"
                          "滑鼠移到直方圖上，狀態列會顯示該數值的像素數與比例。\n"
                          "小實驗：調整明度倍率 c，看 V 直方圖左右伸縮；分布擠在一起代表對比低。\n"
                          "直方圖由預覽影像計算；存檔時以原始解析度另存 _hist 圖。")
                  ).pack(anchor="w", pady=(10, 0))

        bar = ttk.Frame(left, padding=(10, 6, 4, 8))
        bar.grid(row=1, column=0, sticky="ew")
        bar.columnconfigure((0, 1), weight=1, uniform="btn")
        ttk.Button(bar, text=tr("使用說明（F1）"), command=self.show_help).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(bar, text=tr("全部重設（Ctrl+R）"), command=self.reset_all).grid(row=0, column=1, sticky="ew", padx=(3, 0))

    def _build_panels(self) -> None:
        view = ttk.Frame(self.root, padding=(4, 6, 10, 2))
        view.grid(row=0, column=1, sticky="nsew")
        view.columnconfigure(0, weight=1)
        # 上排 2 格、下排 3 格各用一個子框架；不用 columnspan，
        # 因為 Tk grid 的 uniform 遇到跨欄元件時無法保證等寬
        rows = []
        for r, n in enumerate((2, 3)):
            view.rowconfigure(r, weight=1, uniform="row")
            frame = ttk.Frame(view)
            frame.grid(row=r, column=0, sticky="nsew")
            frame.rowconfigure(0, weight=1)
            for c in range(n):
                frame.columnconfigure(c, weight=1, uniform=f"row{r}")
            rows.append(frame)

        k = self.ui_scale
        top, bottom = rows
        self._top_row, self._bottom_row = top, bottom
        gray_legend = ("0", "1", gray_ramp)
        self.panels = {
            "orig": ImagePanel(top, tr(" 原始 RGB 影像 "), ui_scale=k),
            "result": ImagePanel(top, tr(" 輸出影像（全部處理後） "), ui_scale=k),
            "compare": ImagePanel(top, tr(" 改善前後 Demo（拖曳分隔線） "), ui_scale=k),
            "overlay": ImagePanel(top, tr(" Mask 疊圖 Demo（原始＋Mask） "), ui_scale=k),
            "hist": ImagePanel(top, tr(" 直方圖 Demo "), ui_scale=k),
            "h": ImagePanel(bottom, tr(" H 色相 Hue "), ("0°", "360°", self._hue_legend), ui_scale=k),
            "s": ImagePanel(bottom, tr(" S 飽和度 Saturation "), gray_legend, ui_scale=k),
            "v": ImagePanel(bottom, tr(" V 明度 Value "), gray_legend, ui_scale=k),
            "gray": ImagePanel(bottom, tr(" 轉灰階 Demo "), ("0", "255", gray_ramp), ui_scale=k),
            "equalize": ImagePanel(bottom, "", ui_scale=k),  # 標題依方法更新
        }
        layout = {"orig": 0, "result": 1, "compare": 2, "overlay": 3, "hist": 4, "h": 0, "s": 1, "v": 2, "gray": 3,
                  "equalize": 4}
        for key, col in layout.items():
            panel = self.panels[key]
            panel.frame.grid(row=0, column=col, sticky="nsew", padx=4, pady=4)
            panel.canvas.bind("<Configure>", self._on_canvas_resize, add="+")
        # 影像面板共用十字游標與像素查詢；直方圖面板另有讀值方式
        self._image_panels = [p for key, p in self.panels.items() if key != "hist"]
        for panel in self._image_panels:
            panel.canvas.bind("<Motion>", lambda e, p=panel: self._on_motion(p, e))
            panel.canvas.bind("<Leave>", self._on_leave)
        compare_canvas = self.panels["compare"].canvas
        compare_canvas.configure(cursor="sb_h_double_arrow")
        for seq in ("<Button-1>", "<B1-Motion>"):
            compare_canvas.bind(seq, self._on_compare_drag)
        hist_canvas = self.panels["hist"].canvas
        self._hist_cursor = hist_canvas.create_line(0, 0, 0, 0, fill="#ffe066", state="hidden")
        hist_canvas.bind("<Motion>", self._on_hist_motion)
        hist_canvas.bind("<Leave>", self._on_hist_leave)
        self.panels["orig"].set_placeholder(tr("按左側「開啟影像…」或 Ctrl+O 載入影像"))
        self._apply_optional_panels()

    def _build_statusbar(self) -> None:
        ttk.Separator(self.root).grid(row=1, column=0, columnspan=2, sticky="ew")
        bar = ttk.Frame(self.root, padding=(12, 4, 12, 6))
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Label(bar, textvariable=self.status_var, font=self.mono_font, justify="left").pack(anchor="w")

    def _bind_shortcuts(self) -> None:
        for seq, fn in (("<Control-o>", self.open_image), ("<Control-O>", self.open_image),
                        ("<Control-s>", self.save_result), ("<Control-S>", self.save_result),
                        ("<Control-r>", self.reset_all), ("<Control-R>", self.reset_all),
                        ("<F1>", self.show_help)):
            self.root.bind_all(seq, lambda e, fn=fn: fn())
        # 滾輪在控制面板上捲動面板；在滑桿上時由滑桿自行處理（其綁定會回傳 "break"）
        self.root.bind_all("<MouseWheel>", self._on_wheel_anywhere)

    def _on_wheel_anywhere(self, event) -> None:
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)  # 游標下方的元件
        except (KeyError, tk.TclError):  # 游標在下拉選單等特殊視窗上
            return
        if widget is not None and not isinstance(widget, ttk.Combobox) and self.side.contains(widget):
            self.side.scroll(-3 if event.delta > 0 else 3)

    # ------------------------------------------------------------------ 檔案
    def open_image(self, path: str | None = None) -> None:
        if path is None:
            path = filedialog.askopenfilename(
                parent=self.root, title=tr("選擇 RGB 影像"),
                filetypes=[(tr("影像檔"), "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.gif"),
                           (tr("所有檔案"), "*.*")])
            if not path:
                return
        try:
            rgb = load_rgb_image(path)
        except Exception as exc:  # noqa: BLE001 - 任何讀檔錯誤都回報給使用者
            messagebox.showerror(tr("無法開啟影像"), f"{path}\n\n{exc}", parent=self.root)
            return
        self.full_rgb, self.path = rgb, Path(path)
        self._hover = None
        self._preview_out = self._seg = None
        self._is_gray = bool(np.array_equal(rgb[..., 0], rgb[..., 1])
                             and np.array_equal(rgb[..., 1], rgb[..., 2]))
        self.root.title(f"{self.path.name} - {tr(APP_TITLE)}")
        self.panels["orig"].set_placeholder(None)
        self._rebuild_preview(force=True)
        self.request_render()

    def save_result(self) -> None:
        if self.full_rgb is None:
            messagebox.showinfo(tr(APP_TITLE), tr("請先開啟一張影像。"), parent=self.root)
            return
        target = filedialog.asksaveasfilename(
            parent=self.root, title=tr("儲存輸出結果（另會輸出 _H、_S、_V 通道影像）"),
            initialfile=f"{self.path.stem}_hsv.png", defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("BMP", "*.bmp"), ("TIFF", "*.tif *.tiff")])
        if not target:
            return
        out = Path(target)
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            p = self.pipeline()
            enhanced = apply_equalize(process_front(self.full_rgb, p), p.equalize)
            subject = None  # 去背 Mask
            if p.background.enabled:
                subject, _ = background_mask(self.full_rgb, apply_filter(enhanced, p.filt), p.background,
                                             self._segmentation(p.background))
            rgb, h_img, s_img, v_img = process_back(enhanced, p, self.hue_mode.get(), mask=subject)
            files = {out: rgb}
            for tag, img in (("H", h_img), ("S", s_img), ("V", v_img)):
                files[out.with_name(f"{out.stem}_{tag}{out.suffix}")] = img
            if subject is not None:  # JPEG 不支援透明，所以固定存成 PNG
                files[out.with_name(f"{out.stem}_nobg.png")] = np.dstack([rgb, subject])
            if self.compare_enabled.get():
                files[out.with_name(f"{out.stem}_compare{out.suffix}")] = split_compare(
                    self.full_rgb, rgb, self._compare_ratio)
            if p.equalize.enabled:
                files[out.with_name(f"{out.stem}_{p.equalize.method}{out.suffix}")] = enhanced
            if self.gray_enabled.get():
                files[out.with_name(f"{out.stem}_gray{out.suffix}")] = to_gray(rgb, self.gray_method)
            if self.overlay_enabled.get():
                op = self.overlay_ui.params()
                mask = make_mask(rgb, op.threshold, op.invert) if subject is None else subject
                files[out.with_name(f"{out.stem}_mask{out.suffix}")] = mask
                files[out.with_name(f"{out.stem}_overlay{out.suffix}")] = overlay_mask(self.full_rgb, mask, op)
            if self.hist_enabled.get():
                main, compare = self._histograms(rgb, self.full_rgb, subject)
                hist_img, _ = draw_histograms(main, (1000, 330 * len(main)), compare,
                                              self.hist_log.get(), scale=2.0)
                files[out.with_name(f"{out.stem}_hist{out.suffix}")] = hist_img
            for fp, img in files.items():
                save_image(img, fp)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(tr("儲存失敗"), str(exc), parent=self.root)
            return
        finally:
            self.root.configure(cursor="")
        messagebox.showinfo(tr("儲存完成"), tr("已輸出：\n") + "\n".join(str(fp) for fp in files),
                            parent=self.root)

    # ------------------------------------------------------------------ 參數與繪製
    def pipeline(self) -> Pipeline:
        hsv = HSVParams(**{key: row.value for key, row in self.sliders.items()})
        return Pipeline(hsv=hsv, filt=self.filter_ui.params(), smooth=self.smooth_ui.params(),
                        morph=self.morph_ui.params(self.gray_method, self._otsu_t),
                        equalize=self.equalize_ui.params(), background=self.background_ui.params())

    def _segmentation(self, bp: BackgroundParams) -> np.ndarray | None:
        """目前影像的 GrabCut 結果；由原圖計算，與其他參數無關，所以每張影像只算一次。"""
        if bp.method != "grabcut":
            return None
        if self._seg is None:
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            try:
                self._seg = grabcut_segment(self.full_rgb)
            finally:
                self.root.configure(cursor="")
        return self._seg

    def auto_improve(self) -> None:
        """一鍵自動改善：依影像內容設定亮度、對比、去雜訊與去背的參數，之後仍可手動微調。"""
        if self.full_rgb is None:
            messagebox.showinfo(tr(APP_TITLE), tr("請先開啟一張影像。"), parent=self.root)
            return
        p = recommend_pipeline(self.preview_rgb, self._segmentation(BackgroundParams()))
        self.reset_hsv()
        self.smooth_ui.reset()
        self.morph_ui.reset()
        self.sliders["val_gamma"].set(p.hsv.val_gamma)
        self.filter_ui.load(p.filt)
        self.equalize_ui.load(p.equalize)
        self.background_enabled.set(p.background.enabled)
        self.background_ui.reset()
        self._on_optional_toggle()
        if p.background.enabled:
            text = tr("已自動改善：Gamma {gamma:.2f}（亮度）、CLAHE {clip:.1f}（對比）、雙邊濾波（去雜訊）、去背。\n"
                      "可到各分頁微調；按「全部重設」可回到原圖。")
        else:
            text = tr("已自動改善：Gamma {gamma:.2f}（亮度）、CLAHE {clip:.1f}（對比）、雙邊濾波（去雜訊）。\n"
                      "找不到明顯的主體，所以沒有去背；需要時可到「去背」分頁改用 Otsu。")
        self.status_var.set(text.format(gamma=p.hsv.val_gamma, clip=p.equalize.clip_limit))

    def reset_hsv(self) -> None:
        for row in self.sliders.values():
            row.reset()

    def reset_filters(self) -> None:
        self.filter_ui.reset()
        self.smooth_ui.reset()

    def reset_all(self) -> None:
        self.reset_hsv()
        self.reset_filters()
        self.morph_ui.reset()
        self.overlay_ui.reset()
        self._compare_ratio = 0.5
        self.equalize_ui.method.set("clahe")
        self.equalize_ui.reset()
        if self.equalize_enabled.get():  # 直方圖等化會改變輸出影像，全部重設時要一併關閉
            self.equalize_enabled.set(False)
            self._on_optional_toggle()
        self.background_enabled.set(False)
        self.background_ui.reset()

    def request_render(self) -> None:
        """合併短時間內的多次更新請求（例如拖曳滑桿），閒置時才重新繪製一次。"""
        if self._render_job is None:
            self._render_job = self.root.after_idle(self._render)

    def _render(self) -> None:
        self._render_job = None
        if self.preview_hsv is None:
            return
        p = self.pipeline().scaled(self.preview_scale)
        front = pipeline_front(*self.preview_hsv, p)
        region = statistics_region(front, p.equalize)
        equalized = apply_equalize(front, p.equalize, region=region)
        if p.equalize.enabled:
            self.panels["equalize"].frame.configure(text=self.equalize_ui.panel_title)
            self.panels["equalize"].show(split_compare(front, equalized, self.equalize_ui.split.value / 100))
            self.equalize_ui.show_stats(front, equalized, region)
        filtered = apply_filter(equalized, p.filt)
        if self.morph_ui.use_otsu:
            # Otsu 門檻由「形態學之前」的預覽影像計算一次，存檔與像素查詢都沿用同一個值，
            # 避免分塊或局部計算時各自算出不同門檻
            self._otsu_t = otsu_threshold(to_gray(filtered, p.morph.gray_method))
            self.morph_ui.show_otsu(self._otsu_t)
            p = replace(p, morph=replace(p.morph, threshold=self._otsu_t))
        out = pipeline_tail(filtered, p)
        self._preview_mask = None
        if p.background.enabled:
            self._preview_mask, used = background_mask(self.preview_rgb, filtered, p.background,
                                                       self._segmentation(p.background))
            out = fill_background(out, self._preview_mask, p.background.fill)
            self.background_ui.show_stats(cv2.countNonZero(self._preview_mask) / self._preview_mask.size, used)
        self._preview_out = out
        h_img, s_img, v_img = channel_images(out, self.hue_mode.get())
        if self._orig_dirty:
            self.panels["orig"].show(self.preview_rgb)
            self._orig_dirty = False
        self.panels["result"].show(out)
        if self.compare_enabled.get():
            self._draw_compare()
        if self.gray_enabled.get():
            self.panels["gray"].show(to_gray(out, self.gray_method))
        if self.overlay_enabled.get():
            op = self.overlay_ui.params()
            mask = make_mask(out, op.threshold, op.invert) if self._preview_mask is None else self._preview_mask
            self.panels["overlay"].show(overlay_mask(self.preview_rgb, mask, op, self.preview_scale))
            self.overlay_ui.show_stats(cv2.countNonZero(mask) / mask.size)
        if self.hist_enabled.get():
            self._draw_histogram(out)
        self.panels["h"].show(h_img)
        self.panels["s"].show(s_img)
        self.panels["v"].show(v_img)
        if self._hover is not None:  # 參數改變時（例如用方向鍵），狀態列數值同步更新
            self.status_var.set(self._pixel_report(*self._hover))

    def _rebuild_preview(self, force: bool = False) -> None:
        """依目前面板大小產生預覽影像並預先算好 HSV，讓拖曳滑桿時只需做後續運算。"""
        if self.full_rgb is None:
            return
        tw = max(p.canvas.winfo_width() for p in self._image_panels)
        th = max(p.canvas.winfo_height() for p in self._image_panels)
        if tw < 50 or th < 50:  # 視窗尚未完成配置
            tw, th = 800, 600
        rows, cols = self.full_rgb.shape[:2]
        scale = min(1.0, tw / cols, th / rows)
        size = (max(1, round(cols * scale)), max(1, round(rows * scale)))
        if size == self.preview_size and not force:
            return
        if size == (cols, rows):
            small = self.full_rgb
        else:
            small = cv2.resize(self.full_rgb, size, interpolation=cv2.INTER_AREA)
        self.preview_rgb, self.preview_hsv, self.preview_size = small, rgb_to_hsv(small), size
        self.preview_scale = size[0] / cols
        self._orig_dirty = True
        self._update_info()

    def _update_info(self) -> None:
        rows, cols = self.full_rgb.shape[:2]
        pw, ph = self.preview_size
        lines = [self.path.name,
                 tr("原始尺寸：{cols} × {rows} px").format(cols=cols, rows=rows),
                 tr("預覽尺寸：{pw} × {ph} px（儲存時用原始尺寸）").format(pw=pw, ph=ph)]
        if self._is_gray:
            lines.append(tr("※ 這是灰階影像：S 全為 0，H 沒有意義。"))
        self.info_var.set("\n".join(lines))
        if self.preview_scale < 1.0:
            self.scale_note.set(
                tr("預覽縮放{scale:.0%}：預覽時k、σ會等比例縮小，以模擬原圖濾波後"
                   "再縮小的效果；存檔時以原始解析度與設定值計算。").format(scale=self.preview_scale))
        else:
            self.scale_note.set(tr("預覽為原始解析度（100%），所見即所得。"))

    # ------------------------------------------------------------------ 轉灰階 Demo
    @property
    def gray_method(self) -> str:
        return list(GRAY_METHODS)[max(0, self.gray_combo.current())]

    def _on_optional_toggle(self) -> None:
        self._apply_optional_panels()
        self.request_render()

    def _on_gray_method(self, _event=None) -> None:
        self.gray_combo.selection_clear()
        self._update_gray_text()
        self.request_render()  # 形態學的灰階／二值化也使用此公式

    def _update_gray_text(self) -> None:
        _, formula, desc = GRAY_METHODS[self.gray_method]
        self.gray_formula.configure(text=formula)
        self.gray_desc.configure(text=tr(desc))

    def _apply_optional_panels(self) -> None:
        """依勾選狀態顯示／隱藏 Demo 面板：改善前後對照、Mask 疊圖、直方圖在上排，轉灰階、直方圖等化在下排。"""
        for key, enabled, row, col, group in (
                ("compare", self.compare_enabled, self._top_row, 2, "row0"),
                ("overlay", self.overlay_enabled, self._top_row, 3, "row0"),
                ("hist", self.hist_enabled, self._top_row, 4, "row0"),
                ("gray", self.gray_enabled, self._bottom_row, 3, "row1"),
                ("equalize", self.equalize_enabled, self._bottom_row, 4, "row1")):
            panel = self.panels[key]
            if enabled.get():
                row.columnconfigure(col, weight=1, uniform=group)
                panel.frame.grid()
            else:
                panel.frame.grid_remove()
                panel.hide_marker()
                row.columnconfigure(col, weight=0, uniform="")
        self._on_canvas_resize()

    def _on_hue_mode(self) -> None:
        self.panels["h"].draw_legend()
        self.request_render()

    def _hue_legend(self, w: int, h: int) -> np.ndarray:
        return hue_ramp(w, h) if self.hue_mode.get() == "color" else gray_ramp(w, h)

    def _on_canvas_resize(self, _event=None) -> None:
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(60, self._apply_resize)

    def _apply_resize(self) -> None:
        self._resize_job = None
        self._rebuild_preview()
        self._orig_dirty = True
        self.request_render()

    # ------------------------------------------------------------------ 像素檢視
    def _on_motion(self, panel: ImagePanel, event) -> None:
        if self._preview_out is None or panel.geom is None:
            return
        x0, y0, dw, dh = panel.geom
        u, v = (event.x - x0) / dw, (event.y - y0) / dh
        if not (0.0 <= u < 1.0 and 0.0 <= v < 1.0):
            self._on_leave()
            return
        rows, cols = self.full_rgb.shape[:2]
        ix, iy = min(int(u * cols), cols - 1), min(int(v * rows), rows - 1)
        for p in self._image_panels:
            p.show_marker((ix + 0.5) / cols, (iy + 0.5) / rows)
        self._hover = (ix, iy)
        self.status_var.set(self._pixel_report(ix, iy))

    def _on_leave(self, _event=None) -> None:
        self._hover = None
        for p in self._image_panels:
            p.hide_marker()
        self.status_var.set(tr(STATUS_HINT))

    # ------------------------------------------------------------------ 改善前後對照 Demo
    def _draw_compare(self) -> None:
        """左側原始影像、右側套用全部步驟後的輸出影像。"""
        out = self._preview_out
        if out is not None and out.shape == self.preview_rgb.shape:
            self.panels["compare"].show(split_compare(self.preview_rgb, out, self._compare_ratio))

    def _on_compare_drag(self, event) -> None:
        geom = self.panels["compare"].geom
        if geom is None:
            return
        self._compare_ratio = min(1.0, max(0.0, (event.x - geom[0]) / geom[2]))
        self._draw_compare()  # 只需重畫這一格，不必重新計算整個流程

    # ------------------------------------------------------------------ 直方圖 Demo
    def _histograms(self, output: np.ndarray, original: np.ndarray, mask: np.ndarray | None = None):
        """依目前設定計算 (主要直方圖, 比較用直方圖或 None)；mask：去背的 Mask，有的話只統計主體。"""
        space, source, method = self.hist_space.get(), self.hist_source.get(), self.gray_method
        if source == "orig":
            return compute_histograms(original, space, method), None
        main = compute_histograms(output, space, method, mask)
        return main, compute_histograms(original, space, method, mask) if source == "compare" else None

    def _draw_histogram(self, out: np.ndarray) -> None:
        panel = self.panels["hist"]
        w, h = panel.canvas.winfo_width(), panel.canvas.winfo_height()
        if w < 60 or h < 60:
            return
        main, compare = self._histograms(out, self.preview_rgb, self._preview_mask)
        img, self._hist_layout = draw_histograms(main, (w, h), compare, self.hist_log.get(), self.ui_scale)
        panel.show(img)

    def _on_hist_motion(self, event) -> None:
        panel = self.panels["hist"]
        if panel.geom is None:
            return
        gx, gy = panel.geom[:2]
        x, y = event.x - gx, event.y - gy
        for sub in self._hist_layout:
            x0, y0, x1, y1 = sub["rect"]
            if sub["band"][0] <= y < sub["band"][1] and x0 <= x <= x1:
                counts = sub["counts"]
                b = min(len(counts) - 1, max(0, int((x - x0) / (x1 - x0) * len(counts))))
                total = float(counts.sum()) or 1.0
                text = tr("直方圖 {name}：數值 {value}　像素數 {count:,}（{ratio:.2%}）").format(
                    name=sub["name"], value=hist_bin_label(sub["kind"], b),
                    count=int(counts[b]), ratio=counts[b] / total)
                if sub["compare"] is not None:
                    c = sub["compare"]
                    text += tr("　｜ 原始 {count:,}（{ratio:.2%}）").format(
                        count=int(c[b]), ratio=c[b] / (float(c.sum()) or 1.0))
                self.panels["hist"].canvas.coords(self._hist_cursor, gx + x, gy + y0, gx + x, gy + y1)
                self.panels["hist"].canvas.itemconfigure(self._hist_cursor, state="normal")
                self.status_var.set(text + tr("\n（直方圖由預覽影像計算）"))
                return
        self._on_hist_leave()

    def _on_hist_leave(self, _event=None) -> None:
        self.panels["hist"].canvas.itemconfigure(self._hist_cursor, state="hidden")
        self.status_var.set(tr(STATUS_HINT))

    def _pixel_report(self, ix: int, iy: int) -> str:
        """單一像素處理前後的數值。

        一般以原始解析度即時計算，與存檔結果一致；啟用直方圖等化或去背時需要整張影像才能計算，
        每次移動滑鼠都重算會太慢，所以改讀預覽輸出中對應位置的數值。
        """
        px = np.ascontiguousarray(self.full_rgb[iy:iy + 1, ix:ix + 1])
        p, note = self.pipeline(), ""
        if p.needs_whole_image:
            (rows, cols), (ph, pw) = self.full_rgb.shape[:2], self._preview_out.shape[:2]
            out = self._preview_out[iy * ph // rows, ix * pw // cols].reshape(1, 1, 3)
            if self.preview_scale < 1.0:
                note = tr("　（由預覽影像估計）")
        else:
            out = process_pixel(self.full_rgb, ix, iy, p).reshape(1, 1, 3)
        h, s, v = (float(c[0, 0]) for c in rgb_to_hsv(px))
        h2, s2, v2 = (float(c[0, 0]) for c in rgb_to_hsv(out))
        r, g, b = (int(c) for c in px[0, 0])
        r2, g2, b2 = (int(c) for c in out[0, 0])
        cv_h, cv_s, cv_v = (int(c) for c in cv2.cvtColor(px, cv2.COLOR_RGB2HSV)[0, 0])
        gray = ""
        if self.gray_enabled.get():
            gray = tr("　灰階 = {gray:3d}").format(gray=int(to_gray(out, self.gray_method)[0, 0]))
        if self.overlay_enabled.get():
            op = self.overlay_ui.params()
            if self._preview_mask is None:
                inside = make_mask(out, op.threshold, op.invert)[0, 0] > 0
            else:
                (rows, cols), (ph, pw) = self.full_rgb.shape[:2], self._preview_mask.shape
                inside = self._preview_mask[iy * ph // rows, ix * pw // cols] > 0
            gray += f"  Mask = {int(inside)}"
        return (
            tr("原始：RGB({r:3d}, {g:3d}, {b:3d})　HSV({h:5.1f}°, {s:.3f}, {v:.3f})　"
               "OpenCV 8-bit HSV({cv_h:3d}, {cv_s:3d}, {cv_v:3d})　像素座標 ({ix}, {iy})\n"
               ).format(r=r, g=g, b=b, h=h, s=s, v=v, cv_h=cv_h, cv_s=cv_s, cv_v=cv_v, ix=ix, iy=iy)
            + tr("輸出：RGB({r:3d}, {g:3d}, {b:3d})　HSV({h:5.1f}°, {s:.3f}, {v:.3f})"
                 ).format(r=r2, g=g2, b=b2, h=h2, s=s2, v=v2)
            + gray + note)

    def show_help(self) -> None:
        """以可捲動的視窗顯示說明（內容較長，訊息對話框會超出螢幕）。"""
        if self._help_win is not None and self._help_win.winfo_exists():
            self._help_win.lift()
            self._help_win.focus_set()
            return
        win = self._help_win = tk.Toplevel(self.root)
        win.title(tr("使用說明"))
        win.transient(self.root)
        w = min(int(820 * self.ui_scale), int(win.winfo_screenwidth() * 0.8))
        h = min(int(720 * self.ui_scale), int(win.winfo_screenheight() * 0.8))
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        win.rowconfigure(0, weight=1)
        win.columnconfigure(0, weight=1)
        text = tk.Text(win, wrap="word" if _lang == "en" else "char", font="TkDefaultFont",
                       relief="flat", padx=16, pady=12, spacing1=2, spacing3=2)
        bar = ttk.Scrollbar(win, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        text.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        title_font = tkfont.nametofont("TkDefaultFont").copy()
        title_font.configure(weight="bold")
        text.tag_configure("title", font=title_font, foreground="#1f5fa8")
        text.title_font = title_font  # 保留參考，避免字型物件被回收
        for line in (HELP_TEXT_EN if _lang == "en" else HELP_TEXT).split("\n"):
            text.insert("end", line + "\n", "title" if line.startswith(("【", "[")) else "")
        text.configure(state="disabled")
        ttk.Button(win, text=tr("關閉（Esc）"), command=win.destroy).grid(row=1, column=0, columnspan=2, pady=8)
        win.bind("<Escape>", lambda e: win.destroy())
        win.focus_set()


def _enable_high_dpi() -> None:
    """Windows 高 DPI 螢幕下避免介面與影像模糊。"""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - 舊版 Windows 沒有此 API，忽略即可
            pass


def _resource_path(name: str) -> Path:
    """資源檔路徑；打包成 exe（PyInstaller）後資源會解壓到 sys._MEIPASS。"""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name


def choose_language(root: tk.Tk) -> str | None:
    """啟動時詢問介面語言，回傳 "en" 或 "zh"；使用者直接關閉視窗時回傳 None。"""
    result = None

    def pick(code: str) -> None:
        nonlocal result
        result = code
        win.destroy()

    k = root.winfo_fpixels("1i") / 96.0
    win = tk.Toplevel(root)
    win.withdraw()  # 排版完成、移到螢幕中央後才顯示
    win.title(f"{EN[APP_TITLE]} / {APP_TITLE}")
    win.resizable(False, False)
    family = "Microsoft JhengHei UI" if "Microsoft JhengHei UI" in tkfont.families(root) else "TkDefaultFont"
    ttk.Style(win).configure("Language.TButton", font=(family, 13), padding=(int(12 * k), int(12 * k)))
    body = ttk.Frame(win, padding=int(28 * k))
    body.pack()
    ttk.Label(body, text="Choose your language\n請選擇介面語言", font=(family, 12),
              justify="center", anchor="center").pack(pady=(0, int(20 * k)))
    row = ttk.Frame(body)
    row.pack()
    buttons = []
    for code, name in (("en", "English"), ("zh", "繁體中文")):
        btn = ttk.Button(row, text=name, width=12, style="Language.TButton", command=lambda c=code: pick(c))
        btn.pack(side="left", padx=int(8 * k))
        btn.bind("<Return>", lambda e, c=code: pick(c))
        buttons.append(btn)
    # 左右方向鍵切換、Enter 確認、Esc 離開
    win.bind("<Left>", lambda e: buttons[0].focus_set())
    win.bind("<Right>", lambda e: buttons[1].focus_set())
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    x = (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2
    y = (win.winfo_screenheight() - win.winfo_reqheight()) // 3
    win.geometry(f"+{x}+{y}")
    win.deiconify()
    win.lift()
    win.focus_force()
    buttons[1].focus_set()
    root.wait_window(win)
    return result


def main() -> None:
    _enable_high_dpi()
    root = tk.Tk()
    root.withdraw()  # 選好語言後才顯示主視窗
    icon = _resource_path("app.ico")
    if icon.exists():
        try:
            root.iconbitmap(default=str(icon))
        except tk.TclError:
            pass

    def report_error(exc, val, tb) -> None:
        # exe 沒有主控台視窗，未處理的例外改用對話框顯示，避免使用者看不到錯誤
        messagebox.showerror(tr("程式發生錯誤"), "".join(traceback.format_exception(exc, val, tb)),
                             parent=root)

    root.report_callback_exception = report_error
    lang = choose_language(root)
    if lang is None:
        root.destroy()
        return
    set_language(lang)
    app = HSVEditorApp(root)
    root.deiconify()
    if len(sys.argv) > 1:
        root.after(200, lambda: app.open_image(sys.argv[1]))
    root.mainloop()


if __name__ == "__main__":
    main()
