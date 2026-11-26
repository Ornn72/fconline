# ============================================================
# 三合一按键辅助脚本
# ============================================================
# 功能：
#   1. X 射门   ：按 X 触发，按住 D 蓄力 → 松开 → 快速点按 D
#   2. Z 搓射   ：按 Z 触发，按住 N → 按 D 蓄力 → 松开 D → 松开 N
#   3. E 加速   ：按住 E 期间快速补发 E down，松开 E 停止
#
# 停止：按 P 完全停止程序
#
# ★ 游戏内必须先做好的设置：
#   - 游戏里的 Z 键必须解绑（原 Z 的精细射门功能改到 N 键）
#   - 游戏里的 X 键必须解绑（X 只作为脚本触发键）
#   - E 保持游戏里“加速”的绑定不变
# ============================================================

from pynput.keyboard import Listener, Key, Controller
import time
import threading

# ============================================================
# 一、X 射门参数（你实测 OK 的 X 版，不要动）
# ============================================================
X_CHARGE_SECONDS = 0.3     # X 蓄力时长：按住 D 多久
X_RELEASE_PAUSE  = 0.1     # X 松开 D 后停顿多久
X_TAP_SECONDS    = 0.08    # X 最后点按 D 的时长

# ============================================================
# 二、Z 搓射参数（test_z_final 实测 OK 的基准，不要动）
# ============================================================
Z_N_TO_D_DELAY    = 0.2075   # N按下 → D按下
Z_CHARGE_SECONDS  = 0.2201   # D按住时长
Z_N_RELEASE_DELAY = 0.4838   # D松开 → N松开
Z_COOLDOWN        = 2.0      # 按 Z 后 2 秒内不能再按 Z

# ============================================================
# 三、E 加速参数
# ============================================================
E_REPEAT_INTERVAL = 0.04     # 按住 E 期间每隔多久补发一次 E down
                             #   越小越快、越费资源；越大越省、越慢
                             #   建议范围 0.02 ~ 0.06，0.04 是平衡点

# ============================================================
# 键位定义
# ============================================================
TRIGGER_X     = 'x'          # X 触发键（游戏里已解绑）
Z_TRIGGER_KEY = 'z'          # Z 触发键（游戏里已解绑）
Z_HOLD_KEY    = 'n'          # Z 流程里按住不放的键（游戏里原 Z 功能改到了 N）
TARGET        = 'd'          # 蓄力/点按键
E_KEY         = 'e'          # 加速键（游戏里保持加速绑定）
STOP_KEY      = 'p'          # 停止键


# ============================================================
# 高精度等待
# ============================================================
def precise_sleep(duration):
    """比 time.sleep 更精确的等待：先粗睡，最后 5ms 忙等收尾"""
    if duration <= 0:
        return
    end = time.perf_counter() + duration
    coarse = duration - 0.005
    if coarse > 0:
        time.sleep(coarse)
    while time.perf_counter() < end:
        pass


# ============================================================
# 全局状态
# ============================================================
kb = Controller()
state = {
    "stop": False,        # 是否完全停止
    "busy": False,        # X/Z 动作是否正在执行（防交叉）
    "z_held": False,      # Z 边沿锁：按住期间的自动重复 down 忽略
    "last_z_time": 0.0,   # Z 上次触发时间（冷却用）
}
lock = threading.Lock()

# E 加速专用状态
e_state = {
    "held": False,        # E 当前是否处于按住状态（边沿锁）
    "stop_event": None,   # 控制补发线程退出的 Event
    "thread": None,       # 补发线程
}


# ============================================================
# 一、X 射门流程
# ============================================================
def d_core(charge, pause, tap):
    """X 的核心动作：按住 D 蓄力 → 松开 → 停顿 → 快速点按 D"""
    kb.press(TARGET)
    precise_sleep(charge)
    kb.release(TARGET)
    precise_sleep(pause)
    kb.press(TARGET)
    precise_sleep(tap)
    kb.release(TARGET)


