"""
通知分发服务模块

负责火情预警的多渠道通知分发：
- notice 级别：仅站内信
- warning 级别：站内信 + 邮件
- danger 级别：站内信 + 邮件 + 短信（预留）
"""

import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timezone
from typing import Optional

from app.config.settings import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


class NotificationService:
    """通知分发服务，负责多渠道预警通知"""

    def send_email(self, to_email: str, subject: str, body: str) -> bool:
        """
        通过 SMTP 发送邮件通知
        
        若 SMTP 未配置（host 为空），静默跳过并返回 False
        """
        smtp_host = getattr(settings, "SMTP_HOST", None)
        if not smtp_host:
            logger.debug("SMTP 未配置，跳过邮件发送")
            return False

        try:
            msg = MIMEText(body, "html", "utf-8")
            msg["Subject"] = subject
            msg["From"] = getattr(settings, "SMTP_FROM", "")
            msg["To"] = to_email

            smtp_port = int(getattr(settings, "SMTP_PORT", 587))
            smtp_user = getattr(settings, "SMTP_USER", "")
            smtp_password = getattr(settings, "SMTP_PASSWORD", "")

            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.send_message(msg)

            logger.info("邮件通知已发送: to=%s, subject=%s", to_email, subject)
            return True
        except Exception as e:
            logger.error("邮件发送失败: to=%s, error=%s", to_email, e)
            return False

    def dispatch_alert(self, alert, db) -> None:
        """
        根据预警等级分发通知
        
        分发规则：
        - notice: 仅站内信（已在 alert_service 中处理）
        - warning: 站内信 + 邮件
        - danger: 站内信 + 邮件 + 短信（预留）
        """
        from app.entity.db_models import User

        fire_level = getattr(alert, "fire_level", "safe")
        if fire_level not in ("warning", "danger"):
            return

        # 查询该预警关联的检测任务所属用户
        user = None
        if hasattr(alert, "task") and alert.task:
            user = db.query(User).filter(User.id == alert.task.user_id).first()

        if not user:
            return

        # 优先使用应急联系邮箱，其次使用注册邮箱
        emergency_email = getattr(user, "emergency_email", None)
        to_email = emergency_email or user.email

        # 构建邮件内容
        subject_map = {
            "warning": "【火灾预警】检测到火情 - 警告级别",
            "danger": "【火灾预警】检测到严重火情 - 危险级别",
        }
        subject = subject_map.get(fire_level, "【火灾预警】火情通知")

        body = self._build_email_body(alert, fire_level, user)
        self.send_email(to_email, subject, body)

    def _build_email_body(self, alert, fire_level: str, user) -> str:
        """构建 HTML 邮件正文"""
        level_color = {"warning": "#E6A23C", "danger": "#F56C6C", "notice": "#409EFF"}
        color = level_color.get(fire_level, "#909399")

        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: {color};">火灾烟雾检测系统 - 火情预警</h2>
            <hr>
            <table style="border-collapse: collapse; width: 100%;">
                <tr><td style="padding: 8px; font-weight: bold;">火情等级</td>
                    <td style="padding: 8px; color: {color}; font-weight: bold;">{fire_level.upper()}</td></tr>
                <tr><td style="padding: 8px; font-weight: bold;">预警内容</td>
                    <td style="padding: 8px;">{getattr(alert, 'content', '')}</td></tr>
                <tr><td style="padding: 8px; font-weight: bold;">处置建议</td>
                    <td style="padding: 8px;">{getattr(alert, 'suggestion', '')}</td></tr>
                <tr><td style="padding: 8px; font-weight: bold;">监控点 ID</td>
                    <td style="padding: 8px;">{getattr(alert, 'scene_id', '')}</td></tr>
                <tr><td style="padding: 8px; font-weight: bold;">检测时间</td>
                    <td style="padding: 8px;">{getattr(alert, 'created_at', datetime.now(timezone.utc))}</td></tr>
            </table>
            <hr>
            <p style="color: #909399; font-size: 12px;">
                此邮件由火灾烟雾智能检测系统自动发送，请勿回复。<br>
                如需处理预警，请登录系统操作。
            </p>
        </body>
        </html>
        """


# 全局单例
notification_service = NotificationService()