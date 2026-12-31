"""One-shot, foreground-only input on a user's own local Windows desktop."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys
import time

KEYS = {"left": 37, "up": 38, "right": 39, "down": 40, "space": 32,
        "pageup": 33, "pagedown": 34, "home": 36, "end": 35, "tab": 9}
FIELDS = {"click": {"op", "x", "y"}, "move": {"op", "x", "y"},
          "key": {"op", "key"}, "wait": {"op", "ms"}, "scroll": {"op", "ticks"}}


def validate(plan):
    if not isinstance(plan, dict) or set(plan) != {"target", "steps"}:
        raise ValueError("需要 target 和 steps")
    target = plan["target"]
    if not isinstance(target, str) or not re.fullmatch(r"[a-zA-Z0-9_. -]{1,80}\.exe", target, re.I):
        raise ValueError("target 只能是进程文件名")
    steps = plan["steps"]
    if type(steps) is not list or not 1 <= len(steps) <= 30:
        raise ValueError("每次需要 1 至 30 步")
    total = 0
    for n, step in enumerate(steps, 1):
        if type(step) is not dict or type(step.get("op")) is not str or FIELDS.get(step["op"]) != set(step):
            raise ValueError(f"第 {n} 步动作或字段不匹配")
        for k, low, high in (("x", 0, 999), ("y", 0, 999), ("ms", 50, 3000), ("ticks", -5, 5)):
            if k in step and (type(step[k]) is not int or not low <= step[k] <= high):
                raise ValueError(f"第 {n} 步的 {k} 超出范围")
        if step.get("ticks") == 0:
            raise ValueError("滚动量不能为零")
        if "key" in step and (type(step["key"]) is not str or step["key"] not in KEYS):
            raise ValueError("不支持的按键")
        total += step.get("ms", 0)
    if total > 15000:
        raise ValueError("累计等待超过 15 秒")
    return target.lower(), steps


def pixels(x, y, rect):
    left, top, width, height = rect
    if min(width, height) <= 1:
        raise RuntimeError("窗口不可用")
    return left + round(x*(width-1)/999), top + round(y*(height-1)/999)


def play(plan, device, sleep=time.sleep):
    target, steps = validate(plan)
    token = device.focus()
    if token[2].lower() != target:
        raise RuntimeError("当前前台进程与计划不符")

    def guard():
        if device.stopped() or device.focus() != token:
            raise RuntimeError("已中止。窗口改变、修饰键按下或用户停止")

    def delay(ms):
        while ms > 0:
            guard()
            sleep(min(40, ms) / 1000)
            ms -= 40

    for n, step in enumerate(steps, 1):
        guard()
        op = step["op"]
        if op == "wait":
            delay(step["ms"])
        elif op == "key":
            device.key(KEYS[step["key"]])
        elif op == "scroll":
            if not device.owns_cursor(token[0]):
                raise RuntimeError("鼠标没有停在目标窗口内")
            guard()
            device.scroll(step["ticks"])
        else:
            rect = device.rect(token[0])
            point = pixels(step["x"], step["y"], rect)
            guard()
            device.move(point)
            if op == "click":
                delay(100)
                if (not device.owns_cursor(token[0]) or device.cursor() != point
                        or device.rect(token[0]) != rect):
                    raise RuntimeError("鼠标、覆盖窗口或目标尺寸发生变化")
                guard()
                device.click()
        print(json.dumps({"step": n, "op": op, "state": "submitted"}), flush=True)
        if n != len(steps):
            delay(250)
    return len(steps)


def main():
    parser = argparse.ArgumentParser(description="Windows AI Bridge · 默认只预览")
    parser.add_argument("plan", type=Path, nargs="?", default=Path(__file__).with_name("example.json"))
    parser.add_argument("--run", action="store_true", help="确认后对前台目标发送输入")
    args = parser.parse_args()
    with args.plan.open("rb") as f:
        raw = f.read(16385)
    if len(raw) > 16384:
        raise ValueError("计划文件超过 16 KiB")
    plan = json.loads(raw)
    target, steps = validate(plan)
    print("目标", target, "共", len(steps), "步")
    for n, step in enumerate(steps, 1):
        print(n, json.dumps(step, ensure_ascii=False))
    if not args.run:
        print("预览结束。没有产生鼠标或键盘输入。")
        return
    if sys.platform != "win32" or not sys.stdin.isatty():
        raise RuntimeError("执行需要 Windows 的本地交互终端")
    from desktop import Desktop
    device = Desktop()
    if input("检查以上每一步。输入 RUN 后有 5 秒切换到目标窗口，按住 Esc 中止 > ") != "RUN":
        raise RuntimeError("已取消")
    for i in range(5, 0, -1):
        print(i, flush=True)
        for _ in range(20):
            if device.stopped():
                raise RuntimeError("已中止")
            time.sleep(.05)
    play(plan, device)
    print("已提交。请在应用中核对实际效果。")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, EOFError, KeyboardInterrupt, RecursionError) as exc:
        print("停止", str(exc), file=sys.stderr)
        sys.exit(1)
