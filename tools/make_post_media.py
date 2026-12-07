# -*- coding: utf-8 -*-
"""为新增的 9 篇博客生成配图（中英各一张）与演示视频（中英各一段）。

素材全部来自真实界面截图，不生成假图：
  中文  ← store/screenshots/screenshot-0X-*-zh.png（1092x613，中文界面）
  英文  ← assets/img/shot-*.png（1920x1080）与 screenshots/42x_v134_en_*.png（英文界面）

每段视频取同一语言下的两个面板做缓慢推近 + 交叉溶解，无声无字幕，语言中立。
推近前先在四周补边，缩放只吃掉补边，不会裁掉界面内容。

输出：
  assets/img/blog/<slug>-zh.png / <slug>-en.png
  assets/video/blog/<slug>-zh.mp4 / <slug>-en.mp4（含 -poster.jpg）

用法：python tools/make_post_media.py [--only slug] [--skip-video]
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMG_OUT = ROOT / "assets" / "img" / "blog"
VID_OUT = ROOT / "assets" / "video" / "blog"

SRC = Path("D:/其他/convert_images")
ZH = SRC / "store" / "screenshots"
EN = ROOT / "assets" / "img"
DEV = SRC / "screenshots"

BATCH_ZH = SRC / "screenshots" / "103_v133_real_batch.png"      # 1938x1168，批处理
PARAMS_ZH = SRC / "screenshots" / "108_v133_real_params_set.png"  # 1366x768，图集打包（已载入素材）
EXPORT_ZH = SRC / "screenshots" / "118_v133_tool_applied.png"     # 1366x768，数据导出引擎
AUDIT_ZH = ZH / "screenshot-01-game-zh.png"                       # 1092x613，资产体检
BATCH_EN, ATLAS_EN = EN / "shot-batch.png", EN / "shot-atlas.png"
TOOLS_EN, TOOLBOX_EN = EN / "shot-tools.png", EN / "shot-toolbox.png"
PIXEL_EN = DEV / "427_v134_en_pixel.png"

# slug -> {lang: (配图源, 裁剪框, 视频第 1 张, 视频第 2 张)}
# 裁剪框 "w:h:x:y"，坐标基于源图原始分辨率；None 表示用整图。
JOBS: dict[str, dict[str, tuple[Path, str | None, Path, Path]]] = {
    "product-image-spec-matrix": {
        "zh": (BATCH_ZH, None, BATCH_ZH, PARAMS_ZH),
        "en": (BATCH_EN, None, BATCH_EN, ATLAS_EN),
    },
    "raw-to-product-photo": {
        "zh": (BATCH_ZH, "760:660:28:150", BATCH_ZH, PARAMS_ZH),
        "en": (BATCH_EN, "760:650:30:140", BATCH_EN, ATLAS_EN),
    },
    "batch-watermark-copyright": {
        "zh": (BATCH_ZH, "700:660:1215:150", BATCH_ZH, PARAMS_ZH),
        "en": (BATCH_EN, "700:650:1210:140", BATCH_EN, ATLAS_EN),
    },
    "responsive-srcset-images": {
        "zh": (BATCH_ZH, "920:150:530:865", BATCH_ZH, EXPORT_ZH),
        "en": (BATCH_EN, "920:170:540:785", BATCH_EN, TOOLS_EN),
    },
    "og-image-batch": {
        "zh": (BATCH_ZH, "1300:180:40:860", BATCH_ZH, PARAMS_ZH),
        "en": (BATCH_EN, "1250:170:30:785", BATCH_EN, ATLAS_EN),
    },
    "batch-naming-and-folders": {
        "zh": (PARAMS_ZH, "820:180:40:835", PARAMS_ZH, BATCH_ZH),
        "en": (BATCH_EN, "760:170:1130:785", ATLAS_EN, BATCH_EN),
    },
    "unpack-atlas-to-sprites": {
        "zh": (EXPORT_ZH, None, EXPORT_ZH, PARAMS_ZH),
        "en": (TOOLBOX_EN, None, TOOLBOX_EN, ATLAS_EN),
    },
    "texture-asset-audit-csv": {
        "zh": (AUDIT_ZH, None, AUDIT_ZH, EXPORT_ZH),
        "en": (TOOLS_EN, None, TOOLS_EN, TOOLBOX_EN),
    },
    "pixel-art-integer-scaling": {
        "zh": (PIXEL_EN, None, AUDIT_ZH, EXPORT_ZH),
        "en": (PIXEL_EN, None, PIXEL_EN, TOOLS_EN),
    },
}


def ffmpeg() -> str:
    """优先用带 xfade / zoompan 的新版 ffmpeg（PATH 上那个 2018 年的构建没有 xfade）。"""
    base = Path("C:/Users/cdljn/AppData/Local/Microsoft/WinGet/Packages")
    for path in sorted(base.glob("Gyan.FFmpeg*/ffmpeg*/bin/ffmpeg.exe")):
        return str(path)
    return "ffmpeg"


FF = ffmpeg()


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(cmd[:5])}...\n{proc.stderr[-900:]}")


def crop(src: Path, box: str | None, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FF, "-y", "-loglevel", "error", "-i", str(src)]
    if box:
        cmd += ["-vf", f"crop={box}"]
    cmd += [str(dest)]
    run(cmd)
    return dest


def video(shot_a: Path, shot_b: Path, dest: Path, half: float = 3.6) -> Path:
    """两个面板各 half 秒缓慢推近（1.00→1.05），0.6s 交叉溶解，1280x720 / 25fps。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    poster = dest.with_name(dest.stem + "-poster.jpg")
    # 先缩到 1216x684 再补边到 1280x720：推近只吃掉补边，界面内容不丢
    prep = ("scale=1216:684:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x0b2135,setsar=1")
    zoom = ("zoompan=z='min(1.0+0.0014*on,1.05)':x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':d={d}:s=1280x720:fps=25")
    frames = int(half * 25)
    graph = (
        f"[0:v]{prep},{zoom.format(d=frames)},trim=duration={half}[a];"
        f"[1:v]{prep},{zoom.format(d=frames)},trim=duration={half}[b];"
        f"[a][b]xfade=transition=fade:duration=0.6:offset={half - 0.6},format=yuv420p[v]"
    )
    run([
        FF, "-y", "-loglevel", "error",
        "-loop", "1", "-t", f"{half}", "-i", str(shot_a),
        "-loop", "1", "-t", f"{half}", "-i", str(shot_b),
        "-filter_complex", graph, "-map", "[v]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "27",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
        str(dest),
    ])
    run([FF, "-y", "-loglevel", "error", "-i", str(dest),
         "-ss", "0.4", "-frames:v", "1", "-q:v", "4", str(poster)])
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--skip-video", action="store_true")
    args = ap.parse_args()

    for slug, langs in JOBS.items():
        if args.only and args.only != slug:
            continue
        for lang, (src, box, v1, v2) in langs.items():
            for path in (src, v1, v2):
                if not path.exists():
                    raise SystemExit(f"missing source: {path}")
            fig = crop(src, box, IMG_OUT / f"{slug}-{lang}.png")
            print(f"figure  {slug}-{lang}: {fig.stat().st_size // 1024} KB")
            if not args.skip_video:
                out = video(v1, v2, VID_OUT / f"{slug}-{lang}.mp4")
                print(f"video   {slug}-{lang}: {out.stat().st_size // 1024} KB")

    print("done")


if __name__ == "__main__":
    main()
