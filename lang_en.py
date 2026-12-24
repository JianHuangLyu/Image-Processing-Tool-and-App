# -*- coding: utf-8 -*-
"""
英文介面翻譯表
==============

主程式 hsv_live_editor.py 的介面文字以繁體中文撰寫，選擇 English 時由 tr() 在這裡查表。

• EN 的鍵必須與主程式中的中文字串「完全相同」（包含空白、全形標點與換行）。
• 含 {名稱} 的是格式樣板，譯文必須保留相同的名稱。
• 找不到對應的鍵時會直接顯示中文原文。
"""

EN: dict[str, str] = {
    # ------------------------------------------------------------------ 共用
    "HSV 即時調整工具": "HSV Live Editor",
    "無": "None",
    "灰階": "Gray",
    "濾波": "Filter",
    "形態學": "Morph",
    "疊圖": "Overlay",
    "直方圖": "Hist",
    "等化": "Equalize",
    "去背": "Cutout",

    # ------------------------------------------------------------------ 濾波
    "均值濾波（Mean / Box）": "Mean (box) filter",
    "高斯濾波（Gaussian）": "Gaussian filter",
    "中值濾波（Median）": "Median filter",
    "雙邊濾波（Bilateral，保留邊緣）": "Bilateral filter (edge-preserving)",
    "銳化（Unsharp Masking）": "Sharpen (unsharp masking)",
    "不處理。": "No filtering.",
    "以k×k鄰域的平均值取代中心像素；簡單快速，但邊緣也會一起變模糊。":
        "Replaces each pixel with the mean of its k×k neighborhood. Simple and fast, but edges blur too.",
    "以高斯權重加權平均，越靠近中心權重越大；σ越大越模糊，效果比均值自然。":
        "Weighted average that favors pixels near the center. A larger σ blurs more; looks more natural than the mean.",
    "取k×k鄰域的中位數；去除椒鹽（脈衝）雜訊效果最好，且較能保留邊緣。":
        "Takes the median of the k×k neighborhood. Best for salt-and-pepper noise, and keeps edges fairly well.",
    "同時考慮空間距離（σs）與顏色差異（σc）的加權平均：平滑區域、保留邊緣，常用於磨皮；k很大時運算較慢。":
        "Weights by both distance (σs) and color difference (σc): smooths flat areas but keeps edges. Slow when k is large.",
    "輸出＝原圖＋強度×（原圖−高斯模糊）；強化細節與邊緣，σ決定強化的細節尺度。":
        "Output = image + amount × (image − Gaussian blur). Boosts detail and edges; σ sets the scale of the detail.",
    "k  核大小／鄰域直徑（奇數）": "k  Kernel size (odd)",
    "σ  高斯標準差": "σ  Gaussian std. deviation",
    "σc  色彩相似度": "σc  Color similarity",
    "σs  空間距離": "σs  Spatial distance",
    "銳化強度": "Sharpening amount",
    " ② 濾波 ": " ② Filter ",
    " ④ 最後平滑化 ": " ④ Final smoothing ",
    "重設濾波與平滑化": "Reset filter and smoothing",

    # ------------------------------------------------------------------ 直方圖等化
    "HSV 明度 V（色相、飽和度不變）": "HSV value V (hue and saturation kept)",
    "只增強V再與原本的H、S合併，顏色的種類與純度不變；最適合搭配本工具的HSV分析。":
        "Enhances V only, then recombines it with the original H and S, so colors keep their hue and purity. "
        "Best match for HSV analysis in this tool.",
    "Lab 亮度 L*（最接近人眼感受）": "Lab lightness L* (closest to human vision)",
    "在CIE Lab空間只增強L*，a*、b*不變；彩色照片的明暗變化看起來最自然。":
        "Enhances L* only in CIE Lab space and keeps a* and b*. Gives the most natural look for color photos.",
    "R、G、B 各通道分別（會偏色）": "R, G, B separately (shifts colors)",
    "三個通道各自等化，彼此比例會改變，所以顏色會跑掉；僅供對照，說明為何要先分離亮度。":
        "Equalizes each channel on its own, which changes their ratios and shifts the colors. "
        "For comparison only: it shows why brightness should be separated first.",
    "啟用直方圖等化（下排多顯示前後對照）": "Enable equalization (adds a panel)",
    " ① 直方圖等化 ": " ① Histogram equalization ",
    "HE 全域直方圖等化": "HE (global histogram equalization)",
    "用整張影像的累積直方圖當對照表，把亮度均勻拉開到0~255；不需要參數，但光線不均時易過度增強，並放大雜訊。":
        "Uses the cumulative histogram of the whole image as one lookup table and spreads brightness over 0–255. "
        "No settings needed, but it can overdo uneven lighting and amplify noise.",
    "CLAHE 限制對比度自適應等化": "CLAHE (contrast-limited adaptive)",
    "把影像切成小格，各格分別等化並限制放大倍率；適合光線不均的影像，雜訊也較不明顯。":
        "Splits the image into tiles, equalizes each one and limits the boost. Better for uneven lighting, with less noise.",
    "Clip Limit  對比限制（越大越強）": "Clip limit (higher = stronger)",
    "n  格數（切成 n×n 格）": "n  Tiles (n×n grid)",
    "作用通道": "Apply to",
    " 前後對照 Demo ": " Before/after demo ",
    "分隔線位置（%，左前右後）": "Divider position (%)",
    "等化也會放大雜訊，可用下一步②濾波去除。\n勾選時，存檔會多輸出_he或_clahe檔\n（等化剛做完、濾波之前的影像）。":
        "Equalization also amplifies noise; remove it with the next step, ② Filter.\n"
        "When enabled, saving also writes a _he or _clahe file (the image right after equalization, before filtering).",
    "重設等化參數": "Reset equalization settings",
    "（{ratio:.2f} 倍）": " ({ratio:.2f}×)",
    "局部對比：{a:.1f} → {b:.1f}{ratio}": "Local contrast: {a:.1f} → {b:.1f}{ratio}",
    "排除全白／全黑的背景（不列入統計）": "Ignore pure white/black background",
    "已排除極端背景：佔畫面 {ratio:.0%}": "Background ignored: {ratio:.0%} of the image",

    # ------------------------------------------------------------------ 形態學
    "不做形態學運算。": "No morphological operation.",
    "侵蝕 Erosion": "Erosion",
    "A⊖B：取結構元素範圍內的最小值；亮區縮小、去除小亮點，物體變細。":
        "A⊖B: minimum under the structuring element. Bright areas shrink, small bright dots vanish, objects get thinner.",
    "膨脹 Dilation": "Dilation",
    "A⊕B：取結構元素範圍內的最大值；亮區擴大、填補小暗洞，物體變粗。":
        "A⊕B: maximum under the structuring element. Bright areas grow, small dark holes fill, objects get thicker.",
    "斷開 Opening": "Opening",
    "A∘B＝(A⊖B)⊕B：先侵蝕再膨脹；去除比結構元素小的亮雜點、斷開細小連接，大物體形狀不變。":
        "A∘B = (A⊖B)⊕B: erosion, then dilation. Removes bright specks smaller than the structuring element and "
        "breaks thin links; large objects keep their shape.",
    "閉合 Closing": "Closing",
    "A•B＝(A⊕B)⊖B：先膨脹再侵蝕；填補物體內比結構元素小的暗洞與細縫、連接相近的物體。":
        "A•B = (A⊕B)⊖B: dilation, then erosion. Fills dark holes and gaps smaller than the structuring element and "
        "joins nearby objects.",
    "形態學梯度 Gradient": "Morphological gradient",
    "(A⊕B)−(A⊖B)：膨脹減侵蝕，得到物體的輪廓（邊緣）。":
        "(A⊕B)−(A⊖B): dilation minus erosion. Gives the outlines (edges) of objects.",
    "頂帽 Top-hat": "Top-hat",
    "A−(A∘B)：原圖減斷開，留下比結構元素小的亮細節；常用於校正不均勻照明。":
        "A−(A∘B): image minus opening. Keeps bright detail smaller than the structuring element; often used to "
        "correct uneven lighting.",
    "黑帽 Black-hat": "Black-hat",
    "(A•B)−A：閉合減原圖，留下比結構元素小的暗細節（暗點、暗紋）。":
        "(A•B)−A: closing minus image. Keeps dark detail smaller than the structuring element (dark spots and lines).",
    "矩形": "Rect",
    "橢圓": "Ellipse",
    "十字": "Cross",
    "彩色（RGB 各通道分別運算）": "Color (each RGB channel separately)",
    "二值化（黑白）": "Binary (black and white)",
    " ③ 形態學運算 ": " ③ Morphology ",
    "結構元素": "Shape",
    "k  結構元素大小（奇數）": "k  Structuring element size (odd)",
    "迭代次數": "Iterations",
    " 作用影像 ": " Apply to ",
    "自動門檻（Otsu 法）": "Automatic threshold (Otsu)",
    "二值化門檻": "Binary threshold",
    "反相（物體比背景暗時勾選）": "Invert (for dark objects)",
    "灰階與二值化使用「灰階」分頁選擇的公式。\n教科書經典範例請選「二值化」：閉合填補小洞、斷開去除小雜點。\n注意：二值化會讓輸出變成黑白；想保留顏色並去除背景，請用「去背」分頁。":
        "Gray and Binary use the formula chosen on the Gray tab.\n"
        "For the textbook examples, pick Binary: closing fills small holes, opening removes small specks.\n"
        "Note: Binary turns the output black and white. To keep colors and remove the background, use the Cutout tab.",
    "Otsu 自動門檻 = {t:.0f}（由預覽影像計算）": "Otsu threshold = {t:.0f} (from the preview)",
    "  {k}×{k} {name}結構元素\n  （白＝1，黑＝0）": "  {k}×{k} {name}\n  (white = 1, black = 0)",
    "重設形態學": "Reset morphology",

    # ------------------------------------------------------------------ 去背
    "GrabCut（自動找主體，適合照片）": "GrabCut (finds the subject; photos)",
    "假設畫面最外圈是背景，反覆估計主體與背景的顏色分布來切割；由原始影像計算，每張影像只需算一次（約1秒內）。":
        "Assumes the outer edge is background, then repeatedly models subject and background colors to separate them. "
        "Uses the original image and runs once per image (about a second).",
    "Otsu 二值化（快，適合單純背景）": "Otsu threshold (fast; plain backgrounds)",
    "由等化、濾波後的灰階自動決定門檻分成兩類，並把占畫面外圈較多的一類當成背景；背景是全白或全黑時，直接以背景的亮度為準。":
        "Splits the equalized and filtered gray image in two with an automatic threshold. "
        "The class that covers more of the outer edge is the background. "
        "If the background is pure white or black, its brightness is used directly.",
    "啟用去背（輸出只保留主體）": "Remove background (keep the subject)",
    " ⑤ 去背 ": " ⑤ Background removal ",
    "整理 Mask（去雜點、補縫隙）": "Clean up mask (specks and gaps)",
    "忽略小區塊（小於最大主體的 %）": "Ignore small regions (% of largest)",
    "填滿主體內部的孔洞": "Fill holes inside the subject",
    "反轉（主體與背景相反時勾選）": "Invert (if subject and background swap)",
    "背景色": "Background",
    "黑色": "Black",
    "白色": "White",
    "主體佔畫面 {ratio:.0%}": "Subject covers {ratio:.0%} of the image",
    "GrabCut 找不到明顯的主體，已自動改用 Otsu。": "GrabCut found no clear subject, so Otsu was used instead.",
    "勾選時，存檔會多輸出透明背景的_nobg.png。\n想檢查去背範圍，可到「疊圖」分頁勾選疊圖。":
        "When enabled, saving also writes _nobg.png with a transparent background.\n"
        "To check the cutout, turn on the overlay in the Overlay tab.",
    "重設去背參數": "Reset cutout settings",

    # ------------------------------------------------------------------ 灰階
    "加權平均 BT.601（OpenCV 預設）": "Weighted BT.601 (OpenCV default)",
    "依人眼對綠色最敏感、藍色最不敏感來加權；cv2.COLOR_RGB2GRAY就是這個公式。":
        "Weighted because the eye is most sensitive to green and least to blue. This is what cv2.COLOR_RGB2GRAY uses.",
    "加權平均 BT.709（HDTV／sRGB）": "Weighted BT.709 (HDTV / sRGB)",
    "高畫質電視與sRGB標準採用的權重，綠色比重比BT.601更高。":
        "Weights used by HDTV and sRGB; green counts for more than in BT.601.",
    "平均值": "Average",
    "最直覺但不符合人眼感知：純紅、純綠、純藍會變成一樣亮。":
        "Simple, but does not match human vision: pure red, green and blue all come out equally bright.",
    "HSV 明度 V": "HSV value V",
    "等同本工具的V通道；所有鮮豔的純色都會變成最亮的白。":
        "Same as the V channel in this tool; every vivid pure color becomes the brightest white.",
    "HSL 亮度 L": "HSL lightness L",
    "取最大值與最小值的平均；純色一律變成中間灰。":
        "Average of the maximum and minimum; every pure color becomes mid-gray.",
    "CIE L*（Lab 感知亮度）": "CIE L* (perceptual lightness)",
    "考慮人眼對亮度的非線性感知，明暗分布最接近肉眼所見。":
        "Accounts for the eye's nonlinear response to brightness, so it is closest to what you actually see.",
    "啟用轉灰階（下排多顯示一格灰階影像）": "Enable grayscale (adds a gray panel)",
    "轉換公式": "Conversion formula",
    "灰階影像由「輸出影像」轉換，HSV調整、濾波、平滑化都會影響結果。\n"
    "勾選時，存檔會多輸出一個 _gray 灰階檔。\n"
    "小實驗：轉動色相ΔH，比較「平均值」與「加權平均」的灰階變化。":
        "The gray image is made from the output image, so every processing step affects it.\n"
        "When enabled, saving also writes a _gray file.\n"
        "Try this: rotate the hue ΔH and compare how Average and Weighted change.",

    # ------------------------------------------------------------------ Mask 疊圖
    "半透明上色": "Translucent fill",
    "輪廓線": "Outline",
    "上色＋輪廓線": "Fill + outline",
    "只保留 Mask 區域（去背）": "Keep mask area only (cutout)",
    "啟用 Mask 疊圖（上排多顯示一格）": "Enable mask overlay (adds a panel)",
    "Mask＝最終輸出影像中「灰階＞門檻」的像素，\n疊在原始 RGB 影像上。\n啟用「去背」時，改用去背的 Mask。":
        "The mask is every pixel of the final output whose gray level is above the threshold, drawn over the original "
        "RGB image.\nWhen background removal is on, its mask is shown instead.",
    " 疊圖方式 ": " Overlay style ",
    "顏色": "Color",
    "選擇顏色…": "Choose color…",
    "選擇疊圖顏色": "Choose overlay color",
    "α  不透明度（0＝透明）": "α  Opacity (0 = transparent)",
    "輪廓線粗細（像素）": "Outline width (pixels)",
    " Mask 判定 ": " Mask rule ",
    "門檻（灰階＞門檻＝Mask）": "Threshold (gray > threshold)",
    "反轉 Mask（改取暗的區域）": "Invert mask (select dark areas)",
    "Mask 佔比：{ratio:.1%}（由預覽影像估計）": "Mask area: {ratio:.1%} (estimated from preview)",
    "勾選時，存檔會多輸出 _mask（黑白遮罩）與 _overlay（疊圖）兩個檔案。":
        "When enabled, saving also writes _mask (black-and-white mask) and _overlay files.",
    "重設疊圖設定": "Reset overlay settings",

    # ------------------------------------------------------------------ 直方圖
    "輸出影像": "Output image",
    "原始影像": "Original image",
    "比較：原始（藍灰填色）vs 輸出（彩色線）": "Compare: original (fill) vs output (line)",
    "RGB（R、G、B 各一張）": "RGB (one plot per channel)",
    "HSV（H、S、V 各一張）": "HSV (one plot per channel)",
    "灰階（使用「灰階」分頁的公式）": "Gray (formula from the Gray tab)",
    "啟用直方圖 Demo（上排多顯示一格）": "Enable histogram (adds a panel)",
    " 資料來源 ": " Source ",
    " 色彩空間 ": " Color space ",
    "縱軸用對數刻度（看清楚數量很少的數值）": "Log scale (shows rare values)",
    "直方圖：橫軸是數值、縱軸是該數值的像素數。\n"
    "滑鼠移到直方圖上，狀態列會顯示該數值的像素數與比例。\n"
    "小實驗：調整明度倍率 c，看 V 直方圖左右伸縮；分布擠在一起代表對比低。\n"
    "直方圖由預覽影像計算；存檔時以原始解析度另存 _hist 圖。":
        "Horizontal axis: value. Vertical axis: number of pixels with that value.\n"
        "Move the mouse over the plot to read the count and share in the status bar.\n"
        "Try this: change the value gain c and watch the V histogram stretch. A narrow histogram means low contrast.\n"
        "The plot uses the preview image; saving writes a full-resolution _hist file.",
    "{value:.3f}（第 {b} 階）": "{value:.3f} (level {b})",
    "直方圖 {name}：數值 {value}　像素數 {count:,}（{ratio:.2%}）":
        "Histogram {name}: value {value}   pixels {count:,} ({ratio:.2%})",
    "　｜ 原始 {count:,}（{ratio:.2%}）": "   | original {count:,} ({ratio:.2%})",
    "\n（直方圖由預覽影像計算）": "\n(computed from the preview image)",

    # ------------------------------------------------------------------ HSV 分頁
    "ΔH  色相位移（度）": "ΔH  Hue shift (degrees)",
    "a  飽和度倍率": "a  Saturation gain",
    "b  飽和度偏移": "b  Saturation offset",
    "c  明度倍率": "c  Value gain",
    "d  明度偏移": "d  Value offset",
    "γ  明度 Gamma（<1 變亮）": "γ  Value gamma (<1 brightens)",
    "重設 HSV 參數": "Reset HSV settings",
    " H 通道顯示方式 ": " H channel display ",
    "灰階：0°~360° 對應黑~白": "Gray: 0°–360° as black to white",
    "彩色：純色相（S = V = 1）": "Color: pure hue (S = V = 1)",
    " 調整公式 ": " Formulas ",
    "流程：HSV調整→①直方圖等化→②濾波→\n③形態學→④平滑化→⑤去背→輸出\n下排H、S、V面板顯示的是「輸出影像」的通道。":
        "Steps: HSV → ① Equalize → ② Filter →\n③ Morphology → ④ Smoothing →\n⑤ Cutout → Output\n"
        "The H, S and V panels show the channels of the output image.",

    # ------------------------------------------------------------------ 檔案與主視窗
    " 影像檔案 ": " Image file ",
    "開啟影像…（Ctrl+O）": "Open image… (Ctrl+O)",
    "儲存結果…（Ctrl+S）": "Save result… (Ctrl+S)",
    "一鍵自動改善（亮度＋對比＋去背）": "Auto improve (one click)",
    "已自動改善：Gamma {gamma:.2f}（亮度）、CLAHE {clip:.1f}（對比）、雙邊濾波（去雜訊）、去背。\n可到各分頁微調；按「全部重設」可回到原圖。":
        "Auto improve applied: gamma {gamma:.2f} (brightness), CLAHE {clip:.1f} (contrast), bilateral filter (noise), cutout.\n"
        "Fine-tune in each tab, or click Reset all to return to the original.",
    "已自動改善：Gamma {gamma:.2f}（亮度）、CLAHE {clip:.1f}（對比）、雙邊濾波（去雜訊）。\n找不到明顯的主體，所以沒有去背；需要時可到「去背」分頁改用 Otsu。":
        "Auto improve applied: gamma {gamma:.2f} (brightness), CLAHE {clip:.1f} (contrast), bilateral filter (noise).\n"
        "No clear subject was found, so the background was kept. To remove it, try Otsu in the Cutout tab.",
    "顯示改善前後對照（原始｜全部處理後）": "Show before/after of all steps",
    " 改善前後 Demo（拖曳分隔線） ": " Before | after (drag line) ",
    "尚未載入影像": "No image loaded",
    "使用說明（F1）": "Help (F1)",
    "全部重設（Ctrl+R）": "Reset all (Ctrl+R)",
    " 原始 RGB 影像 ": " Original RGB image ",
    " 輸出影像（全部處理後） ": " Output image (after all steps) ",
    " Mask 疊圖 Demo（原始＋Mask） ": " Mask overlay (original + mask) ",
    " 直方圖 Demo ": " Histogram ",
    " H 色相 Hue ": " H  Hue ",
    " S 飽和度 Saturation ": " S  Saturation ",
    " V 明度 Value ": " V  Value ",
    " 轉灰階 Demo ": " Grayscale ",
    " HE Demo（前｜後） ": " HE (before | after) ",
    " CLAHE Demo（前｜後） ": " CLAHE (before | after) ",
    "按左側「開啟影像…」或 Ctrl+O 載入影像": "Click “Open image…” or press Ctrl+O",
    "選擇 RGB 影像": "Choose an RGB image",
    "影像檔": "Image files",
    "所有檔案": "All files",
    "無法開啟影像": "Cannot open image",
    "請先開啟一張影像。": "Please open an image first.",
    "儲存輸出結果（另會輸出 _H、_S、_V 通道影像）": "Save result (also writes _H, _S and _V channel images)",
    "儲存失敗": "Save failed",
    "儲存完成": "Saved",
    "已輸出：\n": "Files written:\n",
    "原始尺寸：{cols} × {rows} px": "Original size: {cols} × {rows} px",
    "預覽尺寸：{pw} × {ph} px（儲存時用原始尺寸）": "Preview size: {pw} × {ph} px (saved at original size)",
    "※ 這是灰階影像：S 全為 0，H 沒有意義。": "Note: this is a grayscale image, so S is 0 and H has no meaning.",
    "預覽縮放{scale:.0%}：預覽時k、σ會等比例縮小，以模擬原圖濾波後再縮小的效果；存檔時以原始解析度與設定值計算。":
        "Preview at {scale:.0%}: k and σ are scaled down to match how the full-size result would look. "
        "Saving uses the original resolution and your exact settings.",
    "預覽為原始解析度（100%），所見即所得。": "Preview is at full resolution (100%): what you see is what you get.",
    "使用說明": "Help",
    "關閉（Esc）": "Close (Esc)",
    "程式發生錯誤": "Something went wrong",

    # ------------------------------------------------------------------ 狀態列
    "將滑鼠移到任一影像上，可查看該像素處理前後的 RGB／HSV 數值。\n"
    "提示：滑桿可用方向鍵或滑鼠滾輪微調（按住 Shift 為 10 倍），F1 開啟使用說明。":
        "Move the mouse over any image to see that pixel's RGB and HSV values before and after processing.\n"
        "Tip: fine-tune sliders with the arrow keys or mouse wheel (hold Shift for 10× steps). Press F1 for help.",
    "　（由預覽影像估計）": "  (estimated from preview)",
    "　灰階 = {gray:3d}": "  Gray = {gray:3d}",
    "原始：RGB({r:3d}, {g:3d}, {b:3d})　HSV({h:5.1f}°, {s:.3f}, {v:.3f})　"
    "OpenCV 8-bit HSV({cv_h:3d}, {cv_s:3d}, {cv_v:3d})　像素座標 ({ix}, {iy})\n":
        "Original: RGB({r:3d}, {g:3d}, {b:3d})  HSV({h:5.1f}°, {s:.3f}, {v:.3f})  "
        "OpenCV 8-bit HSV({cv_h:3d}, {cv_s:3d}, {cv_v:3d})  Pixel ({ix}, {iy})\n",
    "輸出：RGB({r:3d}, {g:3d}, {b:3d})　HSV({h:5.1f}°, {s:.3f}, {v:.3f})":
        "Output:   RGB({r:3d}, {g:3d}, {b:3d})  HSV({h:5.1f}°, {s:.3f}, {v:.3f})",
}


