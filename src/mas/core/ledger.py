"""运行账本。每条记录必须带 agent 身份，否则多 Agent 共用一本账时无法归因。"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

RUN_LOG = Path(os.environ.get("MAS_RUN_LOG", "~/.shopify-mas/runs.jsonl")).expanduser()
AGENT_ID = os.environ.get("MAS_AGENT_ID", "listing")


def log(record: dict[str, Any]) -> None:
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "agent": AGENT_ID, **record}
    with RUN_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
