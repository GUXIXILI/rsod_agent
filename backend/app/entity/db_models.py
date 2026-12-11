"""
数据库模型定义（共 18 张表）
表结构总览：
  用户权限：users, user_configs, roles, permissions, user_roles, role_permissions
  检测业务：detection_scenes, detection_tasks, detection_results
  模型管理：datasets, training_tasks, training_metrics, model_versions
  智能体：  chat_sessions, chat_messages
  系统运维：operation_logs
  认证令牌：refresh_tokens
  火灾预警：fire_alerts
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey,
    JSON, Text, Boolean, BigInteger, func
)
from sqlalchemy.orm import relationship
from app.database.session import Base


# ══════════════════════════════════════════════════════════════
# 一、用户与权限（RBAC）
# ══════════════════════════════════════════════════════════════

class User(Base):
    """用户表"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True, comment="用户名")
    nickname = Column(String(50), nullable=True, comment="昵称（用户自定义显示名）")
    email = Column(String(100), unique=True, nullable=False, index=True, comment="邮箱")
    hashed_password = Column(String(255), nullable=False, comment="加密密码")
    phone = Column(String(20), nullable=True, comment="手机号")
    avatar = Column(String(500), nullable=True, comment="头像 URL")
    is_active = Column(Boolean, default=True, comment="是否启用")
    is_superuser = Column(Boolean, default=False, comment="是否超级管理员")
    emergency_email = Column(String(100), nullable=True, comment="应急联系邮箱（接收 danger 级别通知）")
    last_login_at = Column(DateTime, nullable=True, comment="最后登录时间")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    # 关联
    user_roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan")
    detection_tasks = relationship("DetectionTask", back_populates="user")
    training_tasks = relationship("TrainingTask", back_populates="user")
    chat_sessions = relationship("ChatSession", back_populates="user")
    operation_logs = relationship("OperationLog", back_populates="user")
    user_config = relationship("UserConfig", back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserConfig(Base):
    """用户配置表 — 存储用户个性化设置（如 Agent 模式）"""
    __tablename__ = "user_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, comment="用户ID")
    agent_mode = Column(String(20), default="single", nullable=False, comment="Agent模式: single/multi")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    # 关联
    user = relationship("User", back_populates="user_config")


class Role(Base):
    """角色表"""
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False, comment="角色标识，如 admin/operator/viewer")
    display_name = Column(String(100), nullable=False, comment="角色显示名，如 管理员/操作员/访客")
    description = Column(String(500), nullable=True, comment="角色描述")
    is_system = Column(Boolean, default=False, comment="是否系统内置角色（不可删除）")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    # 关联
    user_roles = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")
    role_permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")


class Permission(Base):
    """权限表"""
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(100), unique=True, nullable=False, comment="权限编码，如 detection:task:create")
    name = Column(String(100), nullable=False, comment="权限名称")
    module = Column(String(50), nullable=False, comment="所属模块：auth/detection/training/agent/system")
    description = Column(String(500), nullable=True, comment="权限描述")

    # 关联
    role_permissions = relationship("RolePermission", back_populates="permission", cascade="all, delete-orphan")


class UserRole(Base):
    """用户-角色关联表（多对多）"""
    __tablename__ = "user_roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="user_roles")
    role = relationship("Role", back_populates="user_roles")


class RolePermission(Base):
    """角色-权限关联表（多对多）"""
    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    permission_id = Column(Integer, ForeignKey("permissions.id"), nullable=False, index=True)

    role = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")


# ══════════════════════════════════════════════════════════════
# 二、检测业务
# ══════════════════════════════════════════════════════════════

