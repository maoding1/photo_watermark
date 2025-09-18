# 图片水印添加工具

一个基于Python的命令行工具，用于为图片批量添加基于EXIF拍摄时间的水印。

## 功能特性

- 🖼️ 支持多种图片格式：JPEG、PNG、TIFF
- 📅 自动从EXIF信息中提取拍摄日期作为水印
- 🎨 可自定义水印样式：字体大小、颜色、位置
- 📁 批量处理整个目录的图片
- 💾 自动创建输出目录，保持原文件结构
- 🛡️ 完善的错误处理和日志记录

## 安装要求

- Python 3.7+
- Pillow库

安装依赖：
```bash
pip install -r requirements.txt
```

## 使用方法

### 基本用法

```bash
python photo_watermark.py <图片目录路径>
```

### 高级用法

```bash
python photo_watermark.py ./photos --font-size 48 --color red --position center
```

### 参数说明

- `input_dir`: 图片目录路径（必需）
- `--font-size`: 水印字体大小，默认36
- `--color`: 水印颜色，默认white
  - 支持颜色名称：white、black、red、green、blue、yellow、cyan、magenta
  - 支持RGB值：如 "255,0,0" 或 "(255,0,0)"
- `--position`: 水印位置，默认bottom-right
  - 可选值：top-left、top-right、center、bottom-left、bottom-right

### 使用示例

```bash
# 使用默认设置
python photo_watermark.py ./my_photos

# 自定义字体大小和颜色
python photo_watermark.py ./my_photos --font-size 48 --color yellow

# 设置水印在中心位置
python photo_watermark.py ./my_photos --position center --color black

# 使用RGB颜色值
python photo_watermark.py ./my_photos --color "255,100,50" --font-size 40
```

## 输出说明

程序会在输入目录的同级创建一个名为 `{原目录名}_watermark` 的子目录，所有处理后的图片都会保存在这个目录中。

例如，如果输入目录是 `./photos`，那么输出目录将是 `./photos_watermark`。

## 工作原理

1. **扫描目录**：程序会扫描指定目录下的所有支持格式的图片文件
2. **读取EXIF**：从每张图片的EXIF信息中提取拍摄时间
3. **格式化日期**：将拍摄时间格式化为YYYY-MM-DD格式
4. **添加水印**：根据用户设置在图片上绘制日期水印
5. **保存图片**：将处理后的图片保存到输出目录

## 错误处理

- 如果图片没有EXIF信息，程序会使用文件的修改时间作为备选
- 如果无法读取图片或添加水印失败，程序会记录错误并继续处理其他文件
- 程序结束时会显示处理统计信息

## 注意事项

- 程序会保持原图片的质量（95%压缩质量）
- 处理大量图片时建议在性能较好的机器上运行
- 确保输出目录有足够的磁盘空间

## 项目结构

```
photo_waterMark/
├── photo_watermark.py    # 主程序文件
├── requirements.txt      # 依赖包列表
├── prd.md               # 产品需求文档
└── README.md            # 用户使用说明
```

## 开发文档

详细的开发文档和技术实现说明请参考 [prd.md](prd.md)。

## 许可证

MIT License