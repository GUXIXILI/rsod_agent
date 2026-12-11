"""
数据集服务层

封装 YOLO 数据集的注册、解析、统计、查询、删除等业务逻辑：
- 上传 ZIP 数据集 → 自动解压 → 定位 data.yaml → 解析元信息 → 统计图像与磁盘占用 → 写入 datasets 表
- 列表查询、单条查询、删除（含训练任务引用校验，避免误删被引用的数据集）

本服务只负责"数据集资源本身"的元信息管理；训练任务的创建与调度由 training_service 负责。
所有磁盘操作均发生在 settings.DATASET_BASE_DIR 之下，确保数据集文件统一归档、可清理。
异常处理原则：upload_dataset 任何步骤失败都要清理已解压目录与临时文件，避免残留半成品。
"""
import os
import shutil
import zipfile
import tempfile
from pathlib import Path
from typing import Optional

import yaml
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.logger import get_logger
from app.entity.db_models import Dataset, TrainingTask


logger = get_logger(__name__)


# 支持的图像扩展名（YOLO 数据集常见格式）
_SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff"}

# 合法的 ZIP 上传 content_type（不同浏览器/系统可能返回不同 MIME）
_VALID_ZIP_CONTENT_TYPES = {
    "application/zip",
    "application/x-zip-compressed",
    "application/zip-compressed",
    "multipart/x-zip",
}

# _extract_dataset_root 递归查找的最大深度（不含解压根目录本身）
_MAX_ROOT_SEARCH_DEPTH = 3