class DetectionScene(Base):
    """检测场景配置表
    火灾烟雾检测场景，决定使用哪个模型、检测哪些类别
    """
    __tablename__ = "detection_scenes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False, comment="场景标识，如 fire_smoke")
    display_name = Column(String(100), nullable=False, comment="场景显示名，如 火灾烟雾检测")
    description = Column(Text, nullable=True, comment="场景描述")
    category = Column(String(50), nullable=False, comment="场景分类：fire")
    class_names = Column(JSON, nullable=False, comment="类别列表，如 [\"fire\",\"smoke\"]")
    class_names_cn = Column(JSON, nullable=True, comment="类别中文名映射，如 {\"fire\":\"火焰\",\"smoke\":\"烟雾\"}")
    is_active = Column(Boolean, default=True, comment="是否启用")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 火灾监控点信息
    location_type = Column(String(50), nullable=True, comment="监控点类型：warehouse/forest/factory/building/site")
    address = Column(String(500), nullable=True, comment="监控点详细地址")
    camera_count = Column(Integer, default=1, comment="摄像头数量")

    # 关联
    detection_tasks = relationship("DetectionTask", back_populates="scene")
    model_versions = relationship("ModelVersion", back_populates="scene")
    training_tasks = relationship("TrainingTask", back_populates="scene")
    fire_alerts = relationship("FireAlert", back_populates="scene", cascade="all, delete-orphan")


class DetectionTask(Base):
    """检测任务表 — 每次检测操作生成一条任务记录"""
    __tablename__ = "detection_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="操作用户")
    scene_id = Column(Integer, ForeignKey("detection_scenes.id"), nullable=False, index=True, comment="使用的检测场景")
    model_version_id = Column(Integer, ForeignKey("model_versions.id"), nullable=True, comment="使用的模型版本")
    task_type = Column(String(20), nullable=False, comment="检测类型：single/batch/folder/video/camera")
    status = Column(String(20), default="pending", comment="状态：pending/processing/completed/failed")
    progress = Column(Integer, default=0, comment="处理进度 0-100")

    # 检测统计
    total_images = Column(Integer, default=0, comment="处理图像总数")
    total_objects = Column(Integer, default=0, comment="检测到目标总数")
    total_inference_time = Column(Float, default=0, comment="总推理耗时（ms）")

    # 检测参数
    conf_threshold = Column(Float, default=0.25, comment="置信度阈值")
    iou_threshold = Column(Float, default=0.45, comment="NMS IoU 阈值")
    image_size = Column(Integer, default=640, comment="推理图像尺寸")

    # 错误信息
    error_message = Column(Text, nullable=True, comment="失败时的错误信息")

    # 分析与建议（AI 生成）
    analysis_report = Column(Text, nullable=True, comment="分析报告（Markdown 格式）")
    analysis_suggestion = Column(Text, nullable=True, comment="专业建议")
    risk_level = Column(String(20), nullable=True, comment="火情等级：safe/notice/warning/danger")
    fire_level = Column(String(20), nullable=True, comment="火情等级（冗余字段，同 risk_level）")
    fire_area = Column(Float, nullable=True, comment="火焰像素面积占比 0~1")
    smoke_area = Column(Float, nullable=True, comment="烟雾像素面积占比 0~1")
    fire_object_count = Column(Integer, default=0, comment="火焰目标数量")
    smoke_object_count = Column(Integer, default=0, comment="烟雾目标数量")
    analyzed_at = Column(DateTime, nullable=True, comment="分析完成时间")

    # 媒体文件信息（服务层写入）
    file_name = Column(String(255), nullable=True, comment="原始文件名")
    original_url = Column(String(500), nullable=True, comment="原始文件 URL")
    annotated_url = Column(String(500), nullable=True, comment="标注结果文件 URL")
    image_width = Column(Integer, nullable=True, comment="媒体宽度（像素）")
    image_height = Column(Integer, nullable=True, comment="媒体高度（像素）")
    video_duration = Column(Float, nullable=True, comment="视频时长（秒），图像时为空")
    detected_at = Column(DateTime, nullable=True, comment="检测完成时间")

    created_at = Column(DateTime, default=datetime.now, index=True, comment="创建时间")
    completed_at = Column(DateTime, nullable=True, comment="完成时间")

    # 关联
    user = relationship("User", back_populates="detection_tasks")
    scene = relationship("DetectionScene", back_populates="detection_tasks")
    model_version = relationship("ModelVersion", back_populates="detection_tasks")
    results = relationship("DetectionResult", back_populates="task", cascade="all, delete-orphan")