HELP_TEXT_EN = """[What is HSV?]
H (hue): the color's angle on the color wheel. 0° = red, 60° = yellow, 120° = green, 180° = cyan, 240° = blue, 300° = magenta.
S (saturation): how pure the color is. 0 = gray, 1 = most vivid.
V (value): the largest of R, G and B. 0 = black.

[Processing steps]
Original → HSV adjustment → ① Histogram equalization → ② Filter → ③ Morphology → ④ Final smoothing → ⑤ Background removal → Output.
Every step is off by default, so a newly opened image looks the same in the output. For a quick result, click Auto improve near the top left: it sets brightness (gamma), contrast (CLAHE), noise reduction (bilateral filter) and background removal to suit the image. The values appear in each tab, so you can fine-tune them. If no clear subject is found (a document, for example), the background is kept.
The H, S and V panels in the bottom row are split from the output image, so the effect of every step is visible in the channels too.

[Before/after of all steps]
The top row has a panel dedicated to the result of the whole process (turn it off with "Show before/after of all steps" near the top left): the original image on the left, and the result of applying every step in order on the right. Drag left or right on the image to move the divider and inspect the improvement anywhere.

[Histogram equalization: HE and CLAHE]
Turn it on in the Equalize tab to equalize the image and add a before/after panel to the bottom row. Equalization spreads out brightness values that are bunched together, so images that are too dark, too bright or hazy show more detail.
• HE (histogram equalization, global): uses the cumulative histogram (CDF) of the whole image as a lookup table: new brightness = (CDF − CDF min) ÷ (pixels − CDF min) × 255. It needs no settings and raises overall contrast the most. But there is only one table, so under uneven lighting the bright or dark areas lose detail, and noise in flat areas is amplified.
• CLAHE (Contrast Limited Adaptive Histogram Equalization): improves on these weaknesses of HE.
   Adaptive: splits the image into n×n tiles, equalizes each one, and blends them with bilinear interpolation so no tile borders appear.
   Contrast limited: first cuts off the part of the histogram above the clip limit and spreads it over all levels, which limits how much noise is amplified.
   A higher clip limit means stronger contrast but more visible noise; 2 to 4 is typical. More tiles n bring out finer detail; 8 is typical.
• For color images, process brightness only (V in HSV, or L* in Lab). Processing R, G and B separately shifts the colors; switch between them to compare.
Equalization also amplifies noise, so ② Filter comes next to remove it; with a noisy image, use a stronger filter. Equalization separates objects from the background, so it comes before morphology (binary segmentation).
• Ignore pure white/black background: an extreme background has far more pixels than the subject, so it would dominate the lookup table, push the subject darker or brighter, and amplify background noise. When this is checked, white or black areas connected to the image edge are found first and the table is built from the rest; uncheck it for the textbook method. A gradient background, such as shading on paper, is not excluded.
Try this: turn on the histogram, choose Compare, and switch between HE and CLAHE. HE stretches the histogram over the full 0–255 range; CLAHE is much gentler.

[Filters]
• Mean: average of the k×k neighborhood. Simple and fast, but edges blur too.
• Gaussian: weighted average. A larger σ blurs more; looks more natural than the mean.
• Median: middle value of the neighborhood. Best for salt-and-pepper noise, and keeps edges fairly well.
• Bilateral: weights by both distance (σs) and color difference (σc). Smooths flat areas but keeps edges.
• Sharpen (unsharp masking): image + amount × (image − Gaussian blur). Boosts detail.

[Morphology] (structuring element B slides over image A)
• Erosion A⊖B: takes the minimum; bright areas shrink.
• Dilation A⊕B: takes the maximum; bright areas grow.
• Opening = erosion, then dilation: removes small bright specks.
• Closing = dilation, then erosion: fills small dark holes and gaps.
• Gradient = dilation − erosion: outlines.
• Top-hat = image − opening: small bright detail.
• Black-hat = closing − image: small dark detail.
You can apply these to the color image (each RGB channel separately), the gray image, or a binary image. For the textbook examples choose Binary: closing fills small holes inside objects, opening removes small specks from the background. The binary threshold can be set automatically with Otsu's method (computed from the preview).

[⑤ Background removal]
Turn it on in the Cutout tab to keep only the subject in the output and fill the rest with black or white. Saving also writes _nobg.png with a transparent background.
• GrabCut: takes the outer edge of the image as background, then repeatedly models the subject and background colors to separate them. Works well for photos. If the outer edge is mostly one color (a white backdrop, for example), a subject that touches the edge is still recognized. The result may be incomplete if the background is cluttered or has colors similar to the subject. If no subject is found, Otsu is used instead.
• Otsu threshold: sets a threshold automatically from the equalized and filtered gray image. Fast; works well for plain backgrounds. When the background is pure white or black, its brightness is used directly, so dark parts of the subject are not mistaken for background.
• Ignore small regions: the subject is judged as a whole, not by individual dots. Regions smaller than 5% of the largest one (adjustable) count as specks, so scattered dark dots are not treated as subject. Lower the value if your real subjects vary a lot in size.
• Clean up mask: opening removes specks, then closing fills gaps (these are morphological operations). If subject and background are swapped, check Invert.
This differs from Binary on the Morph tab: Binary turns the whole output black and white, while background removal uses the binary result as a mask and keeps the subject's own colors.

[Mask overlay]
Turn it on in the Overlay tab to add a panel to the top row. The mask is every pixel of the final output whose gray level is above the threshold, drawn over the original RGB image. Use it to check how well a segmentation fits the objects. When background removal is on, its mask is shown instead.
Styles: translucent fill, outline, fill + outline, or keep the mask area only (cutout). For a clean mask, choose Binary on the Morph tab first.

[Histogram]
Turn it on in the Hist tab to add a panel to the top row. Choose RGB, HSV or gray, and show the output, the original, or both (original = blue-gray fill, output = colored line). Move the mouse over the plot to read the pixel count and share for a value. With background removal on, only the subject is counted (marked "subject"). Very tall spikes at either end are cut off (marked "peak clipped") so the other values stay readable.
Try this: change the value gain c and watch the V histogram stretch. A narrow histogram means low contrast; a wide one means high contrast. Turn on equalization and choose Compare to see the histogram spread out.

[Grayscale]
Turn it on in the Gray tab to add a panel to the bottom row, converted from the output image. Compare six formulas:
weighted BT.601 (OpenCV default), weighted BT.709, average, HSV value V, HSL lightness L, and CIE L*.
Try this: rotate the hue ΔH a full turn. The gray level from Average and V barely changes, while the weighted formulas and L* change clearly, because the eye perceives different colors as differently bright.

[Controls]
• Drag a slider to adjust in real time. Click a slider, then use the arrow keys, or roll the mouse wheel over it (hold Shift for 10× steps).
• Type a number in the box and press Enter. ↺ resets one setting; Ctrl+R resets everything.
• Move the mouse over any image: every panel marks the same position, and the status bar shows the pixel's RGB and HSV values before and after processing, plus the OpenCV 8-bit format (H 0–179, S and V 0–255), which is handy for cv2.inRange.
• Save result writes 4 files at the original resolution: the output image and the channel images with the suffixes _H, _S and _V (H is saved the way it is currently displayed). It also writes _gray when grayscale is on, _mask and _overlay when mask overlay is on, _hist when the histogram is on, _he or _clahe when equalization is on (the image right after equalization, before filtering), _compare when before/after is on, and _nobg.png (transparent background) when background removal is on.

[Notes]
• With equalization or background removal on, the output values in the status bar come from the preview image (both steps need the whole image), so they may differ slightly from the saved result.
• The preview is scaled down. To match the full-size result, k and σ are scaled down with it. With a large image and a small k the preview may barely change; that is normal, and the saved file shows the real effect.
• H is circular: in the gray display 0° is black and values near 360° are white, but both are red.
• Black, white and gray pixels (S≈0) have no hue, and OpenCV sets their H to 0° (red). That is why raising the saturation offset b tints those areas red."""
