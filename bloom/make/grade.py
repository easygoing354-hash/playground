"""Turns raw rendered light into finished frames: bloom, colour, vignette and fine grain."""
import cv2
import numpy as np
import OpenEXR


def grade(raw, number, total, fps=24, size=(1280, 720)):
    """raw: float BGR in linear light. Returns 8-bit BGR."""
    img = np.nan_to_num(raw[..., :3].astype(np.float32), posinf=50)
    if (img.shape[1], img.shape[0]) != size:
        img = np.maximum(cv2.resize(img, size, interpolation=cv2.INTER_CUBIC), 0)
    w, h = size
    # Glow: blurred copies of the bright parts at growing sizes.
    bright = np.maximum(img - .75, 0)
    bright = np.minimum(bright, 14)
    glow = np.zeros_like(img)
    for scale, weight in ((4, .10), (8, .075), (16, .055), (32, .045)):
        small = cv2.resize(bright, (w // scale, h // scale), interpolation=cv2.INTER_AREA)
        glow += weight * cv2.resize(cv2.GaussianBlur(small, (0, 0), 2.6), size, interpolation=cv2.INTER_CUBIC)
    x = (img + np.maximum(glow, 0)) * 1.25
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx / w - .5) * 1.15) ** 2 + (yy / h - .5) ** 2
    x *= (1 - .75 * r2)[..., None]
    x = np.clip(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0, 1)  # film-like shoulder
    x = x ** (1 / 2.2)
    fade = min(1, number / (fps * .9), (total - 1 - number) / (fps * 1.6))
    x *= max(fade, 0) ** 1.2
    rng = np.random.default_rng(number)
    grain = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), .6)[..., None]
    x = x * 255 + grain * 3.4 + rng.uniform(-.5, .5, x.shape)  # grain also hides banding in the dark
    return np.clip(np.round(x), 0, 255).astype(np.uint8)


def load(path):
    with OpenEXR.File(path) as f:
        channels = f.channels()
        if 'RGB' in channels:
            return channels['RGB'].pixels[..., ::-1]
        return np.stack([channels[c].pixels for c in 'BGR'], -1)
