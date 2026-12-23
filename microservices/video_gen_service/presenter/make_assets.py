"""Draws the default presenter's sprite layers (original artwork, Pillow shapes only) into
presenter/assets/default/. Run it again after changing the drawing; the PNGs are committed so renders
never depend on this script.

    python -m microservices.video_gen_service.presenter.make_assets

Every layer is a full 600x660 canvas, so artwork from any tool lines up by just matching that size.
The layers are drawn 4x larger and scaled down, which smooths the edges."""
import json
from pathlib import Path

from PIL import Image, ImageDraw

W, H = 600, 660
S = 4  # supersampling factor
OUT = Path(__file__).resolve().parent / "assets" / "default"

LINE = (28, 32, 44, 255)
SKIN = (201, 145, 108, 255)
SKIN_SHADE = (176, 120, 86, 255)
HAIR = (38, 26, 22, 255)
HAIR_LIGHT = (66, 46, 38, 255)
BLAZER = (46, 92, 138, 255)
BLAZER_DARK = (33, 70, 108, 255)
BLOUSE = (244, 246, 248, 255)
LIP = (150, 66, 70, 255)
MOUTH = (78, 24, 30, 255)
TEETH = (255, 255, 255, 255)
TONGUE = (214, 112, 122, 255)
EYE_WHITE = (255, 255, 255, 255)
IRIS = (70, 44, 30, 255)
BACKDROP = (226, 240, 246, 240)
BACKDROP_RING = (255, 255, 255, 255)


def _xy(points):
    """Scale points to the supersampled canvas."""
    return [(x * S, y * S) for x, y in points]


def _box(x0, y0, x1, y1):
    """Scale a box to the supersampled canvas."""
    return [x0 * S, y0 * S, x1 * S, y1 * S]


def canvas():
    """A new transparent supersampled image and its drawing context."""
    image = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def save(image, name):
    """Shrink an image to the final size and save it as name.png."""
    image.resize((W, H), Image.LANCZOS).save(OUT / f"{name}.png", optimize=True)


def backdrop():
    """Draw the round backdrop behind the presenter."""
    image, d = canvas()
    d.ellipse(_box(30, 80, 570, 620), fill=BACKDROP, outline=BACKDROP_RING, width=6 * S)
    save(image, "backdrop")


def body():
    """Draw the neck, shoulders, blazer and blouse."""
    image, d = canvas()
    d.rectangle(_box(266, 380, 334, 500), fill=SKIN, outline=LINE, width=3 * S)  # neck
    d.ellipse(_box(262, 372, 338, 420), fill=SKIN_SHADE)  # shadow under the chin
    d.ellipse(_box(70, 470, 530, 980), fill=BLAZER, outline=LINE, width=4 * S)  # shoulders
    d.polygon(_xy([(240, 472), (360, 472), (300, 590)]), fill=BLOUSE, outline=LINE)  # blouse
    for side in (-1, 1):  # lapels
        x = lambda v: 300 + side * v  # noqa: E731
        d.polygon(_xy([(x(60), 474), (x(0), 592), (x(22), 660), (x(112), 520)]), fill=BLAZER_DARK, outline=LINE)
    d.line(_xy([(300, 600), (300, 660)]), fill=LINE, width=3 * S)
    d.ellipse(_box(292, 618, 308, 634), fill=(230, 196, 92, 255), outline=LINE, width=2 * S)  # button
    save(image, "body")


