"""图片上传：扩展名、空文件、大小、魔数四道关 + 安全落盘。

分层位置：基础设施模块，由 api 层的 POST /api/admin/upload 调用。
依赖方向：config / errors；不导入 api。
关键约束：
- 丢弃原文件名，用 uuid4().hex + 白名单扩展名，避免路径穿越与覆盖。
- 魔数与扩展名必须一致，拦下 .txt 改名 .jpg 的伪造文件。
- 只落相对路径 /uploads/YYYYMM/xxx 到库与响应，绝不返回磁盘绝对路径。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from .config import settings
from .errors import BizError

EXT_TO_KIND = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}


def detect_image_kind(head: bytes) -> str | None:
    """按文件头魔数识别真实图片类型；不是白名单图片返回 None。"""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def save_uploaded_image(file) -> dict:
    """校验并保存上传图片，返回 {url, filename, size}。

    四道关：有文件且非空(400) → 扩展名白名单(415) → 大小上限(413) → 魔数核对(415)。
    """
    if file is None or not file.filename:
        raise BizError(400, "请选择要上传的图片")
    ext = Path(file.filename).suffix.lower()
    expected_kind = EXT_TO_KIND.get(ext)
    if not expected_kind:
        raise BizError(415, "仅支持 jpg/jpeg/png/webp 图片")

    raw = file.read()
    if not raw:
        raise BizError(400, "上传文件不能为空")
    if len(raw) > settings.upload_max_mb * 1024 * 1024:
        raise BizError(413, f"图片不能超过 {settings.upload_max_mb}MB")
    if detect_image_kind(raw[:16]) != expected_kind:
        raise BizError(415, "文件内容与图片格式不符")

    month = datetime.now().strftime("%Y%m")
    target_dir = Path(settings.upload_dir) / month
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (target_dir / filename).write_bytes(raw)
    return {"url": f"/uploads/{month}/{filename}", "filename": filename, "size": len(raw)}
