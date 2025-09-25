# 图片水印工具套件

一个同时支持桌面交互与命令行批处理的图片水印解决方案。核心水印逻辑被抽离到 `watermark_core.py`，可供 GUI 与 CLI 复用。

## 功能概览

### 桌面端（PyQt6）
- � 拖拽或选择文件 / 文件夹快速导入，自动生成缩略图列表
- 👀 实时预览，支持字体、大小、颜色、透明度等多种样式调节
- 🎯 支持九宫格定位与预览拖拽手动定位，随时切换
- 💾 模板管理：保存 / 重命名 / 删除 / 默认模板，一键重用常用配置
- 📤 批量导出指定格式（JPEG/PNG），自定义文件后缀与输出目录

### 命令行（自动化批处理）
- 🛰️ 支持 JPEG / PNG / TIFF 等常见格式
- 📅 可选从 EXIF 读取拍摄时间作为水印文本
- ⚙️ 通过参数控制字体大小、颜色、九宫格位置、透明度等
- �️ 支持递归处理文件夹，自动生成输出目录

## 环境要求

- Python 3.9+
- 依赖：Pillow、PyQt6

安装依赖：

```bash
pip install -r requirements.txt
```

## 快速开始

### 启动桌面端

```bash
python watermark_gui.py [可选：图片或文件夹路径 ...]
```

- 导入方式：点击工具栏按钮或直接拖拽到左侧列表
- 预览区域支持鼠标拖拽水印位置（自动切换为“自定义”模式）
- 输出设置：选择导出格式、文件后缀、目标目录，支持单张或批量导出
- 模板保存在 `~/.photo_watermark/templates.json`，可在多次启动之间共享

### 命令行批处理

```bash
python watermark_cli.py --input ./photos --text "My Watermark" --opacity 0.6 --grid bottom-right
```

常用参数：

| 参数              | 说明                                         |
| ----------------- | -------------------------------------------- |
| `--input`         | 输入文件或目录，必填                         |
| `--text`          | 水印文字，留空则优先尝试使用 EXIF 拍摄时间   |
| `--font-size`     | 字体大小（默认 36）                          |
| `--color`         | 颜色名称或十六进制颜色值（默认 `#FFFFFF`）   |
| `--grid`          | 九宫格位置（如 `bottom-right`、`center` 等） |
| `--opacity`       | 透明度，范围 0~1，默认 0.8                   |
| `--output-format` | 输出格式，`JPEG` 或 `PNG`                    |

详细参数说明请查看 `python watermark_cli.py --help`。

## 模板与配置文件

- 桌面端模板及最近一次设置会存储在：`~/.photo_watermark/templates.json`
- 文件结构示例：

```json
{
  "templates": [
    {
      "name": "社交媒体",
      "is_default": true,
      "settings": {
        "text": "@MyBrand",
        "font_size": 48,
        "opacity": 0.7
      }
    }
  ],
  "last_settings": { ... }
}
```

## 项目结构

```
photo_waterMark/
├── watermark_core.py     # 水印核心逻辑（字体渲染、位置计算等）
├── watermark_cli.py      # 命令行入口
├── watermark_gui.py      # PyQt6 桌面应用入口
├── templates.py          # 模板及最近设置的持久化
├── photo_watermark.py    # 早期 CLI 脚本（保留兼容）
├── prd.md                # 产品需求与设计说明
├── README.md             # 使用文档
└── requirements.txt      # 依赖列表
```

## 开发文档

详细设计、交互流程与扩展计划请查看 [prd.md](prd.md)。

## 许可证

MIT License