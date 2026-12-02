# ============================================================
# 四功能按键辅助脚本（低射 + 搓射 + 花式1 + 花式2）
# ============================================================
# 功能：
#   1. 低射     ：按【低射触发键】，按住 射门键 蓄力 → 松开 → 快速点按 射门键
#   2. 搓射     ：同时按住精准射门键 + 射门键蓄力
#   3. 花式1    ：假射门，游戏内射门键 + 传球键 按固定节奏
#   4. 花式2    ：人球分过，Shift + Q(呼叫跑位) + N(精准射门) 按一下，0.3 秒冷却
#
# 停止：按【停止键】完全停止程序
#
# ★ 游戏内必须先做好的设置：
#   - 游戏内按键修改 D->T，Z->N，X->K ，A->X（A按键绑定到脚本，而不是游戏）
# ============================================================

from pynput.keyboard import Listener, Key, Controller
import time
import threading
import queue

# ============================================================
# ★★★ 触发键（只改这里）★★★
# ============================================================
KEY_LOW_SHOT   = 'd'    # 低射触发键
KEY_FAKE_SHOT  = 'z'    # 搓射触发键（按住）
KEY_SKILL      = 'f'    # 花式1触发键
KEY_COMBO      = 'v'    # 花式2触发键
KEY_STOP       = 'p'    # 停止键

# ============================================================
# ★★★ 参数区（一般不用动）★★★
# ============================================================

# 一、低射参数（已实测稳定，建议不要动）
D_CHARGE_SECONDS = 0.3
D_RELEASE_PAUSE  = 0.1
D_TAP_SECONDS    = 0.08

# 二、Z 搓射参数
Z_SIMULTANEOUS_GAP = 0.005
Z_RELEASE_GAP      = 0.005

# 三、花式1（T+S）参数
F_T_TO_S_DELAY    = 0.0639
F_S_TO_T_RELEASE  = 0.0483
F_T_TO_S_RELEASE  = 0.0397
F_COOLDOWN        = 0.3

# 四、花式2参数
G_TAP_SECONDS  = 0.05
G_RELEASE_GAP  = 0.01
G_COOLDOWN     = 0.3

# ============================================================
# 内部操作的键（一般不用改）
# ============================================================
TARGET        = 't'          # 游戏里射门键
Z_HOLD_KEY    = 'n'          # 精准射门键，搓射键
F_KEY_T       = 't'          # 射门键
F_KEY_S       = 's'          # 传球键
G_COMBO_SHIFT = Key.shift
G_COMBO_Q     = 'q'
G_COMBO_N     = 'n'


# ============================================================
# 高精度等待
# ============================================================
def precise_sleep(duration):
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
    "stop": False,
    "busy": False,
    "z_active": False,
    "f_held": False,
    "last_f_time": 0.0,
    "g_held": False,
    "last_g_time": 0.0,
}
lock = threading.Lock()

q_d = queue.Queue(maxsize=1)
q_f = queue.Queue(maxsize=1)
q_g = queue.Queue(maxsize=1)


# ============================================================
# 一、低射（按 KEY_LOW_SHOT 触发，操作 T）
# ============================================================
def t_core(charge, pause, tap):
    kb.press(TARGET)
    precise_sleep(charge)
    kb.release(TARGET)
    precise_sleep(pause)
    kb.press(TARGET)
    precise_sleep(tap)
    kb.release(TARGET)


def do_d():
    try:
        t_core(D_CHARGE_SECONDS, D_RELEASE_PAUSE, D_TAP_SECONDS)
    except Exception:
        try: kb.release(TARGET)
        except Exception: pass
    finally:
        with lock:
            state["busy"] = False


def d_worker():
    while not state["stop"]:
        try:
            q_d.get(timeout=0.1)
        except queue.Empty:
            continue
        if state["stop"]:
            break
        do_d()


# ============================================================
# 二、搓射（按住 KEY_FAKE_SHOT = 同时按住 N+T；松开同时松）
# ============================================================
def z_press():
    try:
        kb.press(Z_HOLD_KEY)
        precise_sleep(Z_SIMULTANEOUS_GAP)
        kb.press(TARGET)
        with lock:
            state["z_active"] = True
    except Exception:
        for k in (Z_HOLD_KEY, TARGET):
            try: kb.release(k)
            except Exception: pass
        with lock:
            state["z_active"] = False


