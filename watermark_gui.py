#!/usr/bin/env python3
"""PyQt6 desktop application for managing text watermarks on photos."""

from __future__ import annotations

import argparse
import atexit
import faulthandler
import io
import logging
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image
from PIL.ImageQt import ImageQt

from PyQt6.QtCore import QPointF, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QGuiApplication,
    QIcon,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
)

from watermark_core import (
    SUPPORTED_INPUT_FORMATS,
    SUPPORTED_OUTPUT_FORMATS,
    ManualPosition,
    WatermarkProcessor,
    WatermarkSettings,
    extract_exif_date,
    load_image,
)
from templates import TemplateRecord, TemplateStore

MAX_PREVIEW_DIMENSION = 1280
THUMBNAIL_SIZE = 96
OUTPUT_EXTENSION_MAP = {"JPEG": ".jpg", "PNG": ".png"}
GRID_LABELS = {
    0: "左上",
    1: "上中",
    2: "右上",
    3: "左中",
    4: "中心",
    5: "右中",
    6: "左下",
    7: "下中",
    8: "右下",
}

try:
    RESAMPLING = Image.Resampling.LANCZOS
except AttributeError:  # Pillow < 9
    RESAMPLING = Image.ANTIALIAS  # type: ignore[attr-defined]


APP_DIR = Path.home() / ".photo_watermark"
APP_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = APP_DIR / "app.log"

logger = logging.getLogger("photo_watermark.gui")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

_faultlog_stream = None
try:
    _faultlog_stream = open(LOG_FILE, "a", encoding="utf-8")
    if not faulthandler.is_enabled():
        faulthandler.enable(_faultlog_stream, all_threads=True)
except OSError as exc:
    logger.warning("Failed to enable faulthandler: %s", exc)


def _close_faultlog_stream() -> None:
    global _faultlog_stream
    if _faultlog_stream is not None:
        try:
            _faultlog_stream.close()
        except Exception:
            pass
        _faultlog_stream = None


atexit.register(_close_faultlog_stream)


@dataclass
class ImageRecord:
    path: Path
    original: Image.Image
    preview: Image.Image
    thumbnail: QPixmap
    exif_datetime: Optional[str]

    @classmethod
    def from_path(cls, path: Path) -> "ImageRecord":
        original = load_image(path).copy()
        preview = original.copy()
        if max(preview.size) > MAX_PREVIEW_DIMENSION:
            ratio = MAX_PREVIEW_DIMENSION / max(preview.size)
            new_size = (int(preview.width * ratio), int(preview.height * ratio))
            preview = preview.resize(new_size, RESAMPLING)
        thumb_image = original.copy()
        thumb_image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE), RESAMPLING)
        thumbnail = QPixmap.fromImage(ImageQt(thumb_image))
        exif_datetime = extract_exif_date(path)
        return cls(
            path=path,
            original=original,
            preview=preview,
            thumbnail=thumbnail,
            exif_datetime=exif_datetime,
        )


