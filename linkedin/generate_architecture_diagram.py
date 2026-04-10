"""Generate the LinkedIn architecture diagram for Day 03.

Run:
    pip install Pillow
    python generate_architecture_diagram.py

Output: linkedin-post-image.png (1200x675, dark theme)
"""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ---------- Theme ----------
W, H = 1200, 675
BG_TOP = (13, 17, 23)         # #0D1117
BG_BOT = (22, 27, 34)         # #161B22
ACCENT = (255, 153, 0)        # AWS orange
ACCENT_DIM = (200, 120, 0)
GREEN = (63, 185, 80)
PURPLE = (123, 47, 190)
BLUE = (88, 166, 255)
YELLOW = (227, 179, 65)
RED = (248, 81, 73)
WHITE = (240, 246, 252)
GREY = (139, 148, 158)
CARD = (33, 38, 45)
CARD_BORDER = (48, 54, 61)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        ("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ("/System/Library/Fonts/Helvetica.ttc"),
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def vertical_gradient(draw: ImageDraw.ImageDraw) -> None:
    for y in range(H):
        t = y / H
        r = int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t)
        g = int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t)
        b = int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius: int, fill, outline=None, width: int = 2):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def component_box(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    label: str,
    sublabel: str,
    accent,
    icon: str = "■",
    fonts=None,
):
    rounded_rect(draw, (x, y, x + w, y + h), 12, fill=CARD, outline=accent, width=2)
    # icon circle
    cx, cy = x + 26, y + h // 2
    draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=accent)
    bbox = draw.textbbox((0, 0), icon, font=fonts["icon"])
    iw = bbox[2] - bbox[0]
    ih = bbox[3] - bbox[1]
    draw.text((cx - iw // 2, cy - ih // 2 - 2), icon, font=fonts["icon"], fill=WHITE)
    # text
    draw.text((x + 50, y + 10), label, font=fonts["label"], fill=WHITE)
    draw.text((x + 50, y + 32), sublabel, font=fonts["sub"], fill=GREY)


def db_component(draw, x, y, w, h, label, sublabel, accent, fonts):
    rounded_rect(draw, (x, y, x + w, y + h), 12, fill=CARD, outline=accent, width=2)
    cx, cy = x + 28, y + h // 2
    # cylinder
    draw.ellipse((cx - 14, cy - 16, cx + 14, cy - 4), outline=accent, width=2)
    draw.line((cx - 14, cy - 10, cx - 14, cy + 10), fill=accent, width=2)
    draw.line((cx + 14, cy - 10, cx + 14, cy + 10), fill=accent, width=2)
    draw.ellipse((cx - 14, cy + 4, cx + 14, cy + 16), outline=accent, width=2)
    draw.arc((cx - 14, cy - 6, cx + 14, cy + 6), 0, 180, fill=accent, width=2)
    draw.text((x + 52, y + 10), label, font=fonts["label"], fill=WHITE)
    draw.text((x + 52, y + 32), sublabel, font=fonts["sub"], fill=GREY)


def arrow(draw, x1, y1, x2, y2, color, width=2, dashed=False):
    if dashed:
        # simple dashed line
        dx, dy = x2 - x1, y2 - y1
        length = (dx ** 2 + dy ** 2) ** 0.5
        if length == 0:
            return
        steps = int(length // 10)
        for i in range(0, steps, 2):
            sx = x1 + dx * (i / steps)
            sy = y1 + dy * (i / steps)
            ex = x1 + dx * ((i + 1) / steps)
            ey = y1 + dy * ((i + 1) / steps)
            draw.line((sx, sy, ex, ey), fill=color, width=width)
    else:
        draw.line((x1, y1, x2, y2), fill=color, width=width)
    # arrow head
    import math
    angle = math.atan2(y2 - y1, x2 - x1)
    ah = 10
    p1 = (x2 - ah * math.cos(angle - math.pi / 7), y2 - ah * math.sin(angle - math.pi / 7))
    p2 = (x2 - ah * math.cos(angle + math.pi / 7), y2 - ah * math.sin(angle + math.pi / 7))
    draw.polygon([(x2, y2), p1, p2], fill=color)


def arrow_label(draw, x, y, text, color, fonts):
    bbox = draw.textbbox((0, 0), text, font=fonts["arrow"])
    w = bbox[2] - bbox[0] + 10
    h = bbox[3] - bbox[1] + 6
    rounded_rect(draw, (x - w // 2, y - h // 2, x + w // 2, y + h // 2), 6, fill=BG_BOT, outline=color, width=1)
    draw.text((x - (bbox[2] - bbox[0]) // 2, y - (bbox[3] - bbox[1]) // 2 - 1), text, font=fonts["arrow"], fill=color)


def region_box(draw, x, y, w, h, title, color, fonts):
    rounded_rect(draw, (x, y, x + w, y + h), 14, fill=(CARD[0], CARD[1], CARD[2]), outline=color, width=2)
    # header bar
    rounded_rect(draw, (x, y, x + w, y + 28), 14, fill=color)
    draw.rectangle((x, y + 14, x + w, y + 28), fill=color)
    draw.text((x + 14, y + 6), title, font=fonts["region"], fill=BG_TOP)


def main() -> None:
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)
    vertical_gradient(draw)

    fonts = {
        "title": load_font(30, bold=True),
        "subtitle": load_font(15),
        "badge": load_font(15, bold=True),
        "region": load_font(13, bold=True),
        "label": load_font(14, bold=True),
        "sub": load_font(11),
        "icon": load_font(14, bold=True),
        "arrow": load_font(10, bold=True),
        "footer": load_font(11),
    }

    # ----- Top bar -----
    draw.text((40, 26), "AI-Powered Log Analysis & Anomaly Detection", font=fonts["title"], fill=WHITE)
    draw.text((40, 64), "Fluentd  →  OpenSearch  →  LangChain + GPT-4o-mini  →  Grafana", font=fonts["subtitle"], fill=GREY)

    # Day badge
    bx, by = W - 170, 30
    rounded_rect(draw, (bx, by, bx + 130, by + 36), 8, fill=ACCENT)
    draw.text((bx + 22, by + 8), "DAY 03 / 60", font=fonts["badge"], fill=BG_TOP)

    # ----- Region: EKS Cluster -----
    region_box(draw, 30, 105, 760, 470, "EKS CLUSTER (us-east-1)  ●  3 AZs", ACCENT, fonts)

    # row 1: workloads
    component_box(draw, 60, 150, 220, 60, "Microservices", "50 services / JSON stdout", BLUE, "λ", fonts)
    component_box(draw, 310, 150, 220, 60, "Fluentd DaemonSet", "K8s metadata + JSON parse", GREEN, "→", fonts)
    component_box(draw, 560, 150, 210, 60, "OTel Collector", "OTLP traces + metrics", PURPLE, "◆", fonts)

    arrow(draw, 280, 180, 310, 180, GREY, 2)
    arrow_label(draw, 295, 168, "stdout", GREY, fonts)

    # row 2: analyzer
    component_box(draw, 60, 250, 250, 60, "AI Analyzer", "FastAPI + LangChain", ACCENT, "AI", fonts)
    component_box(draw, 340, 250, 200, 60, "Prometheus", "Metrics scrape", RED, "P", fonts)
    component_box(draw, 570, 250, 200, 60, "Grafana", "Dashboards + alerts", YELLOW, "G", fonts)

    arrow(draw, 310, 280, 340, 280, GREY, 2)
    arrow(draw, 540, 280, 570, 280, GREY, 2)

    # row 3: log generator + alerts
    component_box(draw, 60, 350, 250, 60, "Log Generator", "Demo workload + spikes", BLUE, "L", fonts)
    component_box(draw, 340, 350, 200, 60, "Alertmanager", "Slack / PagerDuty", RED, "!", fonts)
    component_box(draw, 570, 350, 200, 60, "Tempo", "Distributed traces", PURPLE, "T", fonts)

    arrow(draw, 340, 380, 310, 380, GREY, 2)

    # row 4: outcome metrics
    rounded_rect(draw, (60, 440, 770, 555), 12, fill=BG_BOT, outline=ACCENT_DIM, width=2)
    draw.text((78, 452), "OUTCOMES", font=fonts["region"], fill=ACCENT)
    metrics = [
        ("MTTR", "4h → 35m", GREEN),
        ("Detection", "< 60s", BLUE),
        ("False positives", "< 5%", YELLOW),
        ("Cost vs Datadog", "− 73 %", PURPLE),
    ]
    for i, (k, v, c) in enumerate(metrics):
        x = 78 + i * 175
        rounded_rect(draw, (x, 480, x + 160, 545), 10, fill=CARD, outline=c, width=2)
        draw.text((x + 14, 488), k, font=fonts["sub"], fill=GREY)
        draw.text((x + 14, 508), v, font=fonts["label"], fill=WHITE)

    # ----- Right column: external -----
    region_box(draw, 810, 105, 360, 470, "AWS  +  EXTERNAL", PURPLE, fonts)

    db_component(draw, 830, 150, 320, 70, "AWS OpenSearch", "3 × r6g.large  ●  multi-AZ", ACCENT, fonts)
    component_box(draw, 830, 240, 320, 70, "OpenAI gpt-4o-mini", "Root-cause hypothesis", GREEN, "✦", fonts)
    component_box(draw, 830, 330, 320, 70, "Secrets Manager", "OpenAI key + ES creds", YELLOW, "K", fonts)
    component_box(draw, 830, 420, 320, 70, "GitHub Actions", "OIDC → AWS  ●  GHCR images", BLUE, "Y", fonts)

    # arrows from analyzer/fluentd to external
    arrow(draw, 540, 180, 830, 180, GREEN, 2)
    arrow_label(draw, 685, 168, "ship logs", GREEN, fonts)
    arrow(draw, 310, 280, 830, 270, ACCENT, 2)
    arrow_label(draw, 570, 256, "search + aggs", ACCENT, fonts)
    arrow(draw, 310, 280, 830, 265, GREEN, 2, dashed=True)
    arrow(draw, 215, 250, 830, 265, GREEN, 2, dashed=True)
    arrow_label(draw, 580, 240, "LLM call", GREEN, fonts)

    # ----- Bottom bar -----
    rounded_rect(draw, (0, H - 36, W, H), 0, fill=(10, 13, 18))
    draw.text((28, H - 26), "Maharshi Pathak  •  DevOps & Cloud Engineering  •  github.com/maharshi97", font=fonts["footer"], fill=GREY)
    draw.text((W - 220, H - 26), "60-Day Challenge  •  Day 03", font=fonts["footer"], fill=ACCENT)

    out = Path(__file__).parent / "linkedin-post-image.png"
    img.save(out, format="PNG", optimize=True)
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
