import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.agent.nodes import detection_node
from langchain_core.messages import HumanMessage


def test_node_with_batch():
    print("=== 多Agent detection_node 批量图片 ===")
    urls = [
        "http://localhost:9000/fire-detection-images/chat_uploads/1/123_img_0.jpg",
        "http://localhost:9000/fire-detection-images/chat_uploads/1/123_img_1.jpg",
    ]
    content = f"[附件多张图片路径: {', '.join(urls)}]"
    state = {
        "messages": [HumanMessage(content=content)],
        "user_id": 1,
    }
    try:
        result = detection_node(state)
        print("success", list(result.keys()))
        print("detection_result:", result.get("detection_result", {})[:500] if isinstance(result.get("detection_result"), str) else result.get("detection_result"))
    except Exception as e:
        print("ERROR:", type(e).__name__, e)
    print()


def test_node_with_zip():
    print("=== 多Agent detection_node ZIP ===")
    url = "http://localhost:9000/fire-detection-images/chat_uploads/1/123_test_images.zip"
    content = f"[附件图片路径: {url}]"
    state = {
        "messages": [HumanMessage(content=content)],
        "user_id": 1,
    }
    try:
        result = detection_node(state)
        print("success", list(result.keys()))
        print("detection_result:", result.get("detection_result", {}))
    except Exception as e:
        print("ERROR:", type(e).__name__, e)
    print()


def test_node_with_video():
    print("=== 多Agent detection_node 视频 ===")
    url = "http://localhost:9000/fire-detection-images/chat_uploads/1/123_test_video.mp4"
    content = f"[附件视频路径: {url}]"
    state = {
        "messages": [HumanMessage(content=content)],
        "user_id": 1,
    }
    try:
        result = detection_node(state)
        print("success", list(result.keys()))
        print("detection_result:", result.get("detection_result", {}))
    except Exception as e:
        print("ERROR:", type(e).__name__, e)
    print()


if __name__ == "__main__":
    test_node_with_batch()
    test_node_with_zip()
    test_node_with_video()