def head():
    """Draw the head: hair, ears, face, eyebrows and nose."""
    image, d = canvas()
    d.rounded_rectangle(_box(186, 150, 414, 420), radius=70 * S, fill=HAIR, outline=LINE, width=3 * S)  # hair at the back
    for x0 in (180, 386):  # ears
        d.ellipse(_box(x0, 262, x0 + 34, 324), fill=SKIN, outline=LINE, width=3 * S)
    d.ellipse(_box(198, 150, 402, 420), fill=SKIN, outline=LINE, width=3 * S)  # face
    d.polygon(_xy([(196, 262), (202, 196), (238, 152), (300, 132), (366, 148), (402, 196), (406, 262),
                   (386, 214), (340, 186), (292, 190), (250, 214), (214, 250)]), fill=HAIR, outline=LINE)  # fringe
    d.line(_xy([(246, 166), (290, 150), (330, 152)]), fill=HAIR_LIGHT, width=4 * S)  # shine
    for brow in (((236, 255), (256, 245), (280, 249)), ((320, 249), (344, 245), (364, 255))):  # brows: soft arches
        d.line(_xy(brow), fill=HAIR, width=6 * S, joint="curve")
    d.line(_xy([(300, 296), (293, 326), (305, 330)]), fill=SKIN_SHADE, width=4 * S, joint="curve")  # nose
    blush = Image.new("RGBA", image.size, (0, 0, 0, 0))
    for cx in (236, 364):  # cheeks, blended over the face
        ImageDraw.Draw(blush).ellipse(_box(cx - 20, 330, cx + 20, 352), fill=(222, 118, 108, 80))
    image.alpha_composite(blush)
    for cx in (196, 404):  # earrings
        d.ellipse(_box(cx - 6, 322, cx + 6, 334), fill=(230, 196, 92, 255), outline=LINE, width=2 * S)
    save(image, "head")


def _eye(d, cx, cy, state):
    """Draw one eye in the given state (open, half or closed)."""
    if state == "closed":
        d.arc(_box(cx - 17, cy - 10, cx + 17, cy + 8), 20, 160, fill=LINE, width=4 * S)
        return
    d.ellipse(_box(cx - 16, cy - 12, cx + 16, cy + 12), fill=EYE_WHITE, outline=LINE, width=3 * S)
    d.ellipse(_box(cx - 9, cy - 8, cx + 9, cy + 10), fill=IRIS)
    d.ellipse(_box(cx - 4, cy - 3, cx + 4, cy + 5), fill=(15, 10, 8, 255))
    d.ellipse(_box(cx + 1, cy - 6, cx + 6, cy - 1), fill=EYE_WHITE)
    if state == "half":
        d.chord(_box(cx - 18, cy - 14, cx + 18, cy + 10), 180, 360, fill=SKIN)
        d.line(_xy([(cx - 17, cy - 1), (cx + 17, cy - 1)]), fill=LINE, width=4 * S)
    else:
        d.arc(_box(cx - 17, cy - 13, cx + 17, cy + 13), 200, 340, fill=LINE, width=5 * S)  # upper lash line


def eyes():
    """Draw the eye images for each state."""
    for state in ("open", "half", "closed"):
        image, d = canvas()
        for cx in (258, 342):
            _eye(d, cx, 284, state)
        save(image, f"eyes_{state}")


# Rhubarb's mouth shapes (https://github.com/DanielSWolf/rhubarb-lip-sync#mouth-shapes), drawn around (300, 370)
def _open_mouth(d, box, teeth=True, tongue=True, tongue_up=False):
    """Draw an open mouth, with teeth and tongue as asked."""
    x0, y0, x1, y1 = box
    d.ellipse(_box(*box), fill=MOUTH, outline=LIP, width=4 * S)
    if teeth:
        d.chord(_box(x0 + 4, y0 + 3, x1 - 4, y0 + (y1 - y0) * 0.9), 180, 360, fill=TEETH)
    if tongue:
        ty = y0 + 4 if tongue_up else y1 - (y1 - y0) * 0.45
        d.ellipse(_box(x0 + (x1 - x0) * 0.25, ty, x1 - (x1 - x0) * 0.25, ty + (y1 - y0) * 0.42), fill=TONGUE)


