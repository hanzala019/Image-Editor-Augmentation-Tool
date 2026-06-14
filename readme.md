# Image Editor & Augmentation Tool

A desktop image editor built with Python. Supports multi-image editing, batch automation, selection tools, brush tools, and a persistent parts library.

---

## Requirements

- Python 3.8+
- Pillow
- ttkbootstrap
- opencv-python
- numpy

```bash
pip install Pillow ttkbootstrap opencv-python numpy
```

---

## Running

```bash
python image_editor.py
```

---

## Tools

| Tool | Hotkey | Notes |
|------|--------|-------|
| Rectangle Select | `R` | Standard rectangular selection |
| Circle Select | `C` | Elliptical selection |
| Lasso | `L` | Freehand selection |
| Magic Wand | `W` | Selects by color similarity — uses the Threshold value from Color Replacement |
| Paint Brush | `P` | Paints with a chosen color and opacity |
| Burn | `B` | Darkens pixels under the brush |
| Dodge | `D` | Lightens pixels under the brush |
| Soften | `S` | Blurs pixels under the brush |
| Image Brush | `I` | Stamps a saved part repeatedly along a drag path |
| Paste | `V` | Places a saved part onto the canvas |

For brush tools, arrow keys adjust size (`Up`/`Down`) and strength (`Left`/`Right`) without touching the sliders. When using Paste or Image Brush, hold `Shift` with arrow keys to adjust scale and rotation.

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+Z` | Undo |
| `Ctrl+Y` | Redo |
| `Ctrl+C` | Copy selection to Temporary Parts |
| `Ctrl+X` | Cut selection |
| `Ctrl+S` | Save selection to Permanent Parts |
| `Ctrl+R` | Resize dialog |
| `Shift+C` | Crop to selection |
| `Enter` | Finalize paste or apply brush stroke |
| `Escape` | Deselect current tool |

---

## Image Adjustments

Brightness, contrast, saturation, vibrance, and individual RGB channel multipliers. Adjustments can be applied to the full image or to an active selection. Vibrance is handled through OpenCV's HSV color space. Sliders reset after applying.

---

## Saved Parts

Selections can be copied to **Temporary Parts** (in-memory, lost on close) or saved directly to **Permanent Parts** (written to `image_editor_saved_parts.json` and available across sessions). Permanent parts can be filtered by name, renamed, or deleted. Both libraries display in a scrollable grid.

To use a saved part, click it from either gallery — the Paste tool activates automatically. Use the scale and rotation sliders to adjust, drag to position, then press `Enter` or click "Done Pasting".

---

## Automation

Automation lets you define named sequences of steps and run them across all open images in one go. Steps can be: Rotate, Grayscale, Brightness, Contrast, Saturation, Vibrance, Red/Green/Blue, Color Replace, or Resize.

Sequences are saved to `image_editor_automations.json`. Output files are named `originalname_sequencename.ext` and written to a folder you choose before running.

Limits: 10 sequences max, 10 steps per sequence.

---

## Other Notes

- Up to 100 images can be open at the same time, each with its own undo/redo stack (20 states).
- Images are saved as PNG by default. JPEGs are saved as JPEG but converted from RGBA to RGB automatically.
- Save All adds a timestamp to filenames to avoid overwriting originals.
- Color Replace and Magic Wand share the same Threshold slider.