"""Report kit: turns a Jinja2 layout plus data into one self-contained HTML file.

Fonts, icons, CSS, JS and images are all embedded, so the output opens anywhere
with no internet and no extra files.
"""
import base64
import io
import re
from collections import defaultdict
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from PIL import Image

KIT = Path(__file__).resolve().parent

FONTS = [
    ("Fraunces", 400, "normal", "fraunces-latin-400-normal.woff2"),
    ("Fraunces", 500, "normal", "fraunces-latin-500-normal.woff2"),
    ("Fraunces", 600, "normal", "fraunces-latin-600-normal.woff2"),
    ("IBM Plex Sans", 400, "normal", "ibm-plex-sans-latin-400-normal.woff2"),
    ("IBM Plex Sans", 500, "normal", "ibm-plex-sans-latin-500-normal.woff2"),
    ("IBM Plex Sans", 600, "normal", "ibm-plex-sans-latin-600-normal.woff2"),
    ("IBM Plex Sans Devanagari", 400, "normal", "ibm-plex-sans-devanagari-devanagari-400-normal.woff2"),
    ("IBM Plex Sans Devanagari", 500, "normal", "ibm-plex-sans-devanagari-devanagari-500-normal.woff2"),
]


def font_css():
    rules = []
    for family, weight, style, file in FONTS:
        data = base64.b64encode((KIT / "fonts" / file).read_bytes()).decode()
        rules.append(
            f"@font-face{{font-family:'{family}';font-style:{style};font-weight:{weight};"
            f"font-display:swap;src:url(data:font/woff2;base64,{data}) format('woff2');}}"
        )
    return "\n".join(rules)


def icon(name, cls="rk-icon"):
    """Inline a Phosphor icon (regular weight) by name."""
    path = KIT / "icons" / "phosphor-regular" / f"{name}.svg"
    if not path.exists():
        raise FileNotFoundError(f"Icon not in kit: {name}")
    svg = path.read_text(encoding="utf-8")
    svg = svg.replace("<svg ", f'<svg class="{cls}" aria-hidden="true" focusable="false" ', 1)
    return Markup(svg)


_image_cache = {}


def image_uri(path, max_w=480, quality=74):
    """Downscale an image and return it as a JPEG data URI (cached per call args)."""
    key = (str(path), max_w, quality)
    if key not in _image_cache:
        im = Image.open(path).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        _image_cache[key] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    return _image_cache[key]


def mark(text, phrase):
    """Wrap the first occurrence of phrase in text with the highlight mark."""
    from markupsafe import escape
    text, phrase = str(escape(text)), str(escape(phrase))
    if phrase and phrase in text:
        text = text.replace(phrase, f'<mark class="rk-mark">{phrase}</mark>', 1)
    return Markup(text)


