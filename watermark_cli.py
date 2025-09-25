"""Command-line entry point retained for backwards compatibility."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import Dict

from PIL import ImageColor

from watermark_core import (
    SUPPORTED_INPUT_FORMATS,
    SUPPORTED_OUTPUT_FORMATS,
    WatermarkProcessor,
    WatermarkSettings,
    extract_exif_date,
    load_image,
)

logger = logging.getLogger("watermark_cli")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

_GRID_MAPPING: Dict[str, int] = {
    "top-left": 0,
    "top-center": 1,
    "top-right": 2,
    "middle-left": 3,
    "center": 4,
    "middle-right": 5,
    "bottom-left": 6,
    "bottom-center": 7,
    "bottom-right": 8,
}


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="为图片添加文本水印",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input_dir", help="图片目录路径")
    parser.add_argument("--font-size", type=int, default=36, help="水印字体大小")
    parser.add_argument("--color", default="#FFFFFF", help="水印颜色（名称或#RRGGBB）")
    parser.add_argument(
        "--position",
        default="bottom-right",
        choices=list(_GRID_MAPPING.keys()),
        help="水印九宫格位置",
    )
    parser.add_argument(
        "--opacity",
        type=float,
        default=0.8,
        help="水印透明度，范围0-1",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="自定义水印文本；未指定时使用EXIF拍摄时间",
    )
    parser.add_argument(
        "--output-format",
        choices=sorted(SUPPORTED_OUTPUT_FORMATS),
        default="JPEG",
        help="输出图片格式",
    )
    return parser.parse_args()


def normalize_color(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return "#FFFFFF"
    if raw.startswith("#"):
        return raw
    try:
        rgb = ImageColor.getrgb(raw)
        return "#%02X%02X%02X" % rgb[:3]
    except ValueError:
        logger.warning("无法解析颜色 %s，使用白色", raw)
        return "#FFFFFF"


def ensure_output_directory(input_dir: Path) -> Path:
    output_dir = input_dir.parent / f"{input_dir.name}_watermark"
    output_dir.mkdir(exist_ok=True)
    return output_dir


def handle_image(
    processor: WatermarkProcessor,
    image_path: Path,
    output_dir: Path,
    settings: WatermarkSettings,
    output_format: str,
    fallback_text: str,
) -> bool:
    try:
        image = load_image(image_path)
        text = settings.text or fallback_text
        if not text:
            logger.warning("跳过 %s：没有可用水印文本", image_path)
            return False
        render_settings = WatermarkSettings(
            text=text,
            font_path=settings.font_path,
            font_size=settings.font_size,
            color=settings.color,
            opacity=settings.opacity,
            grid_index=settings.grid_index,
            use_grid=True,
        )
        result = processor.render(image, render_settings)
        target = output_dir / image_path.name
        target = target.with_suffix("." + output_format.lower())
        result.save(target, output_format, quality=95)
        logger.info("成功处理 %s", target)
        return True
    except Exception as exc:  # pylint: disable=broad-except
        logger.error("处理图片 %s 失败：%s", image_path, exc)
        return False


def run_cli() -> None:
    args = parse_arguments()
    input_dir = Path(args.input_dir).expanduser().resolve()
    if not input_dir.exists() or not input_dir.is_dir():
        logger.error("输入目录无效：%s", input_dir)
        return

    color = normalize_color(args.color)
    grid_index = _GRID_MAPPING.get(args.position, 8)

    processor = WatermarkProcessor()
    settings = WatermarkSettings(
        text=args.text or "",
        font_size=args.font_size,
        color=color,
        opacity=max(0.0, min(1.0, args.opacity)),
        grid_index=grid_index,
        use_grid=True,
    )

    output_dir = ensure_output_directory(input_dir)

    success = 0
    failure = 0
    files = sorted(p for p in input_dir.iterdir() if p.suffix.lower() in SUPPORTED_INPUT_FORMATS)

    if not files:
        logger.error("目录 %s 中没有找到支持的图片文件", input_dir)
        return

    for image_path in files:
        fallback_text = args.text
        if not fallback_text:
            exif_value = extract_exif_date(image_path)
            if exif_value:
                fallback_text = exif_value.split(" ")[0].replace(":", "-")
        if handle_image(processor, image_path, output_dir, settings, args.output_format, fallback_text or ""):
            success += 1
        else:
            failure += 1

    logger.info("处理完成：成功 %s 张，失败 %s 张", success, failure)


if __name__ == "__main__":
    run_cli()
