"""Karaoke-style captions as an ASS subtitle file (burned in by ffmpeg/libass)."""
import os
from pathlib import Path

# ASS colours are &HAABBGGRR
WHITE, GOLD, GREEN, PINK, BLACK = "&H00FFFFFF", "&H0000C8FF", "&H0078FF00", "&H006D4DFF", "&H00000000"

STYLES = {
    # name: highlight colour, uppercase, highlight scale %, box background
    "karaoke": dict(hi=GOLD, upper=True, scale=112, box=False),
    "pop": dict(hi=GREEN, upper=True, scale=125, box=False),
    "hype": dict(hi=PINK, upper=True, scale=118, box=True),
    "clean": dict(hi=GOLD, upper=False, scale=100, box=False),
}
FONT = os.getenv("CAPTION_FONT", "Arial")


def _t(sec: float) -> str:
    sec = max(sec, 0)
    cs = int(round(sec * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _esc(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_words(words: list, max_words: int, max_chars: int) -> list:
    groups, cur = [], []
    for w in words:
        chars = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
        if cur and (len(cur) >= max_words or chars > max_chars or w["start"] - cur[-1]["end"] > 0.6
                    or cur[-1]["w"].endswith((".", "?", "!"))):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def build_ass(words: list, clip_start: float, clip_end: float, out_size: tuple, style: str, path: Path) -> Path:
    cfg = STYLES.get(style, STYLES["karaoke"])
    tw, th = out_size
    vertical = th > tw
    font_size = int(tw * (0.074 if vertical else 0.06))
    margin_v = int(th * (0.24 if vertical else 0.07))
    max_chars = 16 if vertical else 26
    border = (f"BorderStyle=3,Outline=14,OutlineColour={BLACK.replace('&H00', '&H64')},Shadow=0" if cfg["box"]
              else "BorderStyle=1,Outline=7,Shadow=3")

    # words inside the clip, with times relative to the clip start
    rel = []
    for w in words:
        if w["start"] >= clip_start - 0.05 and w["start"] < clip_end:
            rel.append({"w": w["w"].upper() if cfg["upper"] else w["w"],
                        "start": max(w["start"] - clip_start, 0), "end": min(w["end"], clip_end) - clip_start})

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {tw}
PlayResY: {th}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Cap,{FONT},{font_size},{WHITE},{WHITE},{BLACK},&H80000000,-1,0,0,0,100,100,0,0,{1 if not cfg['box'] else 3},7,3,2,60,60,{margin_v},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = []
    groups = group_words(rel, max_words=3 if vertical else 5, max_chars=max_chars)
    for gi, g in enumerate(groups):
        group_end = g[-1]["end"] + 0.12
        if gi + 1 < len(groups):
            group_end = min(group_end, groups[gi + 1][0]["start"])
        for i, w in enumerate(g):
            s = w["start"]
            e = g[i + 1]["start"] if i + 1 < len(g) else group_end
            if e - s < 0.04:
                continue
            parts = []
            for j, x in enumerate(g):
                t = _esc(x["w"])
                if j == i:
                    parts.append(f"{{\\c{cfg['hi']}\\fscx{cfg['scale']}\\fscy{cfg['scale']}}}{t}{{\\r}}")
                else:
                    parts.append(t)
            lines.append(f"Dialogue: 0,{_t(s)},{_t(e)},Cap,,0,0,0,,{' '.join(parts)}")
    Path(path).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return Path(path)