class DetectionResult(Base):
    """检测结果表 — 每张图像中每个检测到的目标一条记录"""
    __tablename__ = "detection_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("detection_tasks.id"), nullable=False, index=True, comment="所属检测任务")
    image_path = Column(String(500), nullable=False, comment="原始图像路径")
    annotated_image_url = Column(String(500), nullable=True, comment="标注图像 MinIO URL")

    # 单个目标信息
    class_name = Column(String(50), nullable=False, index=True, comment="类别名称")
    class_name_cn = Column(String(50), nullable=True, comment="类别中文名")
    class_id = Column(Integer, nullable=False, comment="类别 ID")
    confidence = Column(Float, nullable=False, comment="置信度 0~1")
    bbox = Column(JSON, nullable=False, comment="边界框 [x1, y1, x2, y2]")

    # 边界框坐标（服务层冗余写入，方便统计查询）
    x_min = Column(Float, nullable=True, comment="边界框左上角 x 坐标")
    y_min = Column(Float, nullable=True, comment="边界框左上角 y 坐标")
    x_max = Column(Float, nullable=True, comment="边界框右下角 x 坐标")
    y_max = Column(Float, nullable=True, comment="边界框右下角 y 坐标")
    width = Column(Integer, nullable=True, comment="边界框宽度（像素）")
    height = Column(Integer, nullable=True, comment="边界框高度（像素）")
    area = Column(Float, nullable=True, comment="边界框面积（像素）")

    # 图像级信息（冗余存储，方便查询）
    inference_time = Column(Float, nullable=True, comment="该图推理耗时（ms）")
    image_width = Column(Integer, nullable=True, comment="图像宽度")
    image_height = Column(Integer, nullable=True, comment="图像高度")

    created_at = Column(DateTime, default=datetime.now)

    # 关联
    task = relationship("DetectionTask", back_populates="results")


# ══════════════════════════════════════════════════════════════
# 三、模型管理（数据集 + 训练任务 + 训练指标 + 模型版本）
# ══════════════════════════════════════════════════════════════

class Dataset(Base):
    """数据集表 — 用户显式注册的可训练数据集

    将原本散落在场景（DetectionScene）上的数据集路径抽象成独立实体，
    便于用户在 UI 中显式选择数据集并指定训练输出目录。
    """
    __tablename__ = "datasets"

    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── 基本标识 ────────────────────────────────────────────────
    # 数据集名称（用户可读，全局唯一），如 "fire_smoke_v1"
    name = Column(String(100), unique=True, nullable=False, index=True, comment="数据集名称（唯一标识）")
    # 数据集磁盘根目录绝对路径（含 data.yaml、images/、labels/）
    file_path = Column(String(500), nullable=False, comment="数据集磁盘根目录绝对路径（含 data.yaml）")
    # data.yaml 文件绝对路径，YOLO 训练入口配置
    data_yaml_path = Column(String(500), nullable=False, comment="data.yaml 文件绝对路径")

    # ── 数据集内容元信息 ─────────────────────────────────────────
    # 类别名列表，如 ["fire","smoke"]
    class_names = Column(JSON, nullable=False, comment="类别名列表，如 [\"fire\",\"smoke\"]")
    # 类别数量，等于 len(class_names)
    num_classes = Column(Integer, nullable=False, comment="类别数量")
    # 训练集图像数量
    train_count = Column(Integer, default=0, comment="训练集图像数量")
    # 验证集图像数量
    val_count = Column(Integer, default=0, comment="验证集图像数量")
    # 测试集图像数量
    test_count = Column(Integer, default=0, comment="测试集图像数量")
    # 数据集磁盘占用字节数（递归统计）
    total_size = Column(BigInteger, default=0, comment="数据集磁盘占用字节数")
    # 数据集描述（用户填写，可空）
    description = Column(Text, nullable=True, comment="数据集描述")

    # ── 审计信息 ────────────────────────────────────────────────
    # 创建人（与 users 表外键关联，可空表示系统导入）
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    # 创建时间
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    # 更新时间（每次更新自动刷新）
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    # ── 关联 ─────────────────────────────────────────────────────
    # 反向关联使用本数据集的所有训练任务（与 TrainingTask.dataset 双向）
    training_tasks = relationship("TrainingTask", back_populates="dataset")


