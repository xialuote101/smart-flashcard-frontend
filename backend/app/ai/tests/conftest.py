"""pytest 配置：把 backend 目录加入 sys.path，使测试可以 ``from app.ai...`` 导入。"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
