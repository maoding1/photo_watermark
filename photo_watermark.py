#!/usr/bin/env python3
"""
图片水印添加工具

这个脚本可以读取指定目录下的图片文件，提取EXIF信息中的拍摄时间，
并将其作为水印添加到图片上，保存到新的目录中。
"""

import argparse
import os
import sys
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ExifTags
import logging

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 支持的图片格式
SUPPORTED_FORMATS = {'.jpg', '.jpeg', '.png', '.tiff', '.tif'}

# 颜色映射
COLOR_MAP = {
    'white': (255, 255, 255),
    'black': (0, 0, 0),
    'red': (255, 0, 0),
    'green': (0, 255, 0),
    'blue': (0, 0, 255),
    'yellow': (255, 255, 0),
    'cyan': (0, 255, 255),
    'magenta': (255, 0, 255),
}


def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='为图片添加基于EXIF时间的水印',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  python photo_watermark.py ./photos
  python photo_watermark.py ./photos --font-size 48 --color red --position center
        """
    )
    
    parser.add_argument('input_dir', help='图片目录路径')
    parser.add_argument('--font-size', type=int, default=36, 
                       help='水印字体大小 (默认: 36)')
    parser.add_argument('--color', default='white', 
                       help='水印颜色 (默认: white)')
    parser.add_argument('--position', default='bottom-right',
                       choices=['top-left', 'top-right', 'center', 'bottom-left', 'bottom-right'],
                       help='水印位置 (默认: bottom-right)')
    
    return parser.parse_args()


def extract_exif_date(image_path):
    """从图片EXIF信息中提取拍摄日期
    
    Args:
        image_path (str): 图片文件路径
        
    Returns:
        str: 格式化的日期字符串 (YYYY-MM-DD) 或 None
    """
    try:
        with Image.open(image_path) as img:
            # 获取EXIF数据
            exif_data = img._getexif()
            
            if exif_data is not None:
                # 查找DateTime字段
                for tag, value in exif_data.items():
                    tag_name = ExifTags.TAGS.get(tag, tag)
                    if tag_name == 'DateTime':
                        # 解析日期时间字符串 "YYYY:MM:DD HH:MM:SS"
                        try:
                            date_obj = datetime.strptime(value, '%Y:%m:%d %H:%M:%S')
                            return date_obj.strftime('%Y-%m-%d')
                        except ValueError:
                            logger.warning(f"无法解析EXIF日期格式: {value}")
                            return None
            
            # 如果没有找到EXIF日期，使用文件修改时间作为备选
            file_stat = os.stat(image_path)
            mod_time = datetime.fromtimestamp(file_stat.st_mtime)
            logger.info(f"未找到EXIF日期，使用文件修改时间: {image_path}")
            return mod_time.strftime('%Y-%m-%d')
            
    except Exception as e:
        logger.error(f"读取EXIF信息失败 {image_path}: {e}")
        return None


def calculate_watermark_position(image_size, text_size, position):
    """计算水印在图片上的位置坐标
    
    Args:
        image_size (tuple): 图片尺寸 (width, height)
        text_size (tuple): 文字尺寸 (width, height)
        position (str): 位置选项
        
    Returns:
        tuple: 水印位置坐标 (x, y)
    """
    img_width, img_height = image_size
    text_width, text_height = text_size
    
    # 边距
    margin = 20
    
    position_map = {
        'top-left': (margin, margin),
        'top-right': (img_width - text_width - margin, margin),
        'center': ((img_width - text_width) // 2, (img_height - text_height) // 2),
        'bottom-left': (margin, img_height - text_height - margin),
        'bottom-right': (img_width - text_width - margin, img_height - text_height - margin)
    }
    
    return position_map.get(position, position_map['bottom-right'])


def parse_color(color_str):
    """解析颜色字符串
    
    Args:
        color_str (str): 颜色字符串，可以是颜色名称或RGB值
        
    Returns:
        tuple: RGB颜色值
    """
    color_str = color_str.lower()
    
    # 检查是否是预定义颜色
    if color_str in COLOR_MAP:
        return COLOR_MAP[color_str]
    
    # 尝试解析RGB值，如 "255,0,0" 或 "(255,0,0)"
    try:
        color_str = color_str.strip('()')
        rgb_values = [int(x.strip()) for x in color_str.split(',')]
        if len(rgb_values) == 3 and all(0 <= x <= 255 for x in rgb_values):
            return tuple(rgb_values)
    except (ValueError, TypeError):
        pass
    
    # 默认返回白色
    logger.warning(f"无法识别的颜色: {color_str}，使用默认白色")
    return COLOR_MAP['white']


def add_watermark(image_path, watermark_text, font_size, color, position):
    """在图片上添加水印
    
    Args:
        image_path (str): 图片文件路径
        watermark_text (str): 水印文字
        font_size (int): 字体大小
        color (str): 颜色
        position (str): 位置
        
    Returns:
        PIL.Image: 处理后的图片对象，失败时返回None
    """
    try:
        # 打开图片
        with Image.open(image_path) as img:
            # 转换为RGB模式，确保可以添加水印
            if img.mode != 'RGB':
                img = img.convert('RGB')
            
            # 创建绘图对象
            draw = ImageDraw.Draw(img)
            
            # 尝试加载字体
            try:
                # 在Windows上尝试使用系统字体
                font = ImageFont.truetype("arial.ttf", font_size)
            except OSError:
                try:
                    # 尝试其他常见字体
                    font = ImageFont.truetype("simhei.ttf", font_size)  # 黑体
                except OSError:
                    # 使用默认字体
                    font = ImageFont.load_default()
                    logger.warning("无法加载指定字体，使用默认字体")
            
            # 获取文字尺寸
            bbox = draw.textbbox((0, 0), watermark_text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            # 计算水印位置
            x, y = calculate_watermark_position(img.size, (text_width, text_height), position)
            
            # 解析颜色
            rgb_color = parse_color(color)
            
            # 绘制水印
            draw.text((x, y), watermark_text, font=font, fill=rgb_color)
            
            return img.copy()
            
    except Exception as e:
        logger.error(f"添加水印失败 {image_path}: {e}")
        return None


def get_image_files(directory):
    """获取目录下的所有图片文件
    
    Args:
        directory (str): 目录路径
        
    Returns:
        list: 图片文件路径列表
    """
    image_files = []
    dir_path = Path(directory)
    
    if not dir_path.exists():
        logger.error(f"目录不存在: {directory}")
        return []
    
    for file_path in dir_path.iterdir():
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_FORMATS:
            image_files.append(str(file_path))
    
    return sorted(image_files)


def create_output_directory(input_dir):
    """创建输出目录
    
    Args:
        input_dir (str): 输入目录路径
        
    Returns:
        str: 输出目录路径
    """
    input_path = Path(input_dir).resolve()
    parent_dir = input_path.parent
    dir_name = input_path.name
    
    output_dir = parent_dir / f"{dir_name}_watermark"
    output_dir.mkdir(exist_ok=True)
    
    return str(output_dir)


def process_images(input_dir, font_size, color, position):
    """批量处理图片
    
    Args:
        input_dir (str): 输入目录
        font_size (int): 字体大小
        color (str): 颜色
        position (str): 位置
    """
    # 获取图片文件列表
    image_files = get_image_files(input_dir)
    
    if not image_files:
        logger.error(f"在目录 {input_dir} 中未找到支持的图片文件")
        return
    
    # 创建输出目录
    output_dir = create_output_directory(input_dir)
    logger.info(f"输出目录: {output_dir}")
    
    # 处理统计
    total_files = len(image_files)
    success_count = 0
    failed_count = 0
    
    logger.info(f"开始处理 {total_files} 个图片文件...")
    
    for i, image_path in enumerate(image_files, 1):
        logger.info(f"处理进度: {i}/{total_files} - {Path(image_path).name}")
        
        # 提取EXIF日期
        date_str = extract_exif_date(image_path)
        
        if not date_str:
            logger.warning(f"跳过文件（无法获取日期）: {image_path}")
            failed_count += 1
            continue
        
        # 添加水印
        watermarked_img = add_watermark(image_path, date_str, font_size, color, position)
        
        if watermarked_img is None:
            failed_count += 1
            continue
        
        # 保存处理后的图片
        try:
            output_path = Path(output_dir) / Path(image_path).name
            watermarked_img.save(str(output_path), quality=95)
            success_count += 1
            logger.info(f"成功处理: {output_path}")
        except Exception as e:
            logger.error(f"保存图片失败 {output_path}: {e}")
            failed_count += 1
    
    # 输出处理结果统计
    logger.info(f"\n处理完成!")
    logger.info(f"总文件数: {total_files}")
    logger.info(f"成功处理: {success_count}")
    logger.info(f"处理失败: {failed_count}")
    logger.info(f"处理后的图片保存在: {output_dir}")


def main():
    """主函数"""
    try:
        # 显示程序信息
        print("=" * 60)
        print("        图片水印添加工具 v1.0")
        print("    为图片添加基于EXIF时间的水印")
        print("=" * 60)
        
        args = parse_arguments()
        
        # 验证输入目录
        if not os.path.exists(args.input_dir):
            logger.error(f"输入目录不存在: {args.input_dir}")
            sys.exit(1)
        
        if not os.path.isdir(args.input_dir):
            logger.error(f"输入路径不是目录: {args.input_dir}")
            sys.exit(1)
        
        # 显示处理参数
        print(f"\n处理参数:")
        print(f"  输入目录: {args.input_dir}")
        print(f"  字体大小: {args.font_size}")
        print(f"  水印颜色: {args.color}")
        print(f"  水印位置: {args.position}")
        print("-" * 60)
        
        # 处理图片
        process_images(args.input_dir, args.font_size, args.color, args.position)
        
        print("-" * 60)
        print("程序执行完成！")
        
    except KeyboardInterrupt:
        logger.info("\n用户中断操作")
        sys.exit(1)
    except Exception as e:
        logger.error(f"程序执行出错: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()