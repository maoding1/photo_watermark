# 图片水印添加工具 - 产品需求文档

## 项目概述

这是一个基于Python的命令行工具，用于为图片批量添加基于EXIF拍摄时间的水印。程序能够读取指定目录下的图片文件，提取EXIF信息中的拍摄时间，并将其作为水印添加到图片上。

## 功能需求

### 核心功能

1. **图片路径输入**
   - 用户通过命令行参数指定图片文件所在的目录路径
   - 支持相对路径和绝对路径
   - 自动扫描目录下的所有图片文件

2. **EXIF信息读取**
   - 读取图片文件的EXIF数据
   - 提取拍摄时间信息（DateTime字段）
   - 格式化为年-月-日的形式（YYYY-MM-DD）
   - 处理无EXIF信息或无拍摄时间的情况

3. **水印自定义设置**
   - **字体大小**：用户可指定水印文字的大小（像素）
   - **颜色**：支持常见颜色名称（白色、黑色、红色等）和RGB值
   - **位置**：支持预设位置选项
     - 左上角（top-left）
     - 居中（center）
     - 右下角（bottom-right）
     - 左下角（bottom-left）
     - 右上角（top-right）

4. **图片处理与保存**
   - 在原图片上绘制文本水印
   - 保持原图片质量
   - 在原目录下创建"{原目录名}_watermark"子目录
   - 将处理后的图片保存到子目录中
   - 保持原文件名不变

### 命令行接口

```bash
python photo_watermark.py <图片目录路径> [选项]

选项:
  --font-size SIZE     水印字体大小（默认：36）
  --color COLOR        水印颜色（默认：white）
  --position POSITION  水印位置（默认：bottom-right）
  --help              显示帮助信息
```

## 技术实现方案

### 技术栈

- **Python 3.7+**：主要编程语言
- **Pillow (PIL)**：图像处理库，用于图片读取、编辑和保存
- **exifread** 或 **Pillow EXIF**：EXIF信息读取
- **argparse**：命令行参数解析
- **os/pathlib**：文件和目录操作

### 核心模块设计

#### 1. 命令行参数解析模块
```python
def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description='为图片添加基于EXIF时间的水印')
    parser.add_argument('input_dir', help='图片目录路径')
    parser.add_argument('--font-size', type=int, default=36, help='水印字体大小')
    parser.add_argument('--color', default='white', help='水印颜色')
    parser.add_argument('--position', default='bottom-right', 
                       choices=['top-left', 'top-right', 'center', 'bottom-left', 'bottom-right'],
                       help='水印位置')
    return parser.parse_args()
```

#### 2. EXIF信息提取模块
```python
def extract_exif_date(image_path):
    """从图片EXIF信息中提取拍摄日期"""
    # 使用Pillow读取EXIF信息
    # 提取DateTime字段
    # 转换为YYYY-MM-DD格式
    # 处理异常情况
```

#### 3. 水印绘制模块
```python
def add_watermark(image_path, watermark_text, font_size, color, position):
    """在图片上添加水印"""
    # 打开图片
    # 创建绘图对象
    # 计算水印位置坐标
    # 绘制文字水印
    # 返回处理后的图片对象
```

#### 4. 文件处理模块
```python
def process_images(input_dir, output_dir, options):
    """批量处理图片"""
    # 扫描输入目录
    # 筛选图片文件
    # 逐一处理图片
    # 保存到输出目录
```

### 项目结构

```
photo_waterMark/
├── prd.md                  # 产品需求文档
├── photo_watermark.py      # 主程序文件
├── requirements.txt        # 依赖包列表
└── README.md              # 用户使用说明
```

## 异常处理与边界情况

1. **无效路径**：检查输入目录是否存在
2. **无图片文件**：目录下没有支持的图片格式
3. **无EXIF信息**：使用文件修改时间作为备选
4. **无拍摄时间**：显示警告并跳过该文件
5. **权限问题**：处理文件读写权限不足的情况
6. **磁盘空间**：检查输出目录空间是否足够

## 支持的图片格式

- JPEG (.jpg, .jpeg)
- PNG (.png)
- TIFF (.tiff, .tif)

## 性能考虑

- 批量处理时显示进度信息
- 对大图片进行内存优化
- 支持多线程处理（可选扩展）

## 用户体验

- 清晰的错误提示信息
- 处理进度显示
- 成功处理后的总结信息
- 详细的帮助文档