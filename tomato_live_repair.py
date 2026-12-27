from pathlib import Path

targets = [
    Path("app/celery_app.py"),
    Path("app/workers/dispatch.py"),
    Path("app/api/orders.py"),
]

for path in targets:
    text = path.read_text(encoding="utf-8")
    if text.endswith("\\n"):
        text = text[:-2] + "\n"
    text = text.replace(
        "from app.workers.dispatch import dispatch_order_task\\n    dispatch_order_task.delay(order.id)",
        "from app.workers.dispatch import dispatch_order_task\n    dispatch_order_task.delay(order.id)"
    )
    path.write_text(text, encoding="utf-8")
    print("Repaired:", path)

import compileall
ok = compileall.compile_dir("app", quiet=1)
print("Python syntax check:", "PASSED" if ok else "FAILED")
