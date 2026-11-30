#!/usr/bin/env python3
"""项目根入口：转发到 CLI。

用法:
  python main.py --check
  python main.py "不锈钢法兰" --force
  python -m customs_agent --check
"""

from customs_agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
