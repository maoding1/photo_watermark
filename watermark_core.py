"""Core watermarking utilities shared by CLI and GUI."""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageColor, ExifTags

SUPPORTED_INPUT_FORMATS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
SUPPORTED_OUTPUT_FORMATS = {"JPEG", "PNG"}
DEFAULT_MARGIN = 24

_GRID_POSITIONS = {
    0: ("left", "top"),
    1: ("center", "top"),
    2: ("right", "top"),
    3: ("left", "middle"),
    4: ("center", "middle"),
    5: ("right", "middle"),
    6: ("left", "bottom"),
    7: ("center", "bottom"),
    8: ("right", "bottom"),
}


def _resolve_font(font_path: Optional[str], font_size: int) -> ImageFont.FreeTypeFont:
    """Return a truetype font, falling back to default if necessary."""
    candidates: Iterable[Optional[str]] = (
        font_path,
        "arial.ttf",
        "Arial.ttf",
        "simhei.ttf",
        "SimHei.ttf",
    )

    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ImageFont.truetype(candidate, font_size)
        except OSError:
            continue
    return ImageFont.load_default()


@dataclass
class ManualPosition:
    """Relative top-left position for manual placement."""

    x_ratio: float = 0.5
    y_ratio: float = 0.5

    def clamp(self) -> "ManualPosition":
        self.x_ratio = max(0.0, min(1.0, self.x_ratio))
        self.y_ratio = max(0.0, min(1.0, self.y_ratio))
        return self


@dataclass
class WatermarkSettings:
    text: str = ""
    font_path: Optional[str] = None
    font_size: int = 36
    color: str = "#FFFFFF"
    opacity: float = 0.8
    grid_index: int = 8
    use_grid: bool = True
    manual_position: ManualPosition = field(default_factory=ManualPosition)

    def serialize(self) -> Dict:
        data = asdict(self)
        data["manual_position"] = asdict(self.manual_position)
        return data

    @classmethod
    def deserialize(cls, payload: Dict) -> "WatermarkSettings":
        mp = payload.get("manual_position", {})
        manual = ManualPosition(mp.get("x_ratio", 0.5), mp.get("y_ratio", 0.5)).clamp()
        return cls(
            text=payload.get("text", ""),
            font_path=payload.get("font_path"),
            font_size=int(payload.get("font_size", 36)),
            color=payload.get("color", "#FFFFFF"),
            opacity=float(payload.get("opacity", 0.8)),
            grid_index=int(payload.get("grid_index", 8)),
            use_grid=bool(payload.get("use_grid", True)),
            manual_position=manual,
        )

    def copy(self) -> "WatermarkSettings":
        return WatermarkSettings.deserialize(self.serialize())


class WatermarkProcessor:
    """Render watermarks onto PIL images."""

    def __init__(self) -> None:
        self._font_cache: Dict[Tuple[Optional[str], int], ImageFont.ImageFont] = {}

    def get_font(self, font_path: Optional[str], font_size: int) -> ImageFont.ImageFont:
        key = (font_path, font_size)
        if key not in self._font_cache:
            self._font_cache[key] = _resolve_font(font_path, font_size)
        return self._font_cache[key]

    def calculate_text_bbox(self, settings: WatermarkSettings) -> Tuple[int, int]:
        font = self.get_font(settings.font_path, settings.font_size)
        dummy = Image.new("RGB", (10, 10))
        draw = ImageDraw.Draw(dummy)
        bbox = draw.textbbox((0, 0), settings.text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def render(
        self,
        base_image: Image.Image,
        settings: WatermarkSettings,
    ) -> Image.Image:
        if not settings.text:
            return base_image.copy()

        image = base_image.convert("RGBA")
        text_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(text_layer)

        font = self.get_font(settings.font_path, settings.font_size)
        text_width, text_height = self.calculate_text_bbox(settings)
        x, y = self.calculate_position(image.size, (text_width, text_height), settings)

        rgba = self._color_with_opacity(settings.color, settings.opacity)
        draw.text((x, y), settings.text, font=font, fill=rgba)

        composed = Image.alpha_composite(image, text_layer)
        return composed.convert(base_image.mode)

    def calculate_position(
        self,
        image_size: Tuple[int, int],
        text_size: Tuple[int, int],
        settings: WatermarkSettings,
    ) -> Tuple[int, int]:
        return self._calculate_position(image_size, text_size, settings)

    def _calculate_position(
        self,
        image_size: Tuple[int, int],
        text_size: Tuple[int, int],
        settings: WatermarkSettings,
    ) -> Tuple[int, int]:
        width, height = image_size
        text_w, text_h = text_size

        margin = DEFAULT_MARGIN

        if settings.use_grid:
            h_align, v_align = _GRID_POSITIONS.get(settings.grid_index, ("right", "bottom"))
            if h_align == "left":
                x = margin
            elif h_align == "center":
                x = (width - text_w) // 2
            else:  # right
                x = width - text_w - margin

            if v_align == "top":
                y = margin
            elif v_align == "middle":
                y = (height - text_h) // 2
            else:  # bottom
                y = height - text_h - margin
            return max(0, x), max(0, y)

        manual = settings.manual_position.clamp()
        x = int(manual.x_ratio * width)
        y = int(manual.y_ratio * height)
        return max(0, min(width - text_w, x)), max(0, min(height - text_h, y))

    @staticmethod
    def _color_with_opacity(color: str, opacity: float) -> Tuple[int, int, int, int]:
        rgba = ImageColor.getrgb(color)
        alpha = int(max(0.0, min(1.0, opacity)) * 255)
        if len(rgba) == 3:
            return rgba + (alpha,)
        return rgba[:3] + (alpha,)


def extract_exif_date(image_path: Path) -> Optional[str]:
    try:
        with Image.open(image_path) as img:
            exif_data = img.getexif()
            if not exif_data:
                return None
            for tag, value in exif_data.items():
                tag_name = ExifTags.TAGS.get(tag, tag)
                if tag_name == "DateTime":
                    return str(value)
    except Exception:
        return None
    return None


def load_image(path: Path) -> Image.Image:
    image = Image.open(path)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA")
    return image