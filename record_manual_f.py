# record_ds.py
# 只监听、不模拟：记录 D 和 S 的每一个按下/松开事件（精确到 0.0001s）
# 用法：运行 → 切到游戏 → 手动做一遍你想让 F 触发的操作 → 按 P 停止

from pynput.keyboard import Listener, Key
import time
import os
import logging

# ===== 监听哪些键 =====
WATCH_CHARS = {'d', 's'}

os.makedirs("logs", exist_ok=True)
logfile = f"logs/record_ds_{time.strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(logfile, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger()

records = []
t0 = None
stop_flag = {"stop": False}


def log_event(act, k):
    global t0
    if t0 is None:
        t0 = time.perf_counter()
    t = time.perf_counter() - t0
    records.append((t, act, k))
    log.info("[%9.4fs] %s %s", t, act, k.upper())


def on_press(key):
    if key == Key.esc:
        stop_flag["stop"] = True
        return False
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()
    if ch == 'p':
        stop_flag["stop"] = True
        log.info("检测到 P，停止记录")
        return False
    if ch in WATCH_CHARS:
        log_event("按下", ch)


def on_release(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()
    if ch in WATCH_CHARS and t0 is not None:
        log_event("松开", ch)


def main():
    log.info("=== D/S 录制器（只监听，不模拟）===")
    log.info("请切到游戏，手动做一遍你想让 F 触发的操作（D 和 S 怎么按就怎么按）")
    log.info("脚本只记录，不会替你按任何键")
    log.info("按 P 停止并输出汇总")
    log.info("监听：D、S")
    log.info("")

    listener = Listener(on_press=on_press, on_release=on_release)
    listener.start()
    try:
        while not stop_flag["stop"]:
            time.sleep(0.02)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()

    log.info("")
    log.info("========== 汇总：你手动按键的完整时间线 ==========")
    if not records:
        log.info("（没有记录到任何按键）")
        return

    for i, (t, act, k) in enumerate(records):
        log.info("%2d. [%9.4fs] %s %s", i + 1, t, act, k.upper())

    log.info("")
    log.info("========== 相邻事件间隔 ==========")
    for i in range(1, len(records)):
        t_prev, act_prev, k_prev = records[i - 1]
        t_cur, act_cur, k_cur = records[i]
        log.info("  %s%s → %s%s : %.4fs",
                 act_prev, k_prev.upper(), act_cur, k_cur.upper(), t_cur - t_prev)

    log.info("")
    log.info("========== 各键按住时长 ==========")
    down_times = {}
    for t, act, k in records:
        if act == "按下":
            down_times[k] = t
        else:
            if k in down_times:
                log.info("  %s 按住: %.4fs", k.upper(), t - down_times[k])
                del down_times[k]

    log.info("")
    log.info("记录文件: %s", logfile)


if __name__ == "__main__":
    main()