class TrainingTask(Base):
    """模型训练任务表"""
    __tablename__ = "training_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="操作用户")
    scene_id = Column(Integer, ForeignKey("detection_scenes.id"), nullable=False, index=True, comment="关联场景")
    task_uuid = Column(String(100), unique=True, nullable=False, index=True, comment="任务唯一标识")
    status = Column(String(20), default="pending", comment="状态：pending/running/completed/failed/cancelled")

    # 训练配置
    model_name = Column(String(50), default="yolov11n", comment="基础模型：yolov11n/s/m/l/x")
    epochs = Column(Integer, default=100, comment="训练轮数")
    img_size = Column(Integer, default=640, comment="图像尺寸")
    batch_size = Column(Integer, default=16, comment="批次大小")
    device = Column(String(20), default="0", comment="训练设备：0/1/cpu")
    optimizer = Column(String(20), default="SGD", comment="优化器：SGD/Adam/AdamW")
    lr0 = Column(Float, default=0.01, comment="初始学习率")
    augment_config = Column(JSON, nullable=True, comment="数据增强配置")

    # 训练进度
    current_epoch = Column(Integer, default=0, comment="当前轮数")
    progress = Column(Integer, default=0, comment="进度百分比 0~100")

    # 数据集信息
    dataset_path = Column(String(500), nullable=True, comment="数据集路径")
    dataset_size = Column(Integer, nullable=True, comment="数据集图像数量")
    data_yaml = Column(String(500), nullable=True, comment="data.yaml 路径")

    # ── 数据集与输出目录（Task1 数据库层改造新增） ──────────────
    # 关联数据集 ID（与 datasets 表外键关联，留空时回退使用 dataset_path/data_yaml 旧逻辑）
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=True, index=True, comment="关联数据集 ID")
    # 训练输出目录（用户指定，留空则由训练服务按默认规则生成，如 runs/train/<task_uuid>）
    output_dir = Column(String(500), nullable=True, comment="训练输出目录（用户指定，留空则用默认规则）")

    # 错误信息
    error_message = Column(Text, nullable=True, comment="失败错误信息")

    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    started_at = Column(DateTime, nullable=True, comment="开始训练时间")
    completed_at = Column(DateTime, nullable=True, comment="训练完成时间")

    # 关联
    user = relationship("User", back_populates="training_tasks")
    scene = relationship("DetectionScene", back_populates="training_tasks")
    # 关联数据集对象（Task1 数据库层改造新增，与 Dataset.training_tasks 双向）
    dataset = relationship("Dataset", back_populates="training_tasks")
    metrics = relationship("TrainingMetric", back_populates="task", cascade="all, delete-orphan")
    model_versions = relationship("ModelVersion", back_populates="training_task")


class TrainingMetric(Base):
    """训练指标表 — 每个 epoch 记录一条，用于绘制训练曲线"""
    __tablename__ = "training_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("training_tasks.id"), nullable=False, index=True, comment="所属训练任务")
    epoch = Column(Integer, nullable=False, comment="当前轮数")

    # 损失值
    box_loss = Column(Float, nullable=True, comment="边界框损失")
    cls_loss = Column(Float, nullable=True, comment="分类损失")
    dfl_loss = Column(Float, nullable=True, comment="DFL 损失")

    # 评估指标
    precision = Column(Float, nullable=True, comment="精确率")
    recall = Column(Float, nullable=True, comment="召回率")
    map50 = Column(Float, nullable=True, comment="mAP@0.50")
    map50_95 = Column(Float, nullable=True, comment="mAP@0.50:0.95")

    # 学习率
    lr = Column(Float, nullable=True, comment="当前学习率")

    created_at = Column(DateTime, default=datetime.now)

    # 关联
    task = relationship("TrainingTask", back_populates="metrics")


