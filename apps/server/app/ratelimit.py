"""进程内滑动窗口限流：同一设备每分钟最多 N 次 AI 提问。

分层位置：基础设施层，被 api/ai.py 在开流前调用。
依赖方向：只依赖标准库 time / threading，不导入任何业务模块。
关键约束：
- 用单调时钟 time.monotonic()，不受系统时间调整影响；
- 每个 key 维护一个时间戳队列，请求时先淘汰窗口外的旧点再判断；
- 用线程锁保护 dict 与队列，Flask 多线程/多 worker 时同一进程内准确；
- 这是"教学级"进程内限流：多进程部署需换 Redis，代码里已注明。
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    """按 key 记录请求时间戳的滑动窗口限流器。

    limit=窗口内允许的最大次数；window_seconds=窗口长度（秒）。
    返回 (是否放行, 还需等待秒数)；未超限等待秒数为 0。
    """

    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, float]:
        """检查并记一次请求；放行返回 (True, 0.0)，拒绝返回 (False, 仍需等待秒数)。"""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits[key]
            # 淘汰窗口外的旧时间戳，让窗口真正"滑动"而不是固定分钟计数
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = max(0.0, hits[0] + self.window_seconds - now)
                return False, retry_after
            hits.append(now)
            # 顺手清理长期不再访问的 key，避免内存随设备数无限增长
            if len(self._hits) > 10000:
                for stale_key in [k for k, q in self._hits.items() if not q]:
                    self._hits.pop(stale_key, None)
            return True, 0.0

    def reset(self, key: str | None = None) -> None:
        """清空计数；测试用，或运营手动解封某设备。key=None 清空全部。"""
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


# 任务四判据：同一设备 10 次/分钟
# 进程内单实例；多 worker 部署时改为共享存储（Redis INCR + EXPIRE）即可，
# 调用方只依赖 check() 的返回值，无需改动业务逻辑。
ai_limiter = SlidingWindowLimiter(limit=10, window_seconds=60)
