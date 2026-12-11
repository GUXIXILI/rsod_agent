"""
数据集 API 路由

提供数据集管理接口：
- POST /api/datasets/upload    — 上传 ZIP 数据集
- GET  /api/datasets           — 数据集列表（分页）
- GET  /api/datasets/{id}      — 数据集详情（含类别与样本数）
- DELETE /api/datasets/{id}    — 删除数据集（含引用校验）
"""
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.deps import get_member_or_admin
from app.core.logger import get_logger
from app.database.session import get_db
from app.entity.schemas import DatasetResponse
from app.services.dataset_service import dataset_service

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
logger = get_logger(__name__)


@router.post("/upload", response_model=DatasetResponse)
async def upload_dataset(
    file: UploadFile = File(..., description="ZIP 格式的 YOLO 数据集"),
    name: str = Form(..., description="数据集名称（全局唯一）"),
    description: Optional[str] = Form(None, description="数据集描述"),
    current_user=Depends(get_member_or_admin),
    db: Session = Depends(get_db),
):
    """
    上传 ZIP 数据集

    接收 YOLO 格式的 ZIP 压缩包，自动解压、解析 data.yaml、
    统计各类别与样本数，写入 datasets 表。
    仅会员及以上角色可上传。
    """
    try:
        dataset = dataset_service.upload_dataset(
            db=db,
            file=file,
            name=name,
            user_id=current_user.id,
            description=description,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )

    return DatasetResponse.model_validate(dataset)


@router.get("", response_model=list[DatasetResponse])
def list_datasets(
    skip: int = Query(default=0, ge=0, description="跳过的记录数"),
    limit: int = Query(default=50, ge=1, le=100, description="每页数量"),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    获取数据集列表（按创建时间倒序，支持分页）

    所有登录用户均可查看。
    """
    datasets = dataset_service.list_datasets(db, skip=skip, limit=limit)
    return [DatasetResponse.model_validate(d) for d in datasets]


@router.get("/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    获取单个数据集详情（含类别列表、各 split 样本数、磁盘占用）

    所有登录用户均可查看。
    """
    dataset = dataset_service.get_dataset(db, dataset_id)
    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"数据集不存在: id={dataset_id}",
        )
    return DatasetResponse.model_validate(dataset)


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: int,
    current_user=Depends(get_member_or_admin),
    db: Session = Depends(get_db),
):
    """
    删除数据集（含磁盘目录清理）

    仅会员及以上角色可删除。若数据集被训练任务引用，拒绝删除。
    """
    try:
        result = dataset_service.delete_dataset(db, dataset_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    return {"code": 200, "message": "数据集已删除", "data": result}