def mouths():
    """Draw one mouth image per lip-sync shape."""
    shapes = {
        # X: at rest, a relaxed smile
        "X": lambda d: d.arc(_box(276, 352, 324, 380), 25, 155, fill=LIP, width=5 * S),
        # A: closed lips (M, B, P)
        "A": lambda d: d.rounded_rectangle(_box(278, 367, 322, 373), radius=3 * S, fill=LIP),
        # B: slightly open, teeth together (most consonants, EE)
        "B": lambda d: (d.rounded_rectangle(_box(276, 362, 324, 382), radius=9 * S, fill=MOUTH, outline=LIP, width=4 * S),
                        d.rectangle(_box(281, 365, 319, 379), fill=TEETH),
                        d.line(_xy([(281, 372), (319, 372)]), fill=(200, 200, 205, 255), width=2 * S)),
        # C: open (EH, AE)
        "C": lambda d: _open_mouth(d, (276, 356, 324, 392)),
        # D: wide open (AA)
        "D": lambda d: _open_mouth(d, (272, 350, 328, 404)),
        # E: slightly rounded (AO, ER)
        "E": lambda d: _open_mouth(d, (282, 356, 318, 392), teeth=False),
        # F: puckered (UW, OW, W)
        "F": lambda d: (d.ellipse(_box(287, 359, 313, 385), fill=LIP),
                        d.ellipse(_box(293, 365, 307, 379), fill=MOUTH)),
        # G: upper teeth on the lower lip (F, V)
        "G": lambda d: (d.rounded_rectangle(_box(278, 362, 322, 382), radius=8 * S, fill=MOUTH, outline=LIP, width=4 * S),
                        d.rectangle(_box(283, 364, 317, 374), fill=TEETH),
                        d.line(_xy([(280, 378), (320, 378)]), fill=LIP, width=5 * S)),
        # H: tongue raised (long L)
        "H": lambda d: _open_mouth(d, (276, 356, 324, 394), tongue_up=True),
    }
    for name, draw in shapes.items():
        image, d = canvas()
        draw(d)
        save(image, f"mouth_{name}")


def _hand(d, wrist, side):
    """A raised forearm in a blazer sleeve, rising from the bottom edge to an open palm above `wrist`."""
    wx, wy = wrist
    d.polygon(_xy([(wx - 40, H + 10), (wx + 40, H + 10), (wx + 26, wy + 14), (wx - 26, wy + 14)]),
              fill=BLAZER, outline=LINE)  # sleeve
    d.rectangle(_box(wx - 27, wy, wx + 27, wy + 16), fill=BLOUSE, outline=LINE, width=3 * S)  # cuff
    for i, (dx, top) in enumerate(((-24, 84), (-8, 98), (8, 96), (24, 84))):  # fingers
        d.rounded_rectangle(_box(wx + dx - 8, wy - top, wx + dx + 8, wy - 40), radius=8 * S, fill=SKIN, outline=LINE, width=3 * S)
    x0, x1 = sorted((wx - side * 12, wx - side * 52))
    d.rounded_rectangle(_box(x0, wy - 46, x1, wy - 26), radius=10 * S, fill=SKIN, outline=LINE, width=3 * S)  # thumb
    d.ellipse(_box(wx - 33, wy - 62, wx + 33, wy + 6), fill=SKIN, outline=LINE, width=3 * S)  # palm, over the thumb's root
    d.arc(_box(wx - 20, wy - 40, wx + 20, wy - 8), 200, 340, fill=SKIN_SHADE, width=3 * S)  # palm crease


def hands():
    """Draw the waving and explaining hand images."""
    for name, wrist, side in (("hand_wave", (486, 470), 1), ("hand_explain", (128, 500), -1)):
        image, d = canvas()
        _hand(d, wrist, side)
        save(image, name)


MANIFEST = {
    "name": "default",
    "description": "Friendly presenter in a blue blazer (original placeholder artwork, made by make_assets.py)",
    "canvas": [W, H],
    # Draw order, back to front. 'head' moves with the eyes and mouth; hands are shown only in gestures.
    "layers": {"backdrop": "backdrop.png", "body": "body.png", "head": "head.png"},
    "eyes": {"open": "eyes_open.png", "half": "eyes_half.png", "closed": "eyes_closed.png"},
    "mouths": {shape: f"mouth_{shape}.png" for shape in "ABCDEFGHX"},
    # Rhubarb cue -> mouth sprite. Artwork with fewer mouths maps several cues to one sprite here.
    "mouth_map": {shape: shape for shape in "ABCDEFGHX"},
    "hands": {"wave": {"file": "hand_wave.png", "pivot": [486, 700]},
              "explain": {"file": "hand_explain.png", "pivot": [128, 700]}},
    "head_pivot": [300, 430],  # the head turns and nods about the chin
}


def main():
    """Draw every presenter image into the assets folder."""
    OUT.mkdir(parents=True, exist_ok=True)
    backdrop()
    body()
    head()
    eyes()
    mouths()
    hands()
    (OUT / "presenter.json").write_text(json.dumps(MANIFEST, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote the presenter layers to {OUT}")


if __name__ == "__main__":
    main()
