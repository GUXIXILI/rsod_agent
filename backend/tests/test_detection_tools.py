import os
import sys
import zipfile
from pathlib import Path

# 添加 backend 到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.agent.tools.detection_tool import (
    detect_single_image,
    detect_batch_images,
    detect_zip_images_file,
    detect_video_file,
)

TEST_IMAGES = [
    r"d:\clone\rsod_agent\backend\static\originals\img_0.jpg",
    r"d:\clone\rsod_agent\backend\static\originals\img_1.jpg",
]


def test_single():
    print("=== 单图检测 ===")
    res = detect_single_image.invoke({"image_path": TEST_IMAGES[0], "conf": 0.25})
    print(res[:500])
    print()


def test_batch():
    print("=== 批量检测 ===")
    res = detect_batch_images.invoke({"image_paths": TEST_IMAGES, "conf": 0.25})
    print(res[:1000])
    print()


def test_zip():
    print("=== ZIP检测 ===")
    zip_path = r"d:\clone\rsod_agent\backend\test_images.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for img in TEST_IMAGES:
            zf.write(img, os.path.basename(img))
    res = detect_zip_images_file.invoke({"zip_path": zip_path, "conf": 0.25})
    print(res[:1000])
    print()


def test_video():
    print("=== 视频检测 ===")
    # 找一个测试视频，如果没有就跳过
    video_path = r"d:\clone\rsod_agent\backend\test_video.mp4"
    if not os.path.exists(video_path):
        print(f"跳过：未找到测试视频 {video_path}")
        return
    res = detect_video_file.invoke({"video_path": video_path, "conf": 0.25})
    print(res[:1000])
    print()


if __name__ == "__main__":
    test_single()
    test_batch()
    test_zip()
    test_video()