def do_x():
    """X 射门"""
    try:
        d_core(X_CHARGE_SECONDS, X_RELEASE_PAUSE, X_TAP_SECONDS)
    except Exception:
        try: kb.release(TARGET)
        except Exception: pass
    finally:
        with lock:
            state["busy"] = False


# ============================================================
# 二、Z 搓射流程
# ============================================================
def do_z():
    """Z 搓射：N down → 等 → D down → 等 → D up → 等 → N up"""
    try:
        kb.press(Z_HOLD_KEY)
        precise_sleep(Z_N_TO_D_DELAY)
        kb.press(TARGET)
        precise_sleep(Z_CHARGE_SECONDS)
        kb.release(TARGET)
        precise_sleep(Z_N_RELEASE_DELAY)
        kb.release(Z_HOLD_KEY)
    except Exception:
        for k in (TARGET, Z_HOLD_KEY):
            try: kb.release(k)
            except Exception: pass
    finally:
        with lock:
            state["busy"] = False


# ============================================================
# 三、E 加速流程
# ============================================================
def e_repeat_loop(stop_event):
    """按住 E 期间，每 E_REPEAT_INTERVAL 补发一次 E down，直到 stop_event 被 set"""
    while not stop_event.is_set() and not state["stop"]:
        kb.press(E_KEY)
        stop_event.wait(E_REPEAT_INTERVAL)


def e_start():
    """开始 E 加速：发一次 E down，启动补发线程"""
    with lock:
        if e_state["held"]:
            return   # 系统自动重复的 down，忽略
        e_state["held"] = True
        stop_event = threading.Event()
        e_state["stop_event"] = stop_event
        t = threading.Thread(target=e_repeat_loop, args=(stop_event,), daemon=True)
        e_state["thread"] = t
        kb.press(E_KEY)   # 按下瞬间发一次，游戏立刻开始加速
        t.start()


def e_stop():
    """停止 E 加速：先停线程，等它真正退出，再发 E up"""
    with lock:
        if not e_state["held"]:
            return
        e_state["held"] = False
        stop_event = e_state["stop_event"]
        t = e_state["thread"]
        e_state["stop_event"] = None
        e_state["thread"] = None

    # 1) 通知线程停止
    if stop_event is not None:
        stop_event.set()
    # 2) 等线程真正退出，确保它不会再发 down
    if t is not None and t.is_alive():
        t.join(timeout=0.2)
    # 3) 干净收尾：发 E up
    kb.release(E_KEY)


# ============================================================
# 键盘监听
# ============================================================
def on_press(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()

    # P：完全停止
    if ch == STOP_KEY:
        state["stop"] = True
        return False

    # X：射门触发
    if ch == TRIGGER_X:
        with lock:
            if state["busy"]:
                return
            state["busy"] = True
        threading.Thread(target=do_x, daemon=True).start()
        return

    # Z：搓射触发（边沿锁 + 冷却）
    if ch == Z_TRIGGER_KEY:
        with lock:
            if state["z_held"]:
                return          # 按住期间的自动重复 down，忽略
            state["z_held"] = True

            if state["busy"]:
                return

            now = time.perf_counter()
            if now - state["last_z_time"] < Z_COOLDOWN:
                return

            state["busy"] = True
            state["last_z_time"] = now

        threading.Thread(target=do_z, daemon=True).start()
        return

    # E：加速开始
    if ch == E_KEY:
        e_start()


def on_release(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()

    # Z：松开时解除边沿锁，允许下一次触发
    if ch == Z_TRIGGER_KEY:
        with lock:
            state["z_held"] = False

    # E：加速停止
    if ch == E_KEY:
        e_stop()


# ============================================================
# 主入口
# ============================================================
def main():
    listener = Listener(on_press=on_press, on_release=on_release)
    listener.start()
    try:
        while not state["stop"]:
            precise_sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()


if __name__ == "__main__":
    main()