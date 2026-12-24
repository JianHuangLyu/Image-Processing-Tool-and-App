# Image Processing Tool and Application

A desktop tool for adjusting images in HSV color space and trying out classic image processing methods. Every change shows up immediately in the output image and in its H, S and V channels.

It works as a small image editor and as a teaching aid: each step can be switched on separately, compared before and after, and inspected pixel by pixel. The interface is available in English and Traditional Chinese.

![Main window after Auto improve: the original image, the output with the background removed, a before/after view, the H, S and V channels, and the CLAHE comparison](docs/images/auto-improve.png)

*One click on Auto improve brightens the image, raises its contrast, reduces noise and removes the background. The before/after dividers can be dragged.*

![Analysis panels: mask overlay, RGB histograms, hue shown in color, and a grayscale conversion, with pixel values in the status bar](docs/images/analysis-panels.png)

*Optional panels show the mask overlay, histograms and grayscale conversion. The status bar shows the values of the pixel under the cursor.*

## Features

- **HSV adjustment**: hue shift, saturation gain and offset, value gain, offset and gamma.
- **Histogram equalization**: global (HE) or CLAHE, applied to HSV value, Lab lightness, or R, G and B separately. Pure white or black backgrounds can be left out of the statistics.
- **Filters**: mean, Gaussian, median, bilateral and unsharp masking.
- **Morphology**: erosion, dilation, opening, closing, gradient, top-hat and black-hat, on color, gray or binary images.
- **Background removal**: GrabCut or Otsu threshold, with transparent PNG export.
- **Auto improve**: sets brightness, contrast, noise reduction and background removal to suit the image. You can fine-tune the values afterwards.
- **Analysis panels**: draggable before/after divider, RGB/HSV/gray histograms, mask overlay, and six grayscale formulas to compare.
- **Pixel readout**: hover over any image to see RGB and HSV values before and after processing, including OpenCV's 8-bit HSV format for use with `cv2.inRange`.

## Getting started

### Windows executable

Download [the `.exe` file in `dist/`](dist/) and run it. Python is not required.

### From source

Developed with Python 3.11 on Windows. Tkinter is also required; the standard Windows installer for Python includes it.

```bat
git clone https://github.com/JianHuangLyu/Image-Processing-Tool-and-App.git
cd Image-Processing-Tool-and-App
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python hsv_live_editor.py
```

To open an image at startup, pass its path:

```bat
python hsv_live_editor.py photo.jpg
```

## Usage

1. Choose a language when the program starts.
2. Open an image (PNG, JPEG, BMP, TIFF, WebP or GIF).
3. Click **Auto improve**, or adjust the settings in each tab yourself.
4. Save the result as PNG, JPEG, BMP or TIFF.

| Input | Action |
| --- | --- |
| `Ctrl+O` | Open an image |
| `Ctrl+S` | Save the result |
| `Ctrl+R` | Reset everything |
| `F1` | Show the built-in help |
| Arrow keys or mouse wheel on a slider | Fine adjustment (hold `Shift` for 10× steps) |

The preview is scaled down for speed, so small filter sizes may have little visible effect on large images. Saved files are always processed at the original resolution.

### Output files

If you save as `photo_hsv.png`, the tool writes that file along with:

| Suffix | Content | Written when |
| --- | --- | --- |
| `_H`, `_S`, `_V` | Channel images | Always |
| `_compare` | Before/after image | Before/after view is on (default) |
| `_he` or `_clahe` | Image right after equalization | Equalization is on |
| `_gray` | Grayscale image | Grayscale is on |
| `_mask`, `_overlay` | Mask, and mask drawn over the original | Mask overlay is on |
| `_hist` | Histogram plot | Histogram is on |
| `_nobg.png` | Subject on a transparent background | Background removal is on |

## How it works

Steps run in a fixed order, and all of them are off by default:

```text
Original → HSV adjustment → ① Equalization → ② Filter → ③ Morphology
         → ④ Final smoothing → ⑤ Background removal → Output
```

The HSV adjustment uses H in degrees, and S and V from 0 to 1:

```text
H' = (H + ΔH) mod 360
S' = clip(S × a + b, 0, 1)
V' = clip(V × c + d, 0, 1) ^ γ
```

HSV conversion uses 32-bit floats, because OpenCV's 8-bit format stores hue in only 180 levels.

## Using the processing code in Python

The processing functions do not depend on the interface, so you can import them:

```python
from pathlib import Path

from hsv_live_editor import (
    EqualizeParams, FilterParams, HSVParams, Pipeline,
    load_rgb_image, process_image, save_image,
)

rgb = load_rgb_image("photo.jpg")
pipeline = Pipeline(
    hsv=HSVParams(sat_gain=1.2),
    equalize=EqualizeParams(enabled=True, method="clahe"),
    filt=FilterParams(method="bilateral"),
)
output, h, s, v = process_image(rgb, pipeline)
save_image(output, Path("result.png"))
```

## Building the executable

Create `.venv` and install the requirements as shown above, then run `build_exe.bat`. It installs PyInstaller and writes the executable to `dist/`.

## Project structure

| File | Purpose |
| --- | --- |
| `hsv_live_editor.py` | Image processing functions and the Tkinter interface |
| `lang_en.py` | English interface text |
| `build.spec`, `build_exe.bat` | PyInstaller settings and build script |
| `requirements.txt` | Python dependencies: NumPy, OpenCV and Pillow |
| `dist/` | Prebuilt Windows executable |
| `docs/images/` | Screenshots used in this README |
