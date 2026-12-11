"""add_alert_handle_fields_and_emergency_email

Revision ID: 695a691ef8ec
Revises: dc83612ff25b
Create Date: 2026-07-23 18:56:45.134069

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '695a691ef8ec'
down_revision: Union[str, None] = 'dc83612ff25b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 为 fire_alerts 表新增告警处理相关字段
    op.add_column('fire_alerts', sa.Column('confirmed_by', sa.Integer(), nullable=True, comment='确认人ID'))
    op.add_column('fire_alerts', sa.Column('confirmed_at', sa.DateTime(), nullable=True, comment='确认时间'))
    op.add_column('fire_alerts', sa.Column('dismissed_by', sa.Integer(), nullable=True, comment='消除人ID'))
    op.add_column('fire_alerts', sa.Column('dismissed_at', sa.DateTime(), nullable=True, comment='消除时间'))
    op.add_column('fire_alerts', sa.Column('dismiss_reason', sa.String(length=200), nullable=True, comment='消除原因（误报/已处理等）'))
    op.add_column('fire_alerts', sa.Column('is_false_alarm', sa.Boolean(), nullable=True, comment='是否为误报'))
    op.create_foreign_key(None, 'fire_alerts', 'users', ['confirmed_by'], ['id'])
    op.create_foreign_key(None, 'fire_alerts', 'users', ['dismissed_by'], ['id'])

    # 为 users 表新增应急联系邮箱字段
    op.add_column('users', sa.Column('emergency_email', sa.String(length=100), nullable=True, comment='应急联系邮箱（接收 danger 级别通知）'))


def downgrade() -> None:
    op.drop_column('users', 'emergency_email')

    op.drop_constraint(None, 'fire_alerts', type_='foreignkey')
    op.drop_constraint(None, 'fire_alerts', type_='foreignkey')
    op.drop_column('fire_alerts', 'is_false_alarm')
    op.drop_column('fire_alerts', 'dismiss_reason')
    op.drop_column('fire_alerts', 'dismissed_at')
    op.drop_column('fire_alerts', 'dismissed_by')
    op.drop_column('fire_alerts', 'confirmed_at')
    op.drop_column('fire_alerts', 'confirmed_by')