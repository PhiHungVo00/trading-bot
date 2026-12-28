"""Fixed public brand-art routes; never resolve caller-provided filesystem paths."""
from importlib.resources import files

BRAND_ART = {
    "/art/suong-mai-hero.webp": ("suong-mai-hero.webp", "image/webp"),
    "/art/suong-mai-avatar.webp": ("suong-mai-avatar.webp", "image/webp"),
}


def load_brand_art():
    resources = files("tradebot").joinpath("resources")
    art = {}
    for route, (name, mime) in BRAND_ART.items():
        try:
            art[route] = (resources.joinpath(name).read_bytes(), mime)
        except FileNotFoundError:
            # Artwork is decoration: an incomplete local installation still
            # serves the wordmark and all paper-only controls.
            continue
    return art