def scatter_map(points, x_axis, y_axis, width=760, height=440):
    """Two-axis positioning map as inline SVG.

    points: [{"label", "x", "y" (0-1), "color", "emphasis": bool}]
    x_axis / y_axis: {"label", "low", "high"}
    """
    from markupsafe import escape as e
    pad_l, pad_r, pad_t, pad_b = 44, 20, 16, 56
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    inset = 0.08  # keep points off the frame and the corner labels
    span = lambda v: inset + (1 - 2 * inset) * max(0.0, min(1.0, float(v)))
    px = lambda v: pad_l + span(v) * w
    py = lambda v: pad_t + (1 - span(v)) * h
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Positioning map: '
           f'{e(x_axis["label"])} against {e(y_axis["label"])}" font-family="IBM Plex Sans, sans-serif">']
    out.append(f'<rect x="{pad_l}" y="{pad_t}" width="{w}" height="{h}" fill="#FCFAF5" stroke="#D9D0BF"/>')
    out.append(f'<line x1="{pad_l + w / 2}" y1="{pad_t}" x2="{pad_l + w / 2}" y2="{pad_t + h}" stroke="#D9D0BF" stroke-dasharray="4 4"/>')
    out.append(f'<line x1="{pad_l}" y1="{pad_t + h / 2}" x2="{pad_l + w}" y2="{pad_t + h / 2}" stroke="#D9D0BF" stroke-dasharray="4 4"/>')
    out.append(f'<text x="{pad_l}" y="{height - 30}" font-size="12" fill="#6B655A">{e(x_axis["low"])}</text>')
    out.append(f'<text x="{pad_l + w}" y="{height - 30}" font-size="12" fill="#6B655A" text-anchor="end">{e(x_axis["high"])}</text>')
    out.append(f'<text x="{pad_l + w / 2}" y="{height - 10}" font-size="13" font-weight="500" fill="#4A463E" text-anchor="middle">{e(x_axis["label"])}</text>')
    out.append(f'<text x="{pad_l + 8}" y="{pad_t + h - 10}" font-size="12" fill="#6B655A">{e(y_axis["low"])}</text>')
    out.append(f'<text x="{pad_l + 8}" y="{pad_t + 18}" font-size="12" fill="#6B655A">{e(y_axis["high"])}</text>')
    out.append(f'<text transform="translate(16 {pad_t + h / 2}) rotate(-90)" font-size="13" font-weight="500" fill="#4A463E" text-anchor="middle">{e(y_axis["label"])}</text>')
    for p in points:
        x, y, r = px(p["x"]), py(p["y"]), 13 if p.get("emphasis") else 10
        anchor, dx = ("end", -r - 6) if x > pad_l + w * 0.8 else ("start", r + 6)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{p["color"]}" stroke="#fff" stroke-width="2"/>')
        out.append(f'<text x="{x + dx:.1f}" y="{y + 4:.1f}" font-size="13" font-weight="500" fill="#1C1B18" text-anchor="{anchor}">{e(p["label"])}</text>')
    out.append("</svg>")
    return Markup("".join(out))