class ModelVersion(Base):
    """模型版本管理表 — 每次训练产出或手动上传的模型版本"""
    __tablename__ = "model_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scene_id = Column(Integer, ForeignKey("detection_scenes.id"), nullable=False, index=True, comment="所属场景")
    training_task_id = Column(Integer, ForeignKey("training_tasks.id"), nullable=True, comment="来源训练任务（可为空，支持手动上传）")
    version = Column(String(50), nullable=False, comment="版本号，如 v1.0.0")
    model_name = Column(String(100), nullable=False, comment="模型名称")
    model_type = Column(String(50), default="yolov11n", comment="模型类型：yolov11n/s/m/l/x")
    status = Column(String(20), default="active", comment="状态：active/archived/deleted")

    # 模型文件
    model_path = Column(String(500), nullable=False, comment="本地模型文件路径")
    minio_url = Column(String(500), nullable=True, comment="MinIO 存储 URL")

    # 评估指标（训练完成后写入）
    map50 = Column(Float, nullable=True, comment="mAP@0.50")
    map50_95 = Column(Float, nullable=True, comment="mAP@0.50:0.95")
    precision = Column(Float, nullable=True, comment="精确率")
    recall = Column(Float, nullable=True, comment="召回率")
    per_class_ap = Column(JSON, nullable=True, comment="各类别 AP，如 {\"airplane\":0.85,\"tank\":0.72}")

    # 元信息
    description = Column(Text, nullable=True, comment="版本描述/变更说明")
    file_size = Column(BigInteger, nullable=True, comment="模型文件大小（字节）")
    is_default = Column(Boolean, default=False, comment="是否为该场景的默认模型")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    # 关联
    scene = relationship("DetectionScene", back_populates="model_versions")
    training_task = relationship("TrainingTask", back_populates="model_versions")
    detection_tasks = relationship("DetectionTask", back_populates="model_version")


# ══════════════════════════════════════════════════════════════
# 四、智能体对话
# ══════════════════════════════════════════════════════════════

class ChatSession(Base):
    """对话会话表 — 每次对话创建一个会话"""
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="所属用户")
    session_uuid = Column(String(100), unique=True, nullable=False, index=True, comment="会话唯一标识")
    title = Column(String(200), nullable=True, comment="会话标题（取第一条消息摘要）")
    status = Column(String(20), default="active", comment="状态：active/archived")
    message_count = Column(Integer, default=0, comment="消息数量")
    last_message_at = Column(DateTime, nullable=True, comment="最后消息时间")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联
    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan",
                            order_by="ChatMessage.created_at")


class ChatMessage(Base):
    """对话消息表 — 每条消息（用户/AI/工具调用）一条记录"""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True, comment="所属会话")
    role = Column(String(20), nullable=False, comment="消息角色：user/assistant/tool/system")
    content = Column(Text, nullable=False, comment="消息内容")

    # 智能体路由信息
    agent_used = Column(String(50), nullable=True, comment="处理的 Agent：supervisor/detection/analysis/qa")
    tool_calls = Column(JSON, nullable=True, comment="工具调用记录，如 [{\"tool\":\"detect_objects\",\"args\":{...}}]")
    tool_result = Column(Text, nullable=True, comment="工具调用返回结果")

    # 元信息
    tokens_used = Column(Integer, nullable=True, comment="Token 消耗量")
    latency_ms = Column(Integer, nullable=True, comment="响应耗时（毫秒）")

    created_at = Column(DateTime, default=datetime.now, index=True, comment="创建时间")

    # 关联
    session = relationship("ChatSession", back_populates="messages")


# ══════════════════════════════════════════════════════════════
# 五、系统运维
# ══════════════════════════════════════════════════════════════

