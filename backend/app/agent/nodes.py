"""
多 Agent 节点函数 — 供 LangGraph 调用

每个节点对应一个专业 Agent，处理特定类型的任务：
  - detection_node: 火灾烟雾检测
  - analysis_node: 数据分析
  - qa_node: 知识问答
"""

import json
from typing import Any, Dict

from app.agent.tools.stats_tool import query_detection_history, query_detection_stats
from app.agent.tools.detection_tool import (
    detect_batch_images,
    detect_single_image,
    detect_video_file,
    detect_zip_images_file,
)
from app.agent.tools.knowledge_tool import search_knowledge
from app.core.logger import get_logger

logger = get_logger(__name__)


def detection_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """检测 Agent 节点：处理图像/视频火灾烟雾检测任务

    注意：返回的 detection_result 中会剥离 annotated_image_base64 字段，
    避免 base64 标注图进入 LLM 上下文导致 token 溢出（131K 限制 vs 1.2M 实际）。
    标注图数据通过 annotation_image SSE 事件单独发送给前端，不经过 LLM。
    """
    messages = state["messages"]
    last_message = messages[-1].content
    user_id = state.get("user_id", 1)

    logger.info("Detection Agent 收到请求: %s", last_message[:50])

    try:
        result = {}
        annotation_data = None  # 标注图数据，单独提取避免进入 LLM 上下文

        if "[附件视频路径:" in last_message:
            video_path = last_message.split("[附件视频路径:")[1].split("]")[0].strip()
            result_str = detect_video_file.invoke(
                {"video_path": video_path}
            )
            result = json.loads(result_str)
            result["type"] = "video"
            # 提取标注视频 URL
            if "annotated_video_url" in result:
                annotation_data = {
                    "annotated_video_url": result.pop("annotated_video_url"),
                    "summary": result.get("summary", ""),
                    "fire_level": result.get("data", {}).get("fire_level", ""),
                    "fire_object_count": result.get("data", {}).get("fire_count", 0),
                    "smoke_object_count": result.get("data", {}).get("smoke_count", 0),
                    "media_type": "video",
                }
        elif "[附件ZIP路径:" in last_message:
            zip_path = last_message.split("[附件ZIP路径:")[1].split("]")[0].strip()
            result_str = detect_zip_images_file.invoke(
                {"zip_path": zip_path}
            )
            result = json.loads(result_str)
            # 提取 ZIP 批量标注图数据
            if "annotated_images" in result:
                annotation_data = {
                    "annotated_images": result.pop("annotated_images"),
                    "summary": result.get("summary", ""),
                    "total_images": result.get("data", {}).get("total", 0),
                    "total_objects": result.get("data", {}).get("total_objects", 0),
                }
        elif "[附件多张图片路径:" in last_message:
            paths = last_message.split("[附件多张图片路径:")[1].split("]")[0].strip()
            image_paths = [p.strip() for p in paths.split(",")]
            result_str = detect_batch_images.invoke(
                {"image_paths": image_paths}
            )
            result = json.loads(result_str)
            # 提取批量标注图数据
            if "annotated_images" in result:
                annotation_data = {
                    "annotated_images": result.pop("annotated_images"),
                    "summary": result.get("summary", ""),
                    "total_images": result.get("data", {}).get("total", 0),
                    "total_objects": result.get("data", {}).get("total_objects", 0),
                }
        elif "[附件图片路径:" in last_message:
            image_path = last_message.split("[附件图片路径:")[1].split("]")[0].strip()
            if image_path.endswith(".zip"):
                result_str = detect_zip_images_file.invoke(
                    {"zip_path": image_path}
                )
                result = json.loads(result_str)
                # 提取 ZIP 批量标注图数据
                if "annotated_images" in result:
                    annotation_data = {
                        "annotated_images": result.pop("annotated_images"),
                        "summary": result.get("summary", ""),
                        "total_images": result.get("data", {}).get("total", 0),
                        "total_objects": result.get("data", {}).get("total_objects", 0),
                    }
            else:
                result_str = detect_single_image.invoke(
                    {"image_path": image_path}
                )
                result = json.loads(result_str)

            # 提取标注图数据，避免 base64 进入 LLM 上下文导致 token 溢出
            if "annotated_image_base64" in result:
                annotation_data = {
                    "annotated_image_base64": result.pop("annotated_image_base64"),
                    "annotated_image_url": result.get("annotated_image_url", ""),
                    "summary": result.get("summary", ""),
                    "fire_level": result.get("fire_level", ""),
                    "fire_object_count": result.get("fire_object_count", 0),
                    "smoke_object_count": result.get("smoke_object_count", 0),
                    "total_objects": result.get("total_objects", 0),
                }

        return_state = {"detection_result": result}
        # 将标注图数据存入 state，供 chat_service 发送 annotation_image SSE 事件
        if annotation_data:
            return_state["annotation_data"] = annotation_data

        return return_state
    except Exception as e:
        logger.error("Detection Agent 执行失败: %s", str(e))
        return {"detection_result": {"error": str(e)}}


def analysis_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """分析 Agent 节点：处理检测统计和历史查询任务"""
    messages = state["messages"]
    last_message = messages[-1].content

    logger.info("Analysis Agent 收到请求: %s", last_message[:50])

    try:
        result = {}

        if "今天" in last_message or "最近" in last_message or "统计" in last_message:
            result_str = query_detection_stats.invoke({})
        elif "历史" in last_message or "记录" in last_message:
            result_str = query_detection_history.invoke({"page": 1, "page_size": 10})
        else:
            result_str = query_detection_stats.invoke({})

        # stats_tool 返回的是格式化的纯文本字符串，不是 JSON
        # 将其包装为 analysis_result 供 Supervisor 汇总使用
        result = {"stats_text": result_str}

        return {"analysis_result": result}
    except Exception as e:
        logger.error("Analysis Agent 执行失败: %s", str(e))
        return {"analysis_result": {"error": str(e)}}


def qa_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """问答 Agent 节点：处理知识问答任务"""
    messages = state["messages"]
    last_message = messages[-1].content

    logger.info("QA Agent 收到请求: %s", last_message[:50])

    try:
        results_str = search_knowledge.invoke({"query": last_message})
        results = json.loads(results_str)
        return {"qa_result": results}
    except Exception as e:
        logger.error("QA Agent 执行失败: %s", str(e))
        return {"qa_result": {"error": str(e)}}