def z_release():
    with lock:
        was_active = state["z_active"]
        state["z_active"] = False
    if not was_active:
        return
    try:
        kb.release(TARGET)
        precise_sleep(Z_RELEASE_GAP)
        kb.release(Z_HOLD_KEY)
    except Exception:
        for k in (TARGET, Z_HOLD_KEY):
            try: kb.release(k)
            except Exception: pass


# ============================================================
# 三、花式1（T+S）
# ============================================================
def do_f_combo():
    try:
        kb.press(F_KEY_T)
        precise_sleep(F_T_TO_S_DELAY)

        kb.press(F_KEY_S)
        precise_sleep(F_S_TO_T_RELEASE)

        kb.release(F_KEY_T)
        precise_sleep(F_T_TO_S_RELEASE)

        kb.release(F_KEY_S)

    except Exception:
        for k in (F_KEY_T, F_KEY_S):
            try: kb.release(k)
            except Exception: pass
    finally:
        with lock:
            state["busy"] = False
            state["f_held"] = False


def f_worker():
    while not state["stop"]:
        try:
            q_f.get(timeout=0.1)
        except queue.Empty:
            continue
        if state["stop"]:
            break
        do_f_combo()


# ============================================================
# 四、花式2（Shift + Q + N）
# ============================================================
def do_g_combo():
    try:
        kb.press(G_COMBO_SHIFT)
        kb.press(G_COMBO_Q)
        kb.press(G_COMBO_N)

        precise_sleep(G_TAP_SECONDS)

        kb.release(G_COMBO_N)
        precise_sleep(G_RELEASE_GAP)
        kb.release(G_COMBO_Q)
        precise_sleep(G_RELEASE_GAP)
        kb.release(G_COMBO_SHIFT)
    except Exception:
        for k in (G_COMBO_N, G_COMBO_Q, G_COMBO_SHIFT):
            try: kb.release(k)
            except Exception: pass
    finally:
        with lock:
            state["busy"] = False
            state["g_held"] = False


def g_worker():
    while not state["stop"]:
        try:
            q_g.get(timeout=0.1)
        except queue.Empty:
            continue
        if state["stop"]:
            break
        do_g_combo()


# ============================================================
# 键盘监听
# ============================================================
def on_press(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()

    if ch == KEY_STOP:
        state["stop"] = True
        return False

    # 低射
    if ch == KEY_LOW_SHOT:
        with lock:
            if state["busy"]:
                return
            state["busy"] = True
        try:
            q_d.put_nowait(1)
        except queue.Full:
            with lock:
                state["busy"] = False
        return

    # 搓射：按住 = 同时按住 N+T
    if ch == KEY_FAKE_SHOT:
        with lock:
            if state["z_active"]:
                return
            state["z_active"] = True
        threading.Thread(target=z_press, daemon=True).start()
        return

    # 花式1
    if ch == KEY_SKILL:
        with lock:
            if state["f_held"]:
                return
            state["f_held"] = True
            if state["busy"]:
                return
            now = time.perf_counter()
            if now - state["last_f_time"] < F_COOLDOWN:
                return
            state["busy"] = True
            state["last_f_time"] = now
        try:
            q_f.put_nowait(1)
        except queue.Full:
            with lock:
                state["busy"] = False
        return

    # 花式2
    if ch == KEY_COMBO:
        with lock:
            if state["g_held"]:
                return
            state["g_held"] = True
            if state["busy"]:
                return
            now = time.perf_counter()
            if now - state["last_g_time"] < G_COOLDOWN:
                return
            state["busy"] = True
            state["last_g_time"] = now
        try:
            q_g.put_nowait(1)
        except queue.Full:
            with lock:
                state["busy"] = False


def on_release(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()

    if ch == KEY_FAKE_SHOT:
        threading.Thread(target=z_release, daemon=True).start()

    if ch == KEY_SKILL:
        with lock:
            state["f_held"] = False

    if ch == KEY_COMBO:
        with lock:
            state["g_held"] = False


# ============================================================
# 主入口
# ============================================================
def main():
    print(f"脚本启动：低射[{KEY_LOW_SHOT.upper()}] / 搓射[{KEY_FAKE_SHOT.upper()}] / 花式1[{KEY_SKILL.upper()}] / 花式2[{KEY_COMBO.upper()}] / 停止[{KEY_STOP.upper()}]", flush=True)

    for worker in (d_worker, f_worker, g_worker):
        threading.Thread(target=worker, daemon=True).start()

    listener = Listener(on_press=on_press, on_release=on_release)
    listener.start()
    try:
        while not state["stop"]:
            precise_sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        print("已退出", flush=True)


if __name__ == "__main__":
    main()