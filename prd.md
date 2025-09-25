# 图片水印添加工具 - 产品需求文档

## 项目概述

这是一个基于Python的工具集，包含命令行模式和桌面图形界面（GUI）两种交互方式。核心能力为批量导入图片，读取EXIF信息或自定义内容生成水印，并以更友好的方式帮助用户快速生成带水印的图片。

本次迭代重点：在原有CLI能力基础上，实现桌面端的可视化编辑体验，包括拖拽导入、实时预览、九宫格定位、模板管理等功能。

## 功能需求

### CLI 核心功能（原有）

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

### GUI 扩展能力（新增）

1. **文件处理**
    - 支持拖拽单张或多张图片到主界面导入
    - 支持通过文件选择器选择多张图片，或选择整个文件夹一次导入
    - 在界面左侧列表展示缩略图+文件名，点击可切换预览图

2. **格式支持**
    - 输入：JPEG、PNG（保留透明通道）、TIFF 等主流格式
    - 输出：用户可选择导出为 JPEG 或 PNG

3. **导出配置**
    - 用户指定输出目录（默认禁止与原目录相同）
    - 提供命名规则选项：保留原名、自定义前缀（如 `wm_`）、自定义后缀（如 `_watermarked`）
    - 批量导出进度与结果提示

4. **水印类型**
    - 文本水印：可输入任意文本
    - 支持字体、字号、颜色、透明度（0-100%）调节

5. **布局与样式**
    - 实时预览：所有调整实时反映在主预览画布上
    - 九宫格定位：提供四角、上下左右居中、正中心共 9 个快速定位按钮
    - 手动拖拽：用户可在预览画布中拖动水印到任意位置

6. **配置管理**
    - 保存为模板：可将当前所有水印设置保存成命名模板
    - 模板列表：支持加载、删除模板
    - 启动恢复：程序启动时自动加载上次退出前使用的模板

7. **用户体验**
    - 状态栏显示导入/导出及错误信息
    - 对话框提醒非法操作（如输出目录与原目录一致、未选择图片等）
    - 预览画布显示背景网格以提示透明区域（针对 PNG）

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

- **Python 3.9+**：推荐运行环境（兼容 PyQt6）
- **PyQt6**：桌面 GUI 框架，负责拖拽、文件列表、预览与交互控件
- **Pillow (PIL)**：图像处理库，用于图片读取、绘制水印、生成缩略图
- **Pillow EXIF**：获取图片拍摄时间等元数据
- **json / pathlib / dataclasses**：模板持久化、路径处理与配置建模
- **argparse**（保留）：CLI 兼容入口

### 核心模块设计

#### 1. 核心水印模块 `watermark_core.py`
- `WatermarkSettings`（dataclass）：保存文本内容、字体、颜色、透明度、位置等参数
- `WatermarkProcessor`：提供 `apply_watermark(image: Image.Image, settings: WatermarkSettings, position: QPoint)` 方法
- 支持透明度（通过 RGBA / alpha 组合）与截图预览

#### 2. 模板管理模块 `templates.py`
- 维护模板列表 JSON (`templates.json`)
- API：`load_templates()`, `save_template(name, settings)`, `delete_template(name)`, `load_last_settings()`
- 存储最近一次使用的模板名与设置

#### 3. GUI 主窗口 `photo_watermark.py`
- `MainWindow`：继承 `QMainWindow`
    - 左侧：`QListWidget` / `QListView` 展示缩略图 + 文件名
    - 中部：自定义 `PreviewCanvas`（继承 `QLabel`/`QWidget`）用于显示图片与可拖拽的水印
    - 右侧：控制面板（文本输入、字体、大小、颜色、透明度、九宫格按钮、模板管理、导出配置）
    - 底部：状态栏/进度条显示
- `PreviewCanvas`
    - 提供拖拽事件，记录水印在图片坐标系中的位置
    - 绘制背景棋盘格提示透明区域

#### 4. CLI 入口（保留）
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

#### 5. EXIF信息提取模块
```python
def extract_exif_date(image_path):
    """从图片EXIF信息中提取拍摄日期"""
    # 使用Pillow读取EXIF信息
    # 提取DateTime字段
    # 转换为YYYY-MM-DD格式
    # 处理异常情况
```

#### 6. 水印绘制模块
```python
def add_watermark(image_path, watermark_text, font_size, color, position):
    """在图片上添加水印"""
    # 打开图片
    # 创建绘图对象
    # 计算水印位置坐标
    # 绘制文字水印
    # 返回处理后的图片对象
```

#### 7. 文件处理模块（CLI 专用）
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
├── photo_watermark.py      # GUI 主程序入口
├── watermark_core.py       # 水印处理模块（计划新增）
├── templates.py            # 模板管理模块（计划新增）
├── requirements.txt        # 依赖包列表
└── README.md              # 用户使用说明
```

## GUI 交互流程

1. **启动应用**
     - 加载配置文件（若存在），恢复最近一次模板或默认模板
     - 初始化界面布局、控件状态

2. **导入图片**
     - 拖拽或通过菜单/按钮选择文件或文件夹
     - 对每张图片生成缩略图并加入列表
     - 默认选中第一张图片并在预览区显示

3. **编辑水印**
     - 用户输入文本、调整字体/颜色/透明度/位置
     - 在预览画布实时显示效果
     - 可通过九宫格按钮快速定位，也可拖拽水印任意移动

4. **模板管理**
     - 点击“保存为模板”输入名称写入 JSON
     - 模板列表展示已保存模板，可加载或删除
     - 切换模板后自动刷新控件与预览

5. **导出**
     - 用户选择输出目录、输出格式、命名策略（原名/前缀/后缀）
     - 校验输出目录与原目录不同
     - 批量处理图片，显示进度（状态栏），完成后弹窗提示

## 配置与模板持久化

- 配置文件位置：`<项目目录>/data/templates.json`（若无则创建）
- 数据结构：
    ```json
    {
        "templates": [
            {
                "name": "默认模板",
                "settings": {
                    "text": "",
                    "font_family": "Microsoft YaHei",
                    "font_size": 36,
                    "color": "#FFFFFF",
                    "opacity": 80,
                    "position": {
                        "mode": "grid",   // grid/manual
                        "grid_index": 8,
                        "offset": [0, 0]
                    }
                }
            }
        ],
        "last_template": "默认模板"
    }
    ```
- 若文件损坏或缺失，回退到内置默认模板
- 删除模板时更新 `last_template`
- 退出应用时写回当前设置供下次启动加载

## 可扩展方向

- 支持图片缩放与旋转操作
- 支持批量导出时的进度弹窗或进度条
- 增加图片滤镜或图像水印功能
- 引入多线程提升批量导出性能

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