class ImageListWidget(QListWidget):
    filesDropped = pyqtSignal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setIconSize(QSize(THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            super().dropEvent(event)
            return
        paths: List[Path] = []
        for url in event.mimeData().urls():
            local_path = Path(url.toLocalFile())
            if not local_path.exists():
                continue
            if local_path.is_dir():
                for file in local_path.rglob("*"):
                    if file.suffix.lower() in SUPPORTED_INPUT_FORMATS:
                        paths.append(file)
            elif local_path.suffix.lower() in SUPPORTED_INPUT_FORMATS:
                paths.append(local_path)
        if paths:
            self.filesDropped.emit(paths)
        event.acceptProposedAction()


class PreviewCanvas(QWidget):
    manualPositionChanged = pyqtSignal(float, float)

    def __init__(self, processor: WatermarkProcessor, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.processor = processor
        self.base_image: Optional[Image.Image] = None
        self.settings = WatermarkSettings()
        self.preview_pixmap: Optional[QPixmap] = None
        self.text_position: Tuple[int, int] = (0, 0)
        self.text_size: Tuple[int, int] = (0, 0)
        self.last_draw_rect: Optional[QRect] = None
        self.drag_active = False
        self.drag_offset = QPointF()
        self._last_watermarked: Optional[Image.Image] = None
        self._last_qimage: Optional[QImage] = None
        self._last_qimage_bytes: Optional[bytes] = None
        self.setMinimumSize(520, 400)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_content(self, image: Optional[Image.Image], settings: WatermarkSettings) -> None:
        self.base_image = image.copy() if image else None
        self.settings = settings.copy()
        self._render_pixmap()

    def update_settings(self, settings: WatermarkSettings) -> None:
        self.settings = settings.copy()
        self._render_pixmap()

    def clear(self) -> None:
        self.base_image = None
        self.preview_pixmap = None
        self._last_watermarked = None
        self._last_qimage = None
        self._last_qimage_bytes = None
        self.update()

    def _render_pixmap(self) -> None:
        if not self.base_image:
            self.preview_pixmap = None
            self._last_watermarked = None
            self._last_qimage = None
            self.update()
            return
        watermarked = self.processor.render(self.base_image, self.settings)
        self.text_size = self.processor.calculate_text_bbox(self.settings)
        self.text_position = self.processor.calculate_position(
            self.base_image.size, self.text_size, self.settings
        )
        self._last_watermarked = watermarked
        buffer = io.BytesIO()
        watermarked.save(buffer, format="PNG")
        self._last_qimage_bytes = buffer.getvalue()
        qimage = QImage.fromData(self._last_qimage_bytes, "PNG")
        self._last_qimage = qimage
        self.preview_pixmap = QPixmap.fromImage(qimage)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(30, 30, 30))
        if not self.preview_pixmap:
            return
        pixmap = self.preview_pixmap
        scaled = pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        target_rect = QRect(x, y, scaled.width(), scaled.height())
        painter.drawPixmap(target_rect, scaled)
        self.last_draw_rect = target_rect

        if self.settings.text:
            scale_x = scaled.width() / pixmap.width()
            scale_y = scaled.height() / pixmap.height()
            rect_x = x + int(self.text_position[0] * scale_x)
            rect_y = y + int(self.text_position[1] * scale_y)
            rect_w = int(self.text_size[0] * scale_x)
            rect_h = int(self.text_size[1] * scale_y)
            painter.setPen(QColor(255, 255, 255, 180))
            painter.drawRect(rect_x, rect_y, rect_w, rect_h)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self.preview_pixmap:
            return
        if not self.settings.text:
            return
        image_point = self._widget_to_image(event.position())
        if image_point is None:
            return
        tx, ty = self.text_position
        tw, th = self.text_size
        if tx <= image_point.x() <= tx + tw and ty <= image_point.y() <= ty + th:
            if self.settings.use_grid:
                self.settings.use_grid = False
                width = max(1, self.preview_pixmap.width())
                height = max(1, self.preview_pixmap.height())
                ratio_x = tx / width
                ratio_y = ty / height
                self.manualPositionChanged.emit(ratio_x, ratio_y)
            self.drag_active = True
            self.drag_offset = QPointF(image_point.x() - tx, image_point.y() - ty)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self.drag_active or not self.preview_pixmap:
            return
        image_point = self._widget_to_image(event.position())
        if image_point is None:
            return
        new_x = image_point.x() - self.drag_offset.x()
        new_y = image_point.y() - self.drag_offset.y()
        width = self.preview_pixmap.width()
        height = self.preview_pixmap.height()
        text_w, text_h = self.text_size
        new_x = max(0.0, min(width - text_w, new_x))
        new_y = max(0.0, min(height - text_h, new_y))
        ratio_x = new_x / max(1, width)
        ratio_y = new_y / max(1, height)
        if self.settings.use_grid:
            self.settings.use_grid = False
        self.manualPositionChanged.emit(ratio_x, ratio_y)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.drag_active:
            self.drag_active = False
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _widget_to_image(self, point: QPointF) -> Optional[QPointF]:
        if not self.preview_pixmap or not self.last_draw_rect:
            return None
        rect = self.last_draw_rect
        if not rect.contains(point.toPoint()):
            return None
        relative_x = (point.x() - rect.x()) / max(1, rect.width())
        relative_y = (point.y() - rect.y()) / max(1, rect.height())
        image_x = relative_x * self.preview_pixmap.width()
        image_y = relative_y * self.preview_pixmap.height()
        return QPointF(image_x, image_y)


def install_exception_hook() -> None:
    original_hook = sys.excepthook

    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            original_hook(exc_type, exc_value, exc_traceback)
            return
        message = "".join(
            traceback.format_exception(exc_type, exc_value, exc_traceback)
        )
        logger.error("Unhandled exception:\n%s", message)
        app = QApplication.instance()
        if app is not None:
            try:
                QMessageBox.critical(
                    None,
                    "程序错误",
                    (
                        f"应用遇到未处理异常：\n{exc_value}\n\n"
                        f"详细日志已写入：{LOG_FILE}"
                    ),
                )
            except Exception:
                pass
        else:
            original_hook(exc_type, exc_value, exc_traceback)

    sys.excepthook = handle_exception


def discover_system_fonts(limit: int = 60) -> List[Tuple[str, str]]:
    candidates: List[Path] = []
    font_dirs = [
        Path("C:/Windows/Fonts"),
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts"),
        Path("/usr/share/fonts"),
        Path.home() / ".fonts",
    ]
    seen: Dict[str, Path] = {}
    for directory in font_dirs:
        if not directory.exists():
            continue
        try:
            fonts = list(directory.rglob("*.ttf"))
        except PermissionError:
            continue
        for font_path in fonts:
            name = font_path.stem
            if name.lower() not in seen:
                seen[name.lower()] = font_path
                candidates.append(font_path)
            if len(candidates) >= limit:
                break
        if len(candidates) >= limit:
            break
    candidates.sort(key=lambda p: p.stem.lower())
    return [(path.stem, str(path)) for path in candidates]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("图片水印工具")
        screen = QGuiApplication.primaryScreen()
        default_width = 1200
        default_height = 780
        if screen:
            available = screen.availableGeometry()
            default_width = int(min(available.width() * 0.85, default_width))
            default_height = int(min(available.height() * 0.9, default_height))
        self.resize(default_width, default_height)
        self.setMinimumSize(960, 640)
        self.setStyleSheet(
            """
            QPushButton {
                padding: 6px 14px;
                min-height: 34px;
            }
            QGroupBox {
                font-weight: bold;
            }
            """
        )

        self.processor = WatermarkProcessor()
        self.template_store = TemplateStore()
        self.settings = self.template_store.load_last_settings() or WatermarkSettings()
        default_template = self.template_store.get_default_template()
        if default_template and not self.settings.text:
            self.settings = default_template.settings.copy()

        self.records: List[ImageRecord] = []
        self.templates: List[TemplateRecord] = []
        self.current_index: Optional[int] = None
        self.available_fonts = discover_system_fonts()

        self._init_ui()
        self._load_templates()
        self._update_controls_from_settings()
        self._apply_settings_change()
        self.statusBar().showMessage("准备就绪")

    def _style_button(self, button: QPushButton, expand: bool = True) -> None:
        policy = QSizePolicy.Policy.Expanding if expand else QSizePolicy.Policy.Preferred
        button.setSizePolicy(policy, QSizePolicy.Policy.Fixed)
        button.setMinimumHeight(34)

    # region UI Initialization
    def _init_ui(self) -> None:
        toolbar = QToolBar("主工具栏")
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)

        add_files_action = QAction("添加图片", self)
        add_files_action.triggered.connect(self.pick_images)
        toolbar.addAction(add_files_action)

        add_folder_action = QAction("添加文件夹", self)
        add_folder_action.triggered.connect(self.pick_folder)
        toolbar.addAction(add_folder_action)

        clear_action = QAction("清空列表", self)
        clear_action.triggered.connect(self.clear_images)
        toolbar.addAction(clear_action)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter = splitter
        self.setCentralWidget(splitter)

        self.image_list = ImageListWidget()
        self.image_list.filesDropped.connect(self.add_image_paths)
        self.image_list.currentRowChanged.connect(self._on_selection_changed)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.addWidget(QLabel("图片列表"))
        left_layout.addWidget(self.image_list)
        left_panel.setMinimumWidth(140)
        left_panel.setMaximumWidth(200)
        splitter.addWidget(left_panel)

        right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.right_splitter = right_splitter
        splitter.addWidget(right_splitter)

        preview_container = QWidget()
        preview_layout = QVBoxLayout(preview_container)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(4)
        self.preview_canvas = PreviewCanvas(self.processor)
        self.preview_canvas.setMinimumHeight(280)
        self.preview_canvas.setMaximumHeight(460)
        self.preview_canvas.manualPositionChanged.connect(self._on_manual_position_changed)
        preview_layout.addWidget(self.preview_canvas)
        self.image_info_label = QLabel("拖入图片开始编辑")
        self.image_info_label.setStyleSheet("color: #bbbbbb; padding: 6px 4px;")
        preview_layout.addWidget(self.image_info_label)
        right_splitter.addWidget(preview_container)

        control_panel = QWidget()
        control_panel.setMinimumWidth(460)
        control_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        control_layout = QVBoxLayout(control_panel)
        control_layout.setContentsMargins(8, 8, 8, 8)
        control_layout.setSpacing(12)
        control_layout.addWidget(self._build_text_group())
        control_layout.addWidget(self._build_position_group())
        control_layout.addWidget(self._build_export_group())
        control_layout.addWidget(self._build_template_group())
        control_layout.addStretch()

        control_scroll = QScrollArea()
        control_scroll.setWidgetResizable(True)
        control_scroll.setFrameShape(QFrame.Shape.NoFrame)
        control_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        control_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        control_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        control_scroll.setWidget(control_panel)

        right_splitter.addWidget(control_scroll)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 4)
        right_splitter.setStretchFactor(0, 2)
        right_splitter.setStretchFactor(1, 3)

        status = QStatusBar()
        self.setStatusBar(status)

        QTimer.singleShot(0, self._apply_initial_splitter_sizes)

    def _apply_initial_splitter_sizes(self) -> None:
        if not hasattr(self, "splitter") or not hasattr(self, "right_splitter"):
            return
        total_width = max(1, self.splitter.size().width())
        left_width = min(200, max(140, total_width // 8))
        right_width = max(total_width - left_width, 520)
        self.splitter.setSizes([left_width, right_width])

        total_height = max(1, self.right_splitter.size().height())
        preview_height = max(280, min(int(total_height * 0.45), 460))
        controls_height = max(total_height - preview_height, 340)
        self.right_splitter.setSizes([preview_height, controls_height])

    def _build_text_group(self) -> QWidget:
        group = QGroupBox("水印文本与样式")
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)

        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("请输入水印文字")
        self.text_input.textChanged.connect(self._on_text_changed)
        layout.addWidget(QLabel("水印内容"), 0, 0)
        layout.addWidget(self.text_input, 0, 1, 1, 3)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(6, 200)
        self.font_size_spin.valueChanged.connect(self._on_font_size_changed)
        layout.addWidget(QLabel("字体大小"), 1, 0)
        layout.addWidget(self.font_size_spin, 1, 1)

        self.font_combo = QComboBox()
        self.font_combo.addItem("默认字体", userData=None)
        for name, path in self.available_fonts:
            self.font_combo.addItem(name, userData=path)
        self.font_combo.currentIndexChanged.connect(self._on_font_changed)
        layout.addWidget(QLabel("字体"), 1, 2)
        layout.addWidget(self.font_combo, 1, 3)

        self.color_button = QPushButton("选择颜色")
        self.color_button.clicked.connect(self._on_color_pick)
        self._style_button(self.color_button, expand=False)
        layout.addWidget(QLabel("颜色"), 2, 0)
        layout.addWidget(self.color_button, 2, 1)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        self.opacity_value_label = QLabel()
        self.opacity_value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.opacity_value_label.setMinimumWidth(56)
        layout.addWidget(QLabel("透明度"), 3, 0)
        layout.addWidget(self.opacity_slider, 3, 1, 1, 2)
        layout.addWidget(self.opacity_value_label, 3, 3)

        return group

    def _build_position_group(self) -> QWidget:
        group = QGroupBox("水印位置")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        grid_layout = QGridLayout()
        grid_layout.setSpacing(6)
        self.grid_buttons = QButtonGroup()
        positions = [
            ("左上", 0), ("上中", 1), ("右上", 2),
            ("左中", 3), ("中心", 4), ("右中", 5),
            ("左下", 6), ("下中", 7), ("右下", 8),
        ]
        for idx, (label, grid_index) in enumerate(positions):
            button = QRadioButton(label)
            self.grid_buttons.addButton(button, grid_index)
            button.clicked.connect(self._on_grid_selected)
            row = idx // 3
            col = idx % 3
            grid_layout.addWidget(button, row, col)
        layout.addLayout(grid_layout)

        self.position_label = QLabel()
        layout.addWidget(self.position_label)
        hint = QLabel("提示：拖拽预览中的水印可切换为自定义位置。")
        hint.setStyleSheet("color: #888888;")
        layout.addWidget(hint)
        reset_button = QPushButton("重置为九宫格")
        reset_button.clicked.connect(self._reset_grid_position)
        self._style_button(reset_button, expand=False)
        layout.addWidget(reset_button)
        return group

    def _build_export_group(self) -> QWidget:
        group = QGroupBox("导出设置")
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)

        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("留空则导出至图片所在目录")
        browse_button = QPushButton("浏览…")
        browse_button.clicked.connect(self._on_browse_output_dir)
        self._style_button(browse_button, expand=False)
        layout.addWidget(QLabel("输出目录"), 0, 0)
        layout.addWidget(self.output_dir_edit, 0, 1, 1, 2)
        layout.addWidget(browse_button, 0, 3)

        self.output_format_combo = QComboBox()
        for fmt in sorted(SUPPORTED_OUTPUT_FORMATS):
            self.output_format_combo.addItem(fmt)
        layout.addWidget(QLabel("输出格式"), 1, 0)
        layout.addWidget(self.output_format_combo, 1, 1)

        self.output_suffix_input = QLineEdit("_watermarked")
        layout.addWidget(QLabel("文件后缀"), 1, 2)
        layout.addWidget(self.output_suffix_input, 1, 3)

        button_row = QHBoxLayout()
        self.export_current_button = QPushButton("导出当前图片")
        self.export_current_button.clicked.connect(self._export_current)
        self.export_all_button = QPushButton("批量导出全部")
        self.export_all_button.clicked.connect(self._export_all)
        self._style_button(self.export_current_button)
        self._style_button(self.export_all_button)
        button_row.addWidget(self.export_current_button)
        button_row.addWidget(self.export_all_button)
        button_row.addStretch()
        layout.addLayout(button_row, 2, 0, 1, 4)
        return group

    def _build_template_group(self) -> QWidget:
        group = QGroupBox("模板管理")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        self.template_list = QListWidget()
        self.template_list.itemSelectionChanged.connect(self._on_template_selection_changed)
        self.template_list.itemDoubleClicked.connect(self._apply_template_from_item)
        layout.addWidget(self.template_list)

        save_button = QPushButton("保存当前为模板")
        save_button.clicked.connect(self._save_template)
        self._style_button(save_button)
        layout.addWidget(save_button)

        button_row1 = QHBoxLayout()
        self.apply_template_button = QPushButton("应用模板")
        self.apply_template_button.clicked.connect(self._apply_template)
        self.default_template_button = QPushButton("设为默认")
        self.default_template_button.clicked.connect(self._set_default_template)
        self._style_button(self.apply_template_button)
        self._style_button(self.default_template_button)
        button_row1.addWidget(self.apply_template_button)
        button_row1.addWidget(self.default_template_button)
        layout.addLayout(button_row1)

        button_row2 = QHBoxLayout()
        self.rename_template_button = QPushButton("重命名")
        self.rename_template_button.clicked.connect(self._rename_template)
        self.delete_template_button = QPushButton("删除模板")
        self.delete_template_button.clicked.connect(self._delete_template)
        self._style_button(self.rename_template_button)
        self._style_button(self.delete_template_button)
        button_row2.addWidget(self.rename_template_button)
        button_row2.addWidget(self.delete_template_button)
        layout.addLayout(button_row2)

        return group

    # endregion

    def _update_controls_from_settings(self) -> None:
        self.text_input.blockSignals(True)
        self.text_input.setText(self.settings.text)
        self.text_input.blockSignals(False)

        self.font_size_spin.blockSignals(True)
        self.font_size_spin.setValue(self.settings.font_size)
        self.font_size_spin.blockSignals(False)

        target_path = self.settings.font_path
        index = 0
        if target_path:
            for i in range(1, self.font_combo.count()):
                if self.font_combo.itemData(i) == target_path:
                    index = i
                    break
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentIndex(index)
        self.font_combo.blockSignals(False)

        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(int(self.settings.opacity * 100))
        self.opacity_slider.blockSignals(False)
        self._update_opacity_label(self.settings.opacity)

        self._update_color_button()
        self._update_grid_buttons_from_settings()
        self._update_position_label()
        self._update_export_buttons_state()

    def _update_color_button(self) -> None:
        color = self.settings.color or "#FFFFFF"
        self.color_button.setStyleSheet(
            f"background-color: {color}; border: 1px solid #666; color: #000;"
        )

    def _update_opacity_label(self, opacity: float) -> None:
        percent = int(max(0.0, min(1.0, opacity)) * 100)
        self.opacity_value_label.setText(f"{percent}%")

    def _update_position_label(self) -> None:
        if self.settings.use_grid:
            grid_name = GRID_LABELS.get(self.settings.grid_index, "自定义")
            self.position_label.setText(f"当前位置：九宫格 - {grid_name}")
        else:
            pos = self.settings.manual_position
            self.position_label.setText(
                f"当前位置：自定义 ({pos.x_ratio:.2f}, {pos.y_ratio:.2f})"
            )

    def _update_grid_buttons_from_settings(self) -> None:
        self.grid_buttons.blockSignals(True)
        if self.settings.use_grid:
            button = self.grid_buttons.button(self.settings.grid_index)
            if button:
                button.setChecked(True)
        else:
            self._clear_grid_selection()
        self.grid_buttons.blockSignals(False)

    def _clear_grid_selection(self) -> None:
        for button in self.grid_buttons.buttons():
            button.setChecked(False)

    def _load_templates(self) -> None:
        self.templates = self.template_store.list_templates()
        self._refresh_template_list()

    def _refresh_template_list(self) -> None:
        self.template_list.blockSignals(True)
        self.template_list.clear()
        for template in self.templates:
            display = template.name
            if template.is_default:
                display = f"★ {display}"
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, template.name)
            self.template_list.addItem(item)
        self.template_list.blockSignals(False)
        self._on_template_selection_changed()

    def _selected_template_name(self) -> Optional[str]:
        item = self.template_list.currentItem()
        if not item:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _on_template_selection_changed(self) -> None:
        has_selection = self.template_list.currentItem() is not None
        self.apply_template_button.setEnabled(has_selection)
        self.rename_template_button.setEnabled(has_selection)
        self.delete_template_button.setEnabled(has_selection)
        self.default_template_button.setEnabled(has_selection)

    def _save_template(self) -> None:
        suggestion = self.settings.text or "新模板"
        name, ok = QInputDialog.getText(self, "保存模板", "模板名称：", text=suggestion)
        if not ok:
            return
        name = name.strip()
        if not name:
            return
        try:
            self.template_store.save_template(name, self.settings)
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.templates = self.template_store.list_templates()
        self._refresh_template_list()
        self._select_template(name)
        self.statusBar().showMessage(f"模板“{name}”已保存", 2000)

    def _select_template(self, name: str) -> None:
        for index in range(self.template_list.count()):
            item = self.template_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == name:
                self.template_list.setCurrentItem(item)
                break

    def _apply_template_from_item(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.ItemDataRole.UserRole)
        if name:
            self._apply_template_by_name(name)

    def _apply_template(self) -> None:
        name = self._selected_template_name()
        if name:
            self._apply_template_by_name(name)

    def _apply_template_by_name(self, name: str) -> None:
        template = next((t for t in self.templates if t.name == name), None)
        if not template:
            self._show_error("找不到选定的模板。")
            return
        self.settings = template.settings.copy()
        self._update_controls_from_settings()
        self._apply_settings_change()
        self.statusBar().showMessage(f"已应用模板“{name}”", 2000)

    def _rename_template(self) -> None:
        name = self._selected_template_name()
        if not name:
            return
        new_name, ok = QInputDialog.getText(self, "重命名模板", "新的模板名称：", text=name)
        if not ok:
            return
        new_name = new_name.strip()
        if not new_name or new_name == name:
            return
        try:
            self.template_store.rename_template(name, new_name)
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.templates = self.template_store.list_templates()
        self._refresh_template_list()
        self._select_template(new_name)
        self.statusBar().showMessage(f"模板已重命名为“{new_name}”", 2000)

    def _delete_template(self) -> None:
        name = self._selected_template_name()
        if not name:
            return
        reply = QMessageBox.question(
            self,
            "删除模板",
            f"确定删除模板“{name}”吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.template_store.delete_template(name)
        self.templates = self.template_store.list_templates()
        self._refresh_template_list()
        self.statusBar().showMessage(f"模板“{name}”已删除", 2000)

    def _set_default_template(self) -> None:
        name = self._selected_template_name()
        if not name:
            return
        self.template_store.set_default(name)
        self.templates = self.template_store.list_templates()
        self._refresh_template_list()
        self.statusBar().showMessage(f"模板“{name}”已设为默认", 2000)

    def _on_text_changed(self, text: str) -> None:
        self.settings.text = text
        self._apply_settings_change()

    def _on_font_size_changed(self, value: int) -> None:
        self.settings.font_size = value
        self._apply_settings_change()

    def _on_font_changed(self, index: int) -> None:
        self.settings.font_path = self.font_combo.itemData(index)
        self._apply_settings_change()

    def _on_color_pick(self) -> None:
        initial = QColor(self.settings.color or "#FFFFFF")
        color = QColorDialog.getColor(initial, self, "选择颜色")
        if color.isValid():
            self.settings.color = color.name()
            self._update_color_button()
            self._apply_settings_change()

    def _on_opacity_changed(self, value: int) -> None:
        self.settings.opacity = value / 100.0
        self._update_opacity_label(self.settings.opacity)
        self._apply_settings_change()

    def _on_grid_selected(self) -> None:
        button = self.grid_buttons.checkedButton()
        if not button:
            return
        index = self.grid_buttons.id(button)
        self.settings.use_grid = True
        self.settings.grid_index = index
        self._apply_settings_change()

    def _on_manual_position_changed(self, x_ratio: float, y_ratio: float) -> None:
        self.settings.use_grid = False
        self.settings.manual_position = ManualPosition(x_ratio, y_ratio).clamp()
        self._update_grid_buttons_from_settings()
        self._apply_settings_change()

    def _reset_grid_position(self) -> None:
        self.settings.use_grid = True
        self.settings.grid_index = 8
        self.settings.manual_position = ManualPosition()
        self._update_grid_buttons_from_settings()
        self._apply_settings_change()

    def _apply_settings_change(self) -> None:
        self._update_color_button()
        self._update_position_label()
        self._update_preview()
        self.template_store.save_last_settings(self.settings)

    def _update_preview(self) -> None:
        if self.current_index is None or not (0 <= self.current_index < len(self.records)):
            self.preview_canvas.update_settings(self.settings)
            self._update_export_buttons_state()
            return
        record = self.records[self.current_index]
        self.preview_canvas.set_content(record.preview, self.settings)
        self._update_export_buttons_state()
        self._update_image_info(record)

    def _update_image_info(self, record: Optional[ImageRecord]) -> None:
        if not record:
            self.image_info_label.setText("拖入图片开始编辑")
            return
        info_parts = [
            f"文件：{record.path.name}",
            f"原始尺寸：{record.original.width}×{record.original.height}",
        ]
        if record.exif_datetime:
            info_parts.append(f"EXIF时间：{record.exif_datetime}")
        self.image_info_label.setText(" | ".join(info_parts))

    def _update_export_buttons_state(self) -> None:
        has_selection = self.current_index is not None and 0 <= self.current_index < len(self.records)
        has_images = bool(self.records)
        self.export_current_button.setEnabled(has_selection)
        self.export_all_button.setEnabled(has_images)

    def add_image_paths(self, paths: Sequence[Path]) -> None:
        logger.info("Received %d path(s) for import", len(paths))
        normalized: List[Path] = []
        for source in paths:
            path = Path(source)
            if not path.exists():
                logger.warning("Path does not exist: %s", path)
                continue
            if path.is_dir():
                for file in sorted(path.rglob("*")):
                    if file.suffix.lower() in SUPPORTED_INPUT_FORMATS:
                        normalized.append(file)
            else:
                normalized.append(path)

        added = 0
        for file_path in normalized:
            if file_path.suffix.lower() not in SUPPORTED_INPUT_FORMATS:
                logger.debug("Skip unsupported file: %s", file_path)
                continue
            if any(record.path == file_path for record in self.records):
                logger.debug("Skip duplicate file: %s", file_path)
                continue
            try:
                logger.info("Loading image: %s", file_path)
                record = ImageRecord.from_path(file_path)
            except Exception as exc:
                logger.exception("Failed to load image: %s", file_path)
                self._show_error(f"无法读取图片：{file_path}\n{exc}")
                continue
            self.records.append(record)
            item = QListWidgetItem(QIcon(record.thumbnail), file_path.name)
            self.image_list.addItem(item)
            added += 1
        logger.info("Successfully added %d image(s)", added)
        if self.records:
            if self.current_index is None:
                self.image_list.setCurrentRow(0)
            elif added:
                self.image_list.setCurrentRow(len(self.records) - 1)
        self._update_export_buttons_state()
        if added:
            self.statusBar().showMessage(f"已添加 {added} 张图片", 2000)

    def pick_images(self) -> None:
        filters = "图像文件 (*.png *.jpg *.jpeg *.tif *.tiff)"
        try:
            files, _ = QFileDialog.getOpenFileNames(self, "选择图片", "", filters)
        except Exception as exc:
            logger.exception("Failed to open file picker")
            self._show_error(f"打开文件选择器失败：{exc}")
            return
        if files:
            try:
                self.add_image_paths([Path(f) for f in files])
            except Exception as exc:
                logger.exception("Unexpected error when adding images from picker")
                self._show_error(f"添加图片失败：{exc}")

    def pick_folder(self) -> None:
        try:
            directory = QFileDialog.getExistingDirectory(self, "选择文件夹")
        except Exception as exc:
            logger.exception("Failed to open folder picker")
            self._show_error(f"打开文件夹选择器失败：{exc}")
            return
        if directory:
            try:
                self.add_image_paths([Path(directory)])
            except Exception as exc:
                logger.exception("Unexpected error when adding folder")
                self._show_error(f"添加文件夹失败：{exc}")

    def clear_images(self) -> None:
        if not self.records:
            return
        reply = QMessageBox.question(
            self,
            "清空确认",
            "确定要移除所有已加载的图片吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.records.clear()
        self.image_list.clear()
        self.current_index = None
        self.preview_canvas.clear()
        self._update_image_info(None)
        self._update_export_buttons_state()

    def _on_selection_changed(self, row: int) -> None:
        if row < 0 or row >= len(self.records):
            self.current_index = None
            self.preview_canvas.clear()
            self._update_image_info(None)
            self._update_export_buttons_state()
            return
        self.current_index = row
        record = self.records[row]
        self.preview_canvas.set_content(record.preview, self.settings)
        self._update_image_info(record)
        self._update_export_buttons_state()

    def _on_browse_output_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if directory:
            self.output_dir_edit.setText(directory)

    def _export_current(self) -> None:
        if self.current_index is None or not (0 <= self.current_index < len(self.records)):
            self._show_error("请先选择要导出的图片。")
            return
        record = self.records[self.current_index]
        output_dir = self._resolve_output_directory(record.path.parent)
        if not output_dir:
            return
        if self._export_record(record, output_dir):
            self.statusBar().showMessage(f"已导出 {record.path.name}", 2000)

    def _export_all(self) -> None:
        if not self.records:
            self._show_error("没有可导出的图片。")
            return
        first_dir = self.records[0].path.parent
        output_dir = self._resolve_output_directory(first_dir)
        if not output_dir:
            return
        success = 0
        for record in self.records:
            if self._export_record(record, output_dir):
                success += 1
        self.statusBar().showMessage(f"导出完成：{success}/{len(self.records)}", 3000)

    def _export_record(self, record: ImageRecord, output_dir: Path) -> bool:
        target_format = self.output_format_combo.currentText() or "PNG"
        suffix = self.output_suffix_input.text().strip() or "_watermarked"
        extension = OUTPUT_EXTENSION_MAP.get(target_format.upper(), f".{target_format.lower()}")
        if suffix and not suffix.startswith("_"):
            suffix = f"_{suffix}"
        output_path = output_dir / f"{record.path.stem}{suffix}{extension}"
        try:
            image = self.processor.render(record.original, self.settings)
            if target_format.upper() == "JPEG" and image.mode == "RGBA":
                image = image.convert("RGB")
            output_dir.mkdir(parents=True, exist_ok=True)
            image.save(output_path, target_format)
            return True
        except Exception as exc:
            self._show_error(f"导出失败：{record.path.name}\n{exc}")
            return False

    def _resolve_output_directory(self, fallback: Path) -> Optional[Path]:
        text = self.output_dir_edit.text().strip()
        if not text:
            return fallback
        path = Path(text)
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            self._show_error(f"无法创建输出目录：{path}\n{exc}")
            return None
        return path

    def _show_error(self, message: str) -> None:
        logger.error(message)
        QMessageBox.critical(self, "错误", message)

    def _show_info(self, message: str) -> None:
        logger.info(message)
        QMessageBox.information(self, "提示", message)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.template_store.save_last_settings(self.settings)
        event.accept()


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="图像水印桌面工具")
    parser.add_argument("paths", nargs="*", help="启动时自动加载的图片或文件夹路径")
    return parser.parse_args(argv if argv is not None else sys.argv[1:])


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    app = QApplication(sys.argv)
    install_exception_hook()
    window = MainWindow()
    if args.paths:
        window.add_image_paths([Path(p) for p in args.paths])
    window.show()
    exit_code = app.exec()
    logger.info("Application exited with code %s", exit_code)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
