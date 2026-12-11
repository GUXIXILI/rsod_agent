"""
摄像头实时检测 WebSocket 路由

通过 WebSocket 接收摄像头帧数据，执行 YOLOv11 推理并回传标注结果。
- WebSocket /api/detection/camera — 摄像头实时检测
"""
import asyncio
import base64
import json
import time

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config.settings import settings
from app.core.logger import get_logger
from app.database.session import SessionLocal
from app.entity.db_models import DetectionTask, FireAlert
from app.services.detection_service import detection_service
from app.services.fire_smoke_detection_service import Detection, video_confirmation_registry

logger = get_logger(__name__)

router = APIRouter(tags=["camera"])

# 模块级连接计数器
_active_connections = 0
# 全局 WebSocket 连接集合，用于预警广播
_active_connections_set: set = set()
# 心跳间隔（秒），用于 WebSocket 保活，防止代理/防火墙断开空闲连接
_HEARTBEAT_INTERVAL_SECONDS = 20.0


@router.websocket("/api/detection/camera")
async def camera_websocket(websocket: WebSocket):
    """摄像头实时检测 WebSocket 端点

    通信协议：
    1. 客户端发送 config 消息配置检测参数
    2. 客户端循环发送 frame 消息（base64 编码的 JPEG 帧）
    3. 服务端返回 result 消息（标注帧 + 检测结果 + FPS）
    """
    global _active_connections

    # ── 连接数限制检查 ──────────────────────────────────────────────────────
    if _active_connections >= settings.WEBSOCKET_MAX_CONNECTIONS:
        await websocket.close(code=1013, reason="too many connections")
        logger.warning("WebSocket 连接被拒绝：已达最大连接数 %d", settings.WEBSOCKET_MAX_CONNECTIONS)
        return

    await websocket.accept()
    _active_connections += 1
    _active_connections_set.add(websocket)
    logger.info("WebSocket 摄像头连接已建立: active=%d", _active_connections)

    # 检测参数默认值（等待 config 消息更新）
    device = "cpu"
    conf = 0.25
    iou = 0.45
    image_size = 640
    scene_id = 1
    camera_task_id = None
    warmed_up = False

    # 连续帧确认阈值（默认 medium 灵敏度：fire 需连续 3 帧，smoke 需连续 2 帧）
    required_frames = {"fire": 3, "smoke": 2}

    # FPS 计算
    fps_counter = 0
    fps_start = time.time()
    fps = 0.0

    # 心跳保活：记录最后一次 pong 时间，用于心跳任务判断客户端是否存活
    last_pong_at = time.monotonic()
    heartbeat_task: asyncio.Task | None = None

    async def send_heartbeats() -> None:
        """定期发送 ping 保持 WebSocket 连接活跃，防止代理/防火墙断开空闲连接。
        
        注意：本函数仅负责保活，不做空闲超时检测。
        空闲超时由外层的 asyncio.wait_for 负责。
        """
        while True:
            await asyncio.sleep(_HEARTBEAT_INTERVAL_SECONDS)
            try:
                await websocket.send_json({"type": "ping", "timestamp": int(time.time() * 1000)})
            except Exception:
                return  # 连接已断开，退出心跳任务

    # 火情预警状态跟踪（避免每一帧都写入）
    last_fire_level = "safe"

    try:
        # 启动心跳保活任务
        heartbeat_task = asyncio.create_task(send_heartbeats())
        while True:
            # ── Idle 超时：60 秒无帧自动断开 ─────────────────────────────────
            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=float(settings.WEBSOCKET_IDLE_TIMEOUT),
                )
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "error", "message": "idle timeout"})
                logger.info("WebSocket 摄像头 idle 超时断开")
                break

            # ── 解析消息 ─────────────────────────────────────────────────────
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "invalid JSON"})
                continue

            msg_type = msg.get("type", "")

            # ── Pong 消息：客户端回复心跳，更新存活时间戳 ─────────────────
            if msg_type == "pong":
                last_pong_at = time.monotonic()
                continue

            # ── Config 消息：配置检测参数 + 模型预热 ──────────────────────────
            if msg_type == "config":
                mode = msg.get("mode", "cpu")
                conf = float(msg.get("conf", 0.25))
                iou = float(msg.get("iou", 0.45))
                image_size = int(msg.get("image_size", 640))
                scene_id = int(msg.get("scene_id", 1))

                # 解析 user_id（前端传入当前登录用户 ID）
                user_id = int(msg.get("user_id", 1))  # 默认使用 admin(id=1) 兜底

                # 创建摄像头实时检测任务（仅首次 config 时创建，避免重复创建）
                if camera_task_id is None:
                    try:
                        db = SessionLocal()
                        task = DetectionTask(
                            user_id=user_id,
                            scene_id=scene_id,
                            task_type="camera",
                            status="processing",
                            conf_threshold=conf,
                            iou_threshold=iou,
                            image_size=image_size,
                        )
                        db.add(task)
                        db.commit()
                        db.refresh(task)
                        camera_task_id = task.id
                        logger.info(
                            "摄像头检测任务已创建: task_id=%s, user_id=%s, scene_id=%s",
                            camera_task_id, user_id, scene_id,
                        )
                    except Exception as e:
                        logger.error("创建摄像头检测任务失败: %s", e)
                        db.rollback()
                        camera_task_id = 0  # 兜底，但此时预警写入仍会失败
                    finally:
                        db.close()

                # 根据灵敏度设置连续帧确认阈值
                sensitivity = msg.get("sensitivity", "medium")
                if sensitivity == "high":
                    required_frames = {"fire": 1, "smoke": 1}
                elif sensitivity == "low":
                    required_frames = {"fire": 5, "smoke": 4}
                else:
                    required_frames = {"fire": 3, "smoke": 2}

                # GPU / CPU 设备映射
                if mode == "gpu":
                    device = "0"
                else:
                    device = "cpu"
                    # CPU 模式自动降低 image_size 加速推理
                    if image_size > 320:
                        image_size = 320

                logger.info(
                    "WebSocket config: mode=%s, device=%s, conf=%.2f, "
                    "iou=%.2f, image_size=%d, scene_id=%d",
                    mode, device, conf, iou, image_size, scene_id,
                )

                # 模型预热：用哑帧触发模型加载和 CUDA 编译
                try:
                    dummy = np.zeros((480, 640, 3), dtype=np.uint8)
                    _, dummy_buf = cv2_imencode(dummy)
                    await asyncio.to_thread(
                        detection_service.detect_frame,
                        dummy_buf, scene_id, conf, iou, image_size, device,
                    )
                    warmed_up = True
                    logger.info("模型预热完成")
                except Exception as e:
                    logger.warning("模型预热失败（将使用非预热模式）: error=%s", e)
                    warmed_up = False  # 预热失败，但仍允许帧检测

                # 无论预热是否成功，都发送 config_ok
                await websocket.send_json({
                    "type": "config_ok",
                    "device": device,
                    "image_size": image_size,
                    "warmed_up": warmed_up,
                })

            # ── Frame 消息：接收帧 → 推理 → 回传结果 ─────────────────────────
            elif msg_type == "frame":
                frame_b64 = msg.get("data", "")
                if not frame_b64:
                    await websocket.send_json({"type": "error", "message": "empty frame data"})
                    continue

                frame_bytes = base64.b64decode(frame_b64)

                # 在线程中执行推理（避免阻塞事件循环）
                t0 = time.time()
                try:
                    result = await asyncio.to_thread(
                        detection_service.detect_frame,
                        frame_bytes, scene_id, conf, iou, image_size, device,
                    )
                except Exception as e:
                    logger.error("帧推理失败: error=%s", e)
                    await websocket.send_json({"type": "error", "message": f"detect failed: {e}"})
                    continue

                inference_ms = int((time.time() - t0) * 1000)

                # ── 连续帧确认：避免单帧误报触发预警 ─────────────────────────
                # 将检测结果转换为 Detection 对象列表
                detections = []
                for det in result.get("detections", []):
                    cls_name = det.get("class", "")
                    # 从 EXPECTED_CLASSES 映射 class_id: fire=0, smoke=1
                    cls_id = 0 if cls_name == "fire" else 1
                    detections.append(Detection(
                        class_id=cls_id,
                        class_name=cls_name,
                        confidence=float(det.get("confidence", 0)),
                        bbox=det.get("bbox", [0, 0, 0, 0]),
                    ))

                # 通过连续帧确认注册表更新状态
                stream_id = f"camera_{id(websocket)}"
                confirmation_states = video_confirmation_registry.update(
                    stream_id, detections, required_frames,
                )

                # 检查是否有类别被确认
                fire_confirmed = confirmation_states.get("fire")
                smoke_confirmed = confirmation_states.get("smoke")
                fire_state = fire_confirmed.confirmed if fire_confirmed else False
                smoke_state = smoke_confirmed.confirmed if smoke_confirmed else False

                # 如果火焰和烟雾都未达到连续帧阈值，将火情等级降级为 safe
                if not fire_state and not smoke_state:
                    result["fire_level"] = "safe"

                # 附带连续帧确认信息
                result["confirmation"] = {
                    "fire": {
                        "consecutive_frames": fire_confirmed.consecutive_frames if fire_confirmed else 0,
                        "required_frames": fire_confirmed.required_frames if fire_confirmed else 3,
                        "confirmed": fire_state,
                    },
                    "smoke": {
                        "consecutive_frames": smoke_confirmed.consecutive_frames if smoke_confirmed else 0,
                        "required_frames": smoke_confirmed.required_frames if smoke_confirmed else 2,
                        "confirmed": smoke_state,
                    },
                }

                # FPS 计算
                fps_counter += 1
                elapsed = time.time() - fps_start
                if elapsed >= 1.0:
                    fps = fps_counter / elapsed
                    fps_counter = 0
                    fps_start = time.time()

                # 构造响应
                result["type"] = "result"
                result["fps"] = round(fps, 1)
                result["inference_time"] = inference_ms
                await websocket.send_json(result)

                # 检测到火情时写入预警表（仅火情等级变化时写入一次）
                fire_level = result.get("fire_level", "")
                if fire_level != last_fire_level and fire_level in ("notice", "warning", "danger"):
                    last_fire_level = fire_level
                    if not camera_task_id:
                        logger.warning("摄像头任务未创建，跳过预警写入")
                    else:
                        db = SessionLocal()
                        try:
                            alert = FireAlert(
                                task_id=camera_task_id or 0,  # 摄像头实时检测任务 ID
                                scene_id=scene_id,
                                fire_level=fire_level,
                                content=f"摄像头实时检测到火情：{fire_level}",
                                suggestion=f"检测到{fire_level}级别火情，请立即确认现场情况",
                                channels=["websocket"],
                                push_status="dispatched",
                            )
                            db.add(alert)
                            db.commit()
                            # 将预警信息附加到 result 中回传给前端
                            result["alert"] = {
                                "alert_id": alert.id,
                                "fire_level": fire_level,
                                "content": alert.content,
                                "suggestion": alert.suggestion,
                                "scene_id": alert.scene_id,
                            }
                            logger.info("火情预警已写入: fire_level=%s, scene_id=%s", fire_level, scene_id)

                            # 广播预警给所有在线连接
                            alert_msg = {
                                "type": "alert",
                                "data": {
                                    "alert_id": alert.id,
                                    "fire_level": fire_level,
                                    "content": alert.content,
                                    "suggestion": alert.suggestion,
                                    "scene_id": alert.scene_id,
                                    "created_at": alert.created_at.isoformat() if alert.created_at else None,
                                },
                            }
                            disconnected: set = set()
                            for conn in _active_connections_set:
                                if conn is not websocket:
                                    try:
                                        await conn.send_json(alert_msg)
                                    except Exception:
                                        disconnected.add(conn)
                            for conn in disconnected:
                                _active_connections_set.discard(conn)
                        except Exception as e:
                            db.rollback()
                            logger.error("写入火情预警失败: %s", e)
                        finally:
                            db.close()

            else:
                await websocket.send_json({
                    "type": "error",
                    "message": f"unknown message type: {msg_type}",
                })

    except WebSocketDisconnect:
        logger.info("WebSocket 摄像头正常断开")
    except Exception as e:
        logger.exception("WebSocket 摄像头异常断开: error=%s", e)
        try:
            await websocket.send_json({"type": "error", "message": f"server error: {e}"})
        except Exception:
            pass
    finally:
        # 取消心跳保活任务
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
        _active_connections = max(0, _active_connections - 1)
        _active_connections_set.discard(websocket)
        logger.info(
            "WebSocket 摄像头连接已关闭: active=%d", _active_connections
        )

        # 将摄像头检测任务标记为已完成
        if camera_task_id:
            try:
                db = SessionLocal()
                task = db.query(DetectionTask).filter(DetectionTask.id == camera_task_id).first()
                if task:
                    task.status = "completed"
                    db.commit()
                    logger.info("摄像头检测任务已标记完成: task_id=%s", camera_task_id)
            except Exception as e:
                logger.error("更新摄像头检测任务状态失败: %s", e)
                try:
                    db.rollback()
                except Exception:
                    pass
            finally:
                try:
                    db.close()
                except Exception:
                    pass


def cv2_imencode(frame: np.ndarray) -> tuple:
    """辅助函数：将 numpy 帧编码为 JPEG 字节，返回 (success, buffer_bytes)"""
    import cv2
    success, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return success, buf.tobytes()
