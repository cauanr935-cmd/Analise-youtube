import cv2
import numpy as np


def color_features(rgb: np.ndarray) -> dict:
    small = cv2.resize(rgb, (320, 180), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    r, g, b = (small[..., i].astype(float) for i in range(3))
    rg, yb = r - g, 0.5 * (r + g) - b
    colorfulness = np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean())
    pixels = small.reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(0)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(pixels, 3, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    order = np.argsort(-np.bincount(labels.ravel(), minlength=3))
    return {
        "brightness": float(gray.mean() / 255),
        "contrast": float(gray.std() / 255),
        "saturation": float(hsv[..., 1].mean() / 255),
        "colorfulness": float(colorfulness / 255),
        "edge_density": float((cv2.Canny(gray, 100, 200) > 0).mean()),
        "dominant_colors": ["#{:02x}{:02x}{:02x}".format(*(int(v) for v in centers[i])) for i in order],
    }