class OperationLog(Base):
    """操作审计日志表 — 记录用户关键操作"""
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True, comment="操作用户（可为空表示系统操作）")
    username = Column(String(50), nullable=True, comment="冗余用户名，方便查询")

    # 操作信息
    module = Column(String(50), nullable=False, comment="操作模块：auth/detection/training/agent/system")
    action = Column(String(50), nullable=False, comment="操作类型：create/update/delete/login/export")
    target_type = Column(String(50), nullable=True, comment="操作对象类型：user/task/model/session")
    target_id = Column(String(100), nullable=True, comment="操作对象 ID")
    description = Column(String(500), nullable=True, comment="操作描述")

    # 请求信息
    ip_address = Column(String(50), nullable=True, comment="客户端 IP")
    user_agent = Column(String(500), nullable=True, comment="客户端 User-Agent")
    request_method = Column(String(10), nullable=True, comment="HTTP 方法")
    request_path = Column(String(500), nullable=True, comment="请求路径")
    request_body = Column(Text, nullable=True, comment="请求体摘要(脱敏)")

    # 结果
    status = Column(String(20), default="success", comment="操作结果：success/failure")
    error_message = Column(Text, nullable=True, comment="失败时的错误信息")

    created_at = Column(DateTime, default=datetime.now, index=True, comment="创建时间")

    # 关联
    user = relationship("User", back_populates="operation_logs")


# ══════════════════════════════════════════════════════════════
# 六、认证令牌
# ══════════════════════════════════════════════════════════════

class RefreshToken(Base):
    """Refresh Token 表 — 用于长期保持登录状态，支持撤销"""
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="所属用户")
    token = Column(String(255), unique=True, nullable=False, index=True, comment="Token 字符串")
    is_revoked = Column(Boolean, default=False, comment="是否已撤销")
    expires_at = Column(DateTime, nullable=False, comment="过期时间")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    # 关联
    user = relationship("User")


# ══════════════════════════════════════════════════════════════
# 七、火灾预警
# ══════════════════════════════════════════════════════════════

class FireAlert(Base):
    """火灾预警表 — 检测到火情时自动生成预警记录"""
    __tablename__ = "fire_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("detection_tasks.id"), nullable=False, index=True, comment="关联检测任务")
    scene_id = Column(Integer, ForeignKey("detection_scenes.id"), nullable=False, index=True, comment="监控点")
    fire_level = Column(String(20), nullable=False, comment="火情等级：notice/warning/danger")
    content = Column(Text, nullable=False, comment="预警内容")
    suggestion = Column(Text, nullable=True, comment="处置建议")
    channels = Column(JSON, nullable=True, comment="推送渠道")
    push_status = Column(String(20), default="pending", comment="推送状态：pending/dispatched/sent/failed")
    pushed_at = Column(DateTime, nullable=True, comment="推送时间")
    handled_status = Column(String(20), default="unhandled", comment="处理状态：unhandled/handling/resolved")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    handled_at = Column(DateTime, nullable=True, comment="处理时间")
    confirmed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="确认人ID")
    confirmed_at = Column(DateTime, nullable=True, comment="确认时间")
    dismissed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="消除人ID")
    dismissed_at = Column(DateTime, nullable=True, comment="消除时间")
    dismiss_reason = Column(String(200), nullable=True, comment="消除原因（误报/已处理等）")
    is_false_alarm = Column(Boolean, default=False, comment="是否为误报")

    # 关联
    scene = relationship("DetectionScene", back_populates="fire_alerts")
    task = relationship("DetectionTask")
    confirmed_user = relationship("User", foreign_keys=[confirmed_by])
    dismissed_user = relationship("User", foreign_keys=[dismissed_by])


# ══════════════════════════════════════════════════════════════
# 八、密码重置令牌
# ══════════════════════════════════════════════════════════════

class PasswordResetToken(Base):
    """密码重置令牌表 — 用于通过邮箱重置密码"""
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token_hash = Column(String(64), nullable=False, index=True, comment="SHA256哈希后的重置令牌")
    expires_at = Column(DateTime(timezone=True), nullable=False, comment="过期时间")
    used = Column(Boolean, default=False, comment="是否已使用")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", backref="password_reset_tokens")