def quadrant(points, width=760, height=430):
    """The decision 2x2: market prevalence (x) against whether the brand uses the option (y).

    points: [{"label", "x" (0-1), "y" (0 or 1), "color", "n", "of"}]
    The vertical rule is the 60% table-stake threshold, not a median.
    """
    from markupsafe import escape as e
    pad_l, pad_r, pad_t, pad_b = 58, 22, 30, 62
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    lane = {0: 0.22, 1: 0.78}
    px = lambda v: pad_l + (0.045 + 0.91 * max(0.0, min(1.0, float(v)))) * w
    py = lambda v: pad_t + (1 - lane.get(int(v), 0.22)) * h
    split = 0.6
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Decision matrix: market prevalence '
           f'against brand usage" font-family="IBM Plex Sans, sans-serif">']
    out.append(f'<rect x="{pad_l}" y="{pad_t}" width="{w}" height="{h}" fill="#FCFAF5" stroke="#D9D0BF"/>')
    out.append(f'<line x1="{px(split):.1f}" y1="{pad_t}" x2="{px(split):.1f}" y2="{pad_t + h}" stroke="#C9BFA9" stroke-dasharray="5 4"/>')
    out.append(f'<line x1="{pad_l}" y1="{pad_t + h / 2:.1f}" x2="{pad_l + w}" y2="{pad_t + h / 2:.1f}" stroke="#C9BFA9" stroke-dasharray="5 4"/>')
    labels = [(0.02, 0.94, "OWN / DIFFERENTIATE", "start"), (0.98, 0.94, "DEFEND  ·  double down", "end"),
              (0.02, 0.08, "WHITE SPACE  ·  test", "start"), (0.98, 0.08, "FIX", "end")]
    for lx, ly, text, anchor in labels:
        out.append(f'<text x="{pad_l + lx * w:.1f}" y="{pad_t + (1 - ly) * h:.1f}" font-size="11.5" '
                   f'letter-spacing=".04em" fill="#8A8274" text-anchor="{anchor}">{e(text)}</text>')
    out.append(f'<text x="{pad_l}" y="{height - 34}" font-size="11.5" fill="#6B655A">rare</text>')
    out.append(f'<text x="{px(split):.1f}" y="{height - 34}" font-size="11.5" fill="#8A8274" text-anchor="middle">60% · table stake</text>')
    out.append(f'<text x="{pad_l + w}" y="{height - 34}" font-size="11.5" fill="#6B655A" text-anchor="end">everyone</text>')
    out.append(f'<text x="{pad_l + w / 2}" y="{height - 12}" font-size="12.5" font-weight="500" fill="#4A463E" '
               f'text-anchor="middle">Market prevalence</text>')
    out.append(f'<text transform="translate(16 {pad_t + h / 2}) rotate(-90)" font-size="12.5" font-weight="500" '
               f'fill="#4A463E" text-anchor="middle">Brand uses it</text>')
    out.append(f'<text x="{pad_l - 8}" y="{py(1) + 4:.1f}" font-size="11" fill="#6B655A" text-anchor="end">yes</text>')
    out.append(f'<text x="{pad_l - 8}" y="{py(0) + 4:.1f}" font-size="11" fill="#6B655A" text-anchor="end">no</text>')
    ordered = sorted(points, key=lambda q: (q["y"], q["x"]))
    groups = defaultdict(list)
    for i, p in enumerate(ordered):
        groups[(int(p["y"]), round(float(p["x"]), 2))].append(i)
    placed = {}
    used = {0: [], 1: []}
    mid = pad_t + h / 2
    for (lane_no, _), members in groups.items():
        cols = min(4, len(members))
        rows = (len(members) + cols - 1) // cols
        half_x = (cols - 1) * 12
        half_y = (rows - 1) * 12
        x_min, x_max = pad_l + 16 + half_x, pad_l + w - 16 - half_x
        x0 = max(x_min, min(x_max, px(ordered[members[0]]["x"])))
        y_min, y_max = ((pad_t + 16, mid - 16) if lane_no else (mid + 16, pad_t + h - 16))
        y0 = max(y_min + half_y, min(y_max - half_y, py(lane_no)))
        offsets = [(0, 0)] + [(dx, dy) for dy in (0, -24, 24, -48, 48, -72, 72)
                              for dx in (-24, 24, -48, 48, -72, 72) if dx or dy]
        for dx, dy in offsets:
            cx = max(x_min, min(x_max, x0 + dx))
            cy = max(y_min + half_y, min(y_max - half_y, y0 + dy))
            trial = [(cx + (j % cols - (cols - 1) / 2) * 24,
                      cy + (j // cols - (rows - 1) / 2) * 24) for j in range(len(members))]
            if not any(abs(x - ux) < 22 and abs(y - uy) < 22
                       for x, y in trial for ux, uy in used[lane_no]):
                break
        for j, index in enumerate(members):
            placed[index] = trial[j]
            used[lane_no].append(trial[j])
    for i, p in enumerate(ordered, 1):
        x, y = placed[i - 1]
        r = 10 + min(4, (int(p.get("n") or 0)) ** 0.5)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{p["color"]}" fill-opacity=".92" '
                   f'stroke="#fff" stroke-width="1.5"><title>{e(p["label"])} · {e(p.get("class_label", ""))} · '
                   f'{p.get("n")} of {p.get("of")}</title></circle>')
        out.append(f'<text x="{x:.1f}" y="{y + 3.6:.1f}" font-size="10" font-weight="700" fill="#fff" '
                   f'text-anchor="middle">{i}</text>')
    out.append("</svg>")
    return Markup("".join(out))


def render(layout, context, extra_template_dirs=()):
    env = Environment(
        loader=FileSystemLoader([str(KIT / "layouts"), *map(str, extra_template_dirs)]),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(icon=icon, image_uri=image_uri, mark=mark)
    html = env.get_template(layout).render(
        kit_fonts=Markup(font_css()),
        kit_css=Markup((KIT / "kit.css").read_text(encoding="utf-8")),
        kit_js=Markup((KIT / "kit.js").read_text(encoding="utf-8")),
        **context,
    )
    return re.sub(r"\n\s*\n+", "\n", html)
