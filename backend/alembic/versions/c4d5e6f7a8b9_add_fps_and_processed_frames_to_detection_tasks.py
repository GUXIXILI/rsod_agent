"""add fps and processed_frames to detection_tasks

Revision ID: c4d5e6f7a8b9
Revises: 695a691ef8ec
Create Date: 2026-07-23

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, None] = '695a691ef8ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # detection_tasks 表新增视频检测 FPS 与实际推理帧数字段
    op.add_column('detection_tasks', sa.Column('fps', sa.Float(), nullable=True, comment='输出视频 FPS'))
    op.add_column('detection_tasks', sa.Column('processed_frames', sa.Integer(), nullable=True, server_default=sa.text('0'), comment='实际被模型推理的帧数'))


def downgrade() -> None:
    op.drop_column('detection_tasks', 'processed_frames')
    op.drop_column('detection_tasks', 'fps')
