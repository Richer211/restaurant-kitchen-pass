# Kitchen Pass V1

出餐口 KDS：手动录单、堂食绑 A/B/C、外卖整单绑 D、出餐屏只展示。占位视觉尚未接入（AlwaysUnknown）。

## 运行

```bash
cd "Restaurant Kitchen Pass Visual  Verfication"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python -m kds.app
```

- 操作页：http://127.0.0.1:8765/ops
- 出餐屏：http://127.0.0.1:8765/pass （iPad 用电脑局域网 IP）

```bash
PYTHONPATH=. pytest -q
```

大视频在 `data/raw/`，已加入 gitignore。SQLite 在 `data/local/kds.sqlite`。