class DatasetService:
    """数据集服务

    提供数据集全生命周期管理：上传解压 → 元信息解析 → 持久化 → 查询 → 删除。
    所有方法均接受外部 Session（由调用方管理事务边界），保证服务本身无状态、可复用。
    """

    # ══════════════════════════════════════════════════════════════
    # 上传与注册
    # ══════════════════════════════════════════════════════════════

    def upload_dataset(
        self,
        db: Session,
        file: UploadFile,
        name: str,
        user_id: int,
        description: str = None,
    ) -> Dataset:
        """上传 ZIP 数据集，自动解压、解析、写入数据库

        整体流程：
          1. 校验 name 非空且不重复；
          2. 校验上传文件为 ZIP 格式（扩展名 + content_type）；
          3. 保存到临时文件 → 解压到 settings.DATASET_BASE_DIR/{name}/；
          4. 定位 data.yaml 所在目录（兼容 ZIP 多包一层的场景）；
          5. 解析 data.yaml 元信息、统计各 split 图像数量与磁盘占用；
          6. 创建 Dataset 记录并提交事务。

        Args:
            db: 数据库会话（事务由调用方管理；本方法内部会 commit/rollback）
            file: FastAPI UploadFile 对象（必须是 ZIP）
            name: 数据集名称（全局唯一，将作为磁盘目录名）
            user_id: 创建人用户 ID
            description: 数据集描述（可选）

        Returns:
            Dataset: 已持久化的数据集 ORM 对象

        Raises:
            ValueError: name 为空 / name 重复 / 文件非 ZIP / 找不到 data.yaml / 解压失败等
        """
        # ── 1. 名称校验 ──────────────────────────────────────────────
        if not name or not name.strip():
            raise ValueError("数据集名称不能为空")
        name = name.strip()

        existing = db.query(Dataset).filter(Dataset.name == name).first()
        if existing:
            raise ValueError(f"数据集名称已存在: {name}")

        # ── 2. 文件类型校验 ───────────────────────────────────────────
        filename = file.filename or ""
        if not filename.lower().endswith(".zip"):
            raise ValueError("上传文件必须是 .zip 格式")
        # content_type 校验：不同浏览器可能返回不同 MIME，允许常见的几种
        content_type = (file.content_type or "").lower()
        if content_type and content_type not in _VALID_ZIP_CONTENT_TYPES:
            raise ValueError(f"上传文件 content_type 不合法: {content_type}")

        # ── 3. 准备目标目录 ───────────────────────────────────────────
        # settings.DATASET_BASE_DIR 默认为 "datasets"，需解析为绝对路径
        base_dir = Path(settings.DATASET_BASE_DIR).resolve()
        base_dir.mkdir(parents=True, exist_ok=True)
        target_dir = base_dir / name
        if target_dir.exists():
            # 同名目录残留（可能来自上次失败的上传），先清理再解压
            logger.warning(f"目标目录已存在，先清理: {target_dir}")
            shutil.rmtree(target_dir, ignore_errors=True)

        tmp_path = None
        try:
            # ── 4. 保存上传 ZIP 到临时文件 ────────────────────────────
            # delete=False 由我们手动清理，避免 Windows 下文件占用问题
            with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
                tmp_path = tmp.name
                # 流式写入，避免大文件一次性读入内存
                while True:
                    chunk = file.file.read(1024 * 1024)  # 1MB chunks
                    if not chunk:
                        break
                    tmp.write(chunk)
            logger.info(f"ZIP 已保存到临时文件: {tmp_path}")

            # ── 5. 解压到目标目录 ─────────────────────────────────────
            try:
                with zipfile.ZipFile(tmp_path, "r") as zf:
                    zf.extractall(target_dir)
            except zipfile.BadZipFile as exc:
                raise ValueError(f"ZIP 文件损坏或格式不正确: {exc}") from exc
            logger.info(f"ZIP 已解压到: {target_dir}")

            # ── 6. 定位 data.yaml 所在目录 ───────────────────────────
            dataset_root = self._extract_dataset_root(target_dir)
            if dataset_root is None:
                # 按规范使用统一的错误信息
                raise ValueError("数据集格式错误：未找到 data.yaml")
            yaml_path = dataset_root / "data.yaml"

            # ── 7. 解析 data.yaml 元信息 ────────────────────────────
            parsed = self._parse_data_yaml(str(yaml_path))
            class_names = parsed["class_names"]
            num_classes = parsed["num_classes"]
            yaml_data = parsed["yaml_data"]

            # ── 8. 统计各 split 图像数量 ─────────────────────────────
            counts = self._count_images(dataset_root, yaml_data)

            # ── 9. 统计磁盘占用 ─────────────────────────────────────
            total_size = self._calc_dir_size(target_dir)

            # ── 10. 写入数据库 ──────────────────────────────────────
            dataset = Dataset(
                name=name,
                file_path=str(target_dir),
                data_yaml_path=str(yaml_path),
                class_names=class_names,
                num_classes=num_classes,
                train_count=counts["train_count"],
                val_count=counts["val_count"],
                test_count=counts["test_count"],
                total_size=total_size,
                description=description,
                created_by=user_id,
            )
            db.add(dataset)
            db.commit()
            db.refresh(dataset)
            logger.info(
                f"数据集注册成功: id={dataset.id}, name={name}, "
                f"num_classes={num_classes}, "
                f"train={counts['train_count']}, val={counts['val_count']}, "
                f"test={counts['test_count']}, size={total_size}"
            )
            return dataset

        except Exception:
            # 任何步骤失败都清理已解压的目标目录，避免残留半成品
            logger.exception(f"数据集上传失败，清理目标目录: {target_dir}")
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            # 数据库事务回滚（防止脏数据进入 datasets 表）
            db.rollback()
            raise

        finally:
            # ── 11. 清理临时 ZIP 文件 ────────────────────────────────
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError as exc:
                    logger.warning(f"清理临时文件失败: {tmp_path}, {exc}")

    # ══════════════════════════════════════════════════════════════
    # data.yaml 解析与统计辅助
    # ══════════════════════════════════════════════════════════════

    def _parse_data_yaml(self, yaml_path: str) -> dict:
        """解析 data.yaml，提取类别名、类别数与路径配置

        YOLO data.yaml 中 names 字段可能是：
          - 列表形式：names: ["fire", "smoke"]
          - 字典形式：names: {0: "fire", 1: "smoke"}
        本方法统一转为列表返回，保证调用方无需关心原始格式。

        Args:
            yaml_path: data.yaml 文件绝对路径

        Returns:
            dict: {
                "class_names": list[str],   # 类别名列表（按索引顺序）
                "num_classes": int,         # 类别数量（yaml 中 nc 字段优先，否则用 len(names)）
                "yaml_data": dict,          # data.yaml 完整内容（供后续路径解析使用）
            }

        Raises:
            ValueError: yaml 文件不存在 / 解析失败 / names 字段缺失或格式不支持
        """
        yaml_file = Path(yaml_path)
        if not yaml_file.is_file():
            raise ValueError(f"data.yaml 文件不存在: {yaml_path}")

        try:
            with open(yaml_file, "r", encoding="utf-8") as f:
                yaml_data = yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            raise ValueError(f"data.yaml 解析失败: {exc}") from exc

        if not isinstance(yaml_data, dict):
            raise ValueError("data.yaml 顶层必须是映射（dict）结构")

        # ── names 字段：列表 or 字典，统一转为列表 ──────────────────
        names_field = yaml_data.get("names")
        if names_field is None:
            raise ValueError("data.yaml 缺少 names 字段")
        if isinstance(names_field, list):
            class_names = [str(n) for n in names_field]
        elif isinstance(names_field, dict):
            # 字典形式：按 key 排序后取 value，保证索引顺序与 key 对应
            sorted_items = sorted(names_field.items(), key=lambda kv: str(kv[0]))
            class_names = [str(v) for _, v in sorted_items]
        else:
            raise ValueError(f"data.yaml names 字段格式不支持: {type(names_field)}")

        # ── num_classes：nc 字段优先，否则用 len(names) ─────────────
        num_classes = yaml_data.get("nc")
        if not isinstance(num_classes, int):
            num_classes = len(class_names)

        logger.debug(
            f"解析 data.yaml 完成: class_names={class_names}, num_classes={num_classes}"
        )
        return {
            "class_names": class_names,
            "num_classes": num_classes,
            "yaml_data": yaml_data,
        }

    def _count_images(self, dataset_dir: Path, yaml_data: dict) -> dict:
        """根据 data.yaml 路径配置统计各 split 的图像数量

        路径解析规则（与 YOLO 训练框架一致）：
          1. 若 split 路径（train/val/test）为绝对路径，直接使用；
          2. 若 yaml 中存在 path 字段：
             - path 为绝对路径 → split 相对于 path 解析；
             - path 为相对路径 → 相对于 data.yaml 所在目录解析 path，split 再相对于 path；
          3. 否则 split 相对于 data.yaml 所在目录解析。
        若按上述规则解析后路径不存在，回退到 data.yaml 所在目录再解析一次，
        以兼容 ZIP 上传后 path 字段仍指向原机器绝对路径的场景。

        Args:
            dataset_dir: data.yaml 所在目录（Path 对象）
            yaml_data: _parse_data_yaml 返回的 yaml_data 字段

        Returns:
            dict: {"train_count": int, "val_count": int, "test_count": int}
                  缺失的 split 视为 0
        """
        # 解析 path 字段（数据集根路径提示，可能为绝对或相对路径）
        path_field = yaml_data.get("path")
        base_path: Optional[Path] = None
        if path_field:
            path_obj = Path(str(path_field))
            if path_obj.is_absolute():
                base_path = path_obj
            else:
                base_path = (dataset_dir / path_obj).resolve()

        def _count_images_in_dir(dir_path: Path) -> int:
            """递归统计目录下所有支持扩展名的图像文件数量"""
            if not dir_path.exists() or not dir_path.is_dir():
                return 0
            count = 0
            for entry in dir_path.rglob("*"):
                if entry.is_file() and entry.suffix.lower() in _SUPPORTED_IMAGE_EXTS:
                    count += 1
            return count

        def _count_split(split_key: str) -> int:
            """统计单个 split 的图像数量"""
            split_value = yaml_data.get(split_key)
            if not split_value:
                return 0
            split_path = Path(str(split_value))

            # 绝对路径：直接使用，但若不存在则回退到 yaml 目录解析（兼容跨机器迁移）
            if split_path.is_absolute():
                if split_path.exists():
                    return _count_images_in_dir(split_path) if split_path.is_dir() else 0
                # 绝对路径不存在（可能是原机器路径），回退到 yaml 目录解析
                logger.warning(
                    f"split {split_key} 绝对路径不存在，回退到 yaml 目录: {split_path}"
                )
                fallback = (dataset_dir / split_path.name).resolve()
                return _count_images_in_dir(fallback)

            # 相对路径：优先相对于 path 字段，其次相对于 yaml 目录
            anchors = []
            if base_path is not None:
                anchors.append(base_path)
            anchors.append(dataset_dir)

            for anchor in anchors:
                resolved = (anchor / split_path).resolve()
                if resolved.exists() and resolved.is_dir():
                    return _count_images_in_dir(resolved)

            logger.warning(
                f"split 路径不存在: {split_key}={split_path}, anchors={anchors}"
            )
            return 0

        train_count = _count_split("train")
        val_count = _count_split("val")
        test_count = _count_split("test")
        return {
            "train_count": train_count,
            "val_count": val_count,
            "test_count": test_count,
        }

    def _calc_dir_size(self, dir_path: Path) -> int:
        """递归计算目录总字节数

        使用 os.walk 遍历所有子目录，累加每个文件的大小。
        文件可能在统计过程中被删除或权限不足，跳过即可，不影响整体统计。

        Args:
            dir_path: 待统计的目录路径

        Returns:
            int: 目录下所有文件大小之和（字节）；目录不存在返回 0
        """
        if not dir_path.exists():
            return 0
        total = 0
        for root, _dirs, files in os.walk(dir_path):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    total += os.path.getsize(fpath)
                except OSError as exc:
                    # 文件可能在统计过程中被删除/权限不足，跳过即可
                    logger.debug(f"获取文件大小失败，跳过: {fpath}, {exc}")
        return total

    # ══════════════════════════════════════════════════════════════
    # 查询与删除
    # ══════════════════════════════════════════════════════════════

    def list_datasets(
        self,
        db: Session,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Dataset]:
        """查询数据集列表（按创建时间倒序，支持分页）

        Args:
            db: 数据库会话
            skip: 跳过的记录数（默认 0）
            limit: 每页数量（默认 50）

        Returns:
            list[Dataset]: 数据集 ORM 对象列表
        """
        return (
            db.query(Dataset)
            .order_by(Dataset.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_dataset(self, db: Session, dataset_id: int) -> Optional[Dataset]:
        """根据 ID 查询单个数据集

        Args:
            db: 数据库会话
            dataset_id: 数据集 ID

        Returns:
            Dataset: 数据集 ORM 对象；不存在返回 None
        """
        return db.query(Dataset).filter(Dataset.id == dataset_id).first()

    def delete_dataset(self, db: Session, dataset_id: int) -> dict:
        """删除数据集（含磁盘目录与数据库记录）

        删除前会检查是否有 TrainingTask 引用此数据集，若有则拒绝删除，
        避免破坏已存在的训练任务对数据集路径的依赖。

        Args:
            db: 数据库会话
            dataset_id: 待删除数据集 ID

        Returns:
            dict: {"deleted": True, "dataset_id": int, "name": str}

        Raises:
            ValueError: 数据集不存在 / 被训练任务引用
        """
        dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            raise ValueError(f"数据集不存在: id={dataset_id}")

        # ── 引用校验：被训练任务引用时禁止删除 ─────────────────────
        ref_count = (
            db.query(TrainingTask)
            .filter(TrainingTask.dataset_id == dataset_id)
            .count()
        )
        if ref_count > 0:
            # 按规范使用统一的错误信息
            raise ValueError("数据集被训练任务引用，无法删除")

        # ── 删除磁盘目录 ───────────────────────────────────────────
        dir_path = dataset.file_path
        if dir_path and os.path.exists(dir_path):
            try:
                shutil.rmtree(dir_path)
                logger.info(f"已删除数据集磁盘目录: {dir_path}")
            except OSError as exc:
                # 磁盘删除失败不阻断数据库清理，但需记录警告
                logger.warning(f"删除数据集磁盘目录失败: {dir_path}, {exc}")

        # ── 删除数据库记录 ─────────────────────────────────────────
        name = dataset.name
        db.delete(dataset)
        db.commit()
        logger.info(f"数据集已删除: id={dataset_id}, name={name}")
        return {"deleted": True, "dataset_id": dataset_id, "name": name}

    # ══════════════════════════════════════════════════════════════
    # 解压目录定位
    # ══════════════════════════════════════════════════════════════

    def _extract_dataset_root(self, extract_dir: Path) -> Optional[Path]:
        """在解压后的目录中定位包含 data.yaml 的数据集根目录

        兼容 ZIP 多包一层目录的常见结构：
          - 情况 A：ZIP 直接打包 data.yaml → 解压根目录即根；
          - 情况 B：解压根目录下只有一个子目录且子目录含 data.yaml → 该子目录为根；
          - 情况 C：解压根目录下存在 yolo_dataset/ 且含 data.yaml → 该子目录为根；
          - 情况 D：以上均不匹配 → 递归查找（最多 _MAX_ROOT_SEARCH_DEPTH 层）第一个含 data.yaml 的目录。

        Args:
            extract_dir: ZIP 解压根目录

        Returns:
            Optional[Path]: 包含 data.yaml 的目录；找不到返回 None
        """
        if not extract_dir.exists():
            return None

        # ── 情况 A：解压根目录直接含 data.yaml ─────────────────────
        if (extract_dir / "data.yaml").is_file():
            return extract_dir

        # ── 情况 B：解压根目录下只有一个子目录，且子目录含 data.yaml ─
        subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
        if len(subdirs) == 1 and (subdirs[0] / "data.yaml").is_file():
            return subdirs[0]

        # ── 情况 C：解压根目录下有 yolo_dataset/ 且含 data.yaml ─────
        yolo_dir = extract_dir / "yolo_dataset"
        if yolo_dir.is_dir() and (yolo_dir / "data.yaml").is_file():
            return yolo_dir

        # ── 情况 D：递归查找（最多 _MAX_ROOT_SEARCH_DEPTH 层）──────
        for root, _dirs, files in os.walk(extract_dir):
            root_path = Path(root)
            # 计算相对深度，避免无限下钻
            try:
                rel_depth = len(root_path.relative_to(extract_dir).parts)
            except ValueError:
                # root_path 不在 extract_dir 之下（理论上不会发生），跳过
                continue
            if rel_depth >= _MAX_ROOT_SEARCH_DEPTH:
                continue
            if "data.yaml" in files:
                return root_path

        logger.warning(f"未在解压目录中找到 data.yaml: {extract_dir}")
        return None


# 全局单例
dataset_service = DatasetService()
