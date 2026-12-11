"""add dataset table and training fields

Revision ID: 0a1b2c3d4e5f
Revises: f4e15fa41fff
Create Date: 2026-07-23

本迁移实现 Task1 数据库层改造：
1. 新建 datasets 表（用户显式注册的可训练数据集）
2. 为 training_tasks 表新增 dataset_id 与 output_dir 两个列
3. 建立 training_tasks.dataset_id → datasets.id 外键及索引
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0a1b2c3d4e5f'
down_revision: Union[str, None] = 'f4e15fa41fff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. 新建 datasets 表 ───────────────────────────────────────
    # 字段对齐 app/entity/db_models.py 中的 Dataset 模型
    op.create_table(
        'datasets',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False, comment='数据集名称（唯一标识）'),
        sa.Column('file_path', sa.String(length=500), nullable=False, comment='数据集磁盘根目录绝对路径（含 data.yaml）'),
        sa.Column('data_yaml_path', sa.String(length=500), nullable=False, comment='data.yaml 文件绝对路径'),
        sa.Column('class_names', sa.JSON(), nullable=False, comment='类别名列表，如 ["fire","smoke"]'),
        sa.Column('num_classes', sa.Integer(), nullable=False, comment='类别数量'),
        sa.Column('train_count', sa.Integer(), nullable=True, comment='训练集图像数量'),
        sa.Column('val_count', sa.Integer(), nullable=True, comment='验证集图像数量'),
        sa.Column('test_count', sa.Integer(), nullable=True, comment='测试集图像数量'),
        sa.Column('total_size', sa.BigInteger(), nullable=True, comment='数据集磁盘占用字节数'),
        sa.Column('description', sa.Text(), nullable=True, comment='数据集描述'),
        sa.Column('created_by', sa.Integer(), nullable=True, comment='创建人'),
        sa.Column('created_at', sa.DateTime(), nullable=True, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', name='uq_datasets_name'),
    )
    # name 字段唯一索引
    op.create_index(op.f('ix_datasets_name'), 'datasets', ['name'], unique=True)

    # ── 2. training_tasks 表新增 dataset_id / output_dir 列 ────────
    op.add_column(
        'training_tasks',
        sa.Column('dataset_id', sa.Integer(), nullable=True, comment='关联数据集 ID')
    )
    op.add_column(
        'training_tasks',
        sa.Column('output_dir', sa.String(length=500), nullable=True, comment='训练输出目录（用户指定，留空则用默认规则）')
    )

    # ── 3. 外键约束（training_tasks.dataset_id → datasets.id） ─────
    op.create_foreign_key(
        'fk_training_tasks_dataset_id',
        'training_tasks',
        'datasets',
        ['dataset_id'],
        ['id'],
    )

    # ── 4. dataset_id 索引（加速按数据集筛选训练任务） ─────────────
    op.create_index(
        op.f('ix_training_tasks_dataset_id'),
        'training_tasks',
        ['dataset_id'],
        unique=False,
    )


def downgrade() -> None:
    # 回滚顺序与 upgrade 严格相反，先删索引，再删外键，再删列，最后删表

    # 1. 删除 training_tasks.dataset_id 索引
    op.drop_index(op.f('ix_training_tasks_dataset_id'), table_name='training_tasks')

    # 2. 删除外键约束
    op.drop_constraint('fk_training_tasks_dataset_id', 'training_tasks', type_='foreignkey')

    # 3. 删除 training_tasks 新增的两列
    op.drop_column('training_tasks', 'output_dir')
    op.drop_column('training_tasks', 'dataset_id')

    # 4. 删除 datasets 表
    op.drop_index(op.f('ix_datasets_name'), table_name='datasets')
    op.drop_table('datasets')
