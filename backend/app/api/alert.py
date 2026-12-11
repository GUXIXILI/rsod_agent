"""
预警管理 API 路由

提供预警的查询、确认、消除和统计功能：
- GET  /api/alerts        — 分页查询预警列表（支持筛选）
- GET  /api/alerts/{id}   — 查询预警详情
- PUT  /api/alerts/{id}/confirm — 确认预警
- PUT  /api/alerts/{id}/dismiss — 消除预警
- GET  /api/alerts/stats  — 预警统计
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, case

from app.api.auth import get_current_user
from app.database.session import get_db
from app.core.logger import get_logger
from app.entity.db_models import FireAlert, User, DetectionTask, DetectionScene, UserRole

logger = get_logger(__name__)

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _require_admin_or_member(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """权限依赖：仅管理员（admin）或会员（member）可操作"""
    # 检查是否为超级管理员
    if current_user.is_superuser:
        return current_user
    # 检查是否有 admin 或 member 角色
    user_roles = db.query(UserRole).filter(
        UserRole.user_id == current_user.id
    ).all()
    role_ids = [ur.role_id for ur in user_roles]
    from app.entity.db_models import Role
    roles = db.query(Role).filter(Role.id.in_(role_ids)).all()
    role_names = [r.name for r in roles]
    if "admin" in role_names or "member" in role_names:
        return current_user
    raise HTTPException(status_code=403, detail="仅管理员和会员可执行此操作")


@router.get("")
def list_alerts(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    fire_level: Optional[str] = Query(None, description="火情等级筛选：safe/notice/warning/danger"),
    handled_status: Optional[str] = Query(None, description="处理状态筛选：unhandled/confirmed/dismissed/resolved"),
    scene_id: Optional[int] = Query(None, description="监控点 ID 筛选"),
    start_date: Optional[str] = Query(None, description="开始日期 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="结束日期 YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    分页查询预警列表
    
    所有登录用户可查看自己关联的预警（通过检测任务关联用户）。
    支持按火情等级、处理状态、监控点、日期范围筛选。
    """
    # 基础查询：关联 DetectionTask，按用户过滤
    query = db.query(FireAlert).join(
        DetectionTask, FireAlert.task_id == DetectionTask.id
    ).filter(DetectionTask.user_id == current_user.id)

    # 可选筛选条件
    if fire_level:
        query = query.filter(FireAlert.fire_level == fire_level)
    if handled_status:
        query = query.filter(FireAlert.handled_status == handled_status)
    if scene_id:
        query = query.filter(FireAlert.scene_id == scene_id)
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            query = query.filter(FireAlert.created_at >= start_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式错误，请使用 YYYY-MM-DD")
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
            query = query.filter(FireAlert.created_at < end_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式错误，请使用 YYYY-MM-DD")

    # 总数
    total = query.count()

    # 统计摘要（各级别数量）
    stats_query = db.query(
        FireAlert.fire_level,
        func.count(FireAlert.id).label("count")
    ).join(
        DetectionTask, FireAlert.task_id == DetectionTask.id
    ).filter(DetectionTask.user_id == current_user.id)
    if scene_id:
        stats_query = stats_query.filter(FireAlert.scene_id == scene_id)
    stats_rows = stats_query.group_by(FireAlert.fire_level).all()
    level_counts = {row.fire_level: row.count for row in stats_rows}

    # 分页
    items = query.order_by(FireAlert.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()

    # 序列化结果
    result_items = []
    for alert in items:
        scene_name = None
        if alert.scene_id:
            scene = db.query(DetectionScene).filter(DetectionScene.id == alert.scene_id).first()
            scene_name = scene.name if scene else None

        result_items.append({
            "id": alert.id,
            "task_id": alert.task_id,
            "scene_id": alert.scene_id,
            "scene_name": scene_name,
            "fire_level": alert.fire_level,
            "content": alert.content,
            "suggestion": alert.suggestion,
            "handled_status": alert.handled_status,
            "push_status": alert.push_status,
            "is_false_alarm": alert.is_false_alarm if alert.is_false_alarm is not None else False,
            "confirmed_by": alert.confirmed_by,
            "confirmed_at": alert.confirmed_at.isoformat() if alert.confirmed_at else None,
            "dismissed_by": alert.dismissed_by,
            "dismissed_at": alert.dismissed_at.isoformat() if alert.dismissed_at else None,
            "dismiss_reason": alert.dismiss_reason,
            "created_at": alert.created_at.isoformat() if alert.created_at else None,
            "handled_at": alert.handled_at.isoformat() if alert.handled_at else None,
        })

    return {
        "items": result_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "level_counts": level_counts,
    }


@router.get("/stats")
def get_alert_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取预警统计数据：今日/本周/本月各级别数量、未处理数、误报率"""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)

    def _count_alerts(start_time, level=None, extra_filter=None):
        q = db.query(func.count(FireAlert.id)).join(
            DetectionTask, FireAlert.task_id == DetectionTask.id
        ).filter(
            DetectionTask.user_id == current_user.id,
            FireAlert.created_at >= start_time,
        )
        if level:
            q = q.filter(FireAlert.fire_level == level)
        if extra_filter is not None:
            q = q.filter(extra_filter)
        return q.scalar() or 0

    # 今日统计
    today_total = _count_alerts(today_start)
    today_notice = _count_alerts(today_start, "notice")
    today_warning = _count_alerts(today_start, "warning")
    today_danger = _count_alerts(today_start, "danger")

    # 本周统计
    week_total = _count_alerts(week_start)

    # 本月统计
    month_total = _count_alerts(month_start)

    # 未处理数
    unhandled = db.query(func.count(FireAlert.id)).join(
        DetectionTask, FireAlert.task_id == DetectionTask.id
    ).filter(
        DetectionTask.user_id == current_user.id,
        FireAlert.handled_status == "unhandled",
    ).scalar() or 0

    # 误报率（本月）
    month_false_alarms = _count_alerts(month_start, extra_filter=FireAlert.is_false_alarm == True)
    false_alarm_rate = round(month_false_alarms / max(month_total, 1), 4)

    return {
        "today": {
            "total": today_total,
            "notice": today_notice,
            "warning": today_warning,
            "danger": today_danger,
        },
        "week": {"total": week_total},
        "month": {"total": month_total},
        "unhandled": unhandled,
        "false_alarm_rate": false_alarm_rate,
    }


@router.get("/{alert_id}")
def get_alert_detail(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询预警详情（含关联 task 和 scene 信息）"""
    alert = db.query(FireAlert).filter(FireAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="预警不存在")

    # 验证权限：只能查看自己关联的预警
    task = db.query(DetectionTask).filter(DetectionTask.id == alert.task_id).first()
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权限查看此预警")

    scene_name = None
    if alert.scene_id:
        scene = db.query(DetectionScene).filter(DetectionScene.id == alert.scene_id).first()
        scene_name = scene.name if scene else None

    # 获取确认人和消除人姓名
    confirmer_name = None
    if alert.confirmed_by:
        confirmer = db.query(User).filter(User.id == alert.confirmed_by).first()
        confirmer_name = confirmer.username if confirmer else None

    dismisser_name = None
    if alert.dismissed_by:
        dismisser = db.query(User).filter(User.id == alert.dismissed_by).first()
        dismisser_name = dismisser.username if dismisser else None

    return {
        "id": alert.id,
        "task_id": alert.task_id,
        "scene_id": alert.scene_id,
        "scene_name": scene_name,
        "fire_level": alert.fire_level,
        "content": alert.content,
        "suggestion": alert.suggestion,
        "channels": alert.channels,
        "push_status": alert.push_status,
        "pushed_at": alert.pushed_at.isoformat() if alert.pushed_at else None,
        "handled_status": alert.handled_status,
        "handled_at": alert.handled_at.isoformat() if alert.handled_at else None,
        "is_false_alarm": alert.is_false_alarm if alert.is_false_alarm is not None else False,
        "confirmed_by": alert.confirmed_by,
        "confirmed_at": alert.confirmed_at.isoformat() if alert.confirmed_at else None,
        "dismissed_by": alert.dismissed_by,
        "dismissed_at": alert.dismissed_at.isoformat() if alert.dismissed_at else None,
        "dismiss_reason": alert.dismiss_reason,
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
        "confirmer_name": confirmer_name,
        "dismisser_name": dismisser_name,
    }


@router.put("/{alert_id}/confirm")
def confirm_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_admin_or_member),
):
    """确认预警（仅管理员和会员可操作）"""
    alert = db.query(FireAlert).filter(FireAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="预警不存在")

    if alert.handled_status != "unhandled":
        raise HTTPException(status_code=400, detail="该预警已被处理，无法重复确认")

    alert.confirmed_by = current_user.id
    alert.confirmed_at = datetime.now(timezone.utc)
    alert.handled_status = "confirmed"
    db.commit()
    db.refresh(alert)

    logger.info("预警已确认: alert_id=%s, user=%s", alert_id, current_user.username)
    return {"message": "预警已确认", "alert_id": alert_id}


@router.put("/{alert_id}/dismiss")
def dismiss_alert(
    alert_id: int,
    reason: str = Query("", description="消除原因"),
    is_false_alarm: bool = Query(False, description="是否为误报"),
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_admin_or_member),
):
    """消除预警（仅管理员和会员可操作）"""
    alert = db.query(FireAlert).filter(FireAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="预警不存在")

    if alert.handled_status == "resolved":
        raise HTTPException(status_code=400, detail="该预警已被消除，无法重复操作")

    alert.dismissed_by = current_user.id
    alert.dismissed_at = datetime.now(timezone.utc)
    alert.dismiss_reason = reason or "已处理"
    alert.is_false_alarm = is_false_alarm
    alert.handled_status = "resolved"
    alert.handled_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)

    logger.info("预警已消除: alert_id=%s, user=%s, reason=%s, is_false_alarm=%s",
                alert_id, current_user.username, reason, is_false_alarm)
    return {"message": "预警已消除", "alert_id": alert_id}