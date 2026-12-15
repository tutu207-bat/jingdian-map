"""接口蓝图注册表。

新增接口时：在本目录建蓝图 → 在这里导入 → 把蓝图加进 BLUEPRINTS。
应用工厂会统一加上 /api 前缀；本文件不写任何路由逻辑。
依赖方向：app/__init__.py → 本文件 → 各蓝图模块。
"""

from .admin_ai_logs import admin_ai_logs_bp
from .admin_auth import admin_auth_bp
from .admin_spots import admin_spots_bp
from .admin_users import admin_users_bp
from .ai import ai_bp
from .public import public_bp
from .spots import spots_bp
from .user_api import user_api_bp

# 列表顺序不影响路由匹配；新增蓝图时记得同时补 import
BLUEPRINTS = [
    public_bp,
    admin_auth_bp,
    spots_bp,
    admin_spots_bp,
    user_api_bp,
    admin_users_bp,
    ai_bp,
    admin_ai_logs_bp,
]
