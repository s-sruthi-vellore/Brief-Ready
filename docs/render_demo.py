"""Render an illustrated MP4 walkthrough using actual local analysis results.

Install docs/demo-requirements.txt in the project virtual environment first.
Run from the repository root with Python 3.12 or newer.
"""

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import EXAMPLE_TEXT
from app.services.ai_extractor import LocalExtractor
from app.services.quote_checker import build_analysis

WIDTH, HEIGHT, FPS, SECONDS = 1280, 720, 15, 21
REPLY = "Launch in two months. Budget $5,000. We will provide photos. You will write text content. The site has 5 pages. Follow brand guidelines."
BG, INK, MUTED = "#f3f6f2", "#20362f", "#61726b"
GREEN, DARK, LINE = "#17684f", "#104c3b", "#dce5de"
MINT, AMBER, SLATE = "#e6f4e9", "#fff3dc", "#edf1f2"


def font(size, bold=False):
    names = (["segoeuib.ttf", "DejaVuSans-Bold.ttf"] if bold else ["segoeui.ttf", "DejaVuSans.ttf"])
    for name in names:
        for directory in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path("/usr/share/fonts/truetype/dejavu")):
            try:
                return ImageFont.truetype(str(directory / name), size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


FONTS = {(size, bold): font(size, bold) for size in (12, 14, 16, 18, 20, 24, 30, 38) for bold in (False, True)}


def label(draw, xy, text, size=16, color=INK, bold=False):
    draw.text(xy, text, font=FONTS[size, bold], fill=color)


def box(draw, bounds, fill="white", outline=LINE, radius=14):
    draw.rounded_rectangle(bounds, radius=radius, fill=fill, outline=outline, width=1)


def wrapped(draw, xy, text, width, size=16, color=INK, line_height=24):
    x, y = xy
    line = ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if line and draw.textlength(trial, font=FONTS[size, False]) > width:
            label(draw, (x, y), line, size, color)
            y += line_height
            line = word
        else:
            line = trial
    if line:
        label(draw, (x, y), line, size, color)
    return y + line_height


def analysis(reply=""):
    extractor = LocalExtractor()
    return build_analysis(EXAMPLE_TEXT, reply, "web", extractor.extract(EXAMPLE_TEXT, "web"),
                          extractor.extract(reply, "web") if reply else [], {})


def frame(second, initial, updated):
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 60), fill="white")
    draw.line((0, 59, WIDTH, 59), fill=LINE, width=1)
    box(draw, (42, 13, 79, 48), DARK, DARK, 9)
    label(draw, (51, 19), "B", 20, "white", True)
    label(draw, (88, 15), "BriefReady.", 24, INK, True)
    label(draw, (260, 21), "Brief workspace", 14, MUTED)
    label(draw, (1008, 22), "Illustrated walkthrough", 14, MUTED)
    label(draw, (44, 76), "PROJECT DISCOVERY", 12, GREEN, True)
    label(draw, (42, 95), "Turn requests into clear briefs.", 38, INK, True)
    label(draw, (44, 148), "Capture the client’s words, review evidence, and resolve the gaps.", 16, MUTED)

    box(draw, (42, 187, 486, 597))
    label(draw, (62, 203), "01 / CAPTURE", 12, GREEN, True)
    label(draw, (62, 222), "Client request", 24, INK, True)
    label(draw, (62, 262), "Project type", 14, MUTED, True)
    box(draw, (62, 284, 465, 321), BG, LINE, 8)
    label(draw, (75, 291), "Web project", 16)
    label(draw, (62, 337), "Original client message", 14, MUTED, True)
    box(draw, (62, 359, 465, 515), "#fbfcfa", LINE, 9)
    visible_text = EXAMPLE_TEXT[:min(len(EXAMPLE_TEXT), int(max(0, second - .3) * 32))]
    wrapped(draw, (75, 372), visible_text, 375, 16, INK, 23)
    box(draw, (62, 534, 465, 575), DARK, DARK, 9)
    label(draw, (190, 543), "Analyse request", 16, "white", True)

    box(draw, (503, 187, 1238, 597))
    label(draw, (524, 203), "02 / REVIEW", 12, GREEN, True)
    label(draw, (524, 222), "Brief review", 24, INK, True)
    if second < 4:
        box(draw, (524, 272, 1216, 355), MINT, "#cce5d1", 10)
        label(draw, (544, 292), "Ready to analyse the pasted message", 18, DARK, True)
    else:
        result = updated if second >= 16 else initial
        count = result.readiness.confirmed
        box(draw, (524, 261, 1216, 329), MINT, "#cce5d1", 10)
        label(draw, (539, 270), "BRIEF READINESS", 12, GREEN, True)
        label(draw, (539, 289), f"{count} of {result.readiness.total} fields confirmed", 20, DARK, True)
        if second < 10:
            rows = [("Confirmed", result.confirmed[0], MINT), ("Confirmed", result.confirmed[1], MINT),
                    ("Unclear", result.unclear[-1], AMBER), ("Missing", result.missing[0], SLATE)]
        elif second < 16:
            rows = [("Question", q, AMBER) for q in result.questions[:3]]
        else:
            rows = [("Confirmed", item, MINT) for item in result.confirmed[:4]]
        y = 340
        for state, item, fill in rows:
            box(draw, (524, y, 1216, y + 55), "#ffffff", LINE, 8)
            box(draw, (534, y + 10, 635, y + 42), fill, fill, 8)
            label(draw, (543, y + 16), state, 14, DARK, True)
            title = getattr(item, "label", "")
            value = getattr(item, "value", "") or getattr(item, "text", "") or "Not specified"
            if state == "Missing":
                value = "Not specified"
            label(draw, (651, y + 5), title, 12, MUTED, True)
            label(draw, (651, y + 22), value[:63], 16, INK)
            y += 60

    if 10 <= second < 16:
        box(draw, (42, 607, 1238, 655), "#e8f3e9", "#cce5d1", 9)
        label(draw, (58, 619), "Copy questions  ✓" if second >= 13 else "Prioritized questions are ready to copy", 16, DARK, True)
    if 16 <= second:
        box(draw, (42, 607, 1238, 655), "#f0ecf9", "#ded5ef", 9)
        label(draw, (58, 619), "Client reply", 16, "#574b79", True)
        label(draw, (170, 619), "Launch in two months. Budget $5,000. …", 16, INK)
    captions = [
        (4, "1 / 4  Paste the client’s original wording."),
        (10, "2 / 4  Review confirmed, unclear, and missing requirements."),
        (16, "3 / 4  Copy prioritized questions for the client."),
        (21, "4 / 4  Re-analyse the reply and review updated fields."),
    ]
    caption = next(text for end, text in captions if second < end)
    label(draw, (44, 673), caption, 16, DARK, True)
    draw.rectangle((0, 711, int(WIDTH * (second + 1 / FPS) / SECONDS), 719), fill=GREEN)
    return image


def main():
    initial, updated = analysis(), analysis(REPLY)
    destination = ROOT / "docs" / "briefready_walkthrough.mp4"
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast",
               "-crf", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destination)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        for index in range(FPS * SECONDS):
            process.stdin.write(frame(index / FPS, initial, updated).tobytes())
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError("Video rendering failed.")
    print(destination)


if __name__ == "__main__":
    main()
