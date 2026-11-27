# ============================================================
# 四功能按键辅助脚本（D 射门 + Z 搓射 + F 组合键 + R 触发 E）
# ============================================================
# 功能：
#   1. D 射门   ：按 D 触发，按住 T 蓄力 → 松开 → 快速点按 T
#   2. Z 搓射   ：按 Z 触发，按住 N → 立刻按 T 蓄力 → 松开 T → 几乎同时松开 N
#   3. F 组合键 ：按 F 触发，同时按下 Shift + Q + N + E（按一下就松开），然后 0.3 秒冷却
#   4. R 触发 E ：按 R 触发，按下 E（按一下就松开），然后 0.3 秒冷却
#
# 停止：按 P 完全停止程序
#
# ★ 游戏内必须先做好的设置：
#   - 按键修改：D->T，Z->N，F->M
#   - D 键在游戏里不要绑任何功能（D 只作为脚本触发键）
#   - F 键在游戏里不要绑任何功能（F 只作为脚本触发键）
#   - R 键在游戏里不要绑任何功能（R 只作为脚本触发键）
#   - P 不要绑任何游戏功能，留作停止键
# ============================================================

from pynput.keyboard import Listener, Key, Controller
import time
import threading

# ============================================================
# ★★★ 参数区（微调只改这里）★★★
# ============================================================

# ------------------------------------------------------------
# 一、D 射门参数（已实测稳定，建议不要动）
# ------------------------------------------------------------
D_CHARGE_SECONDS = 0.3     # 按住 T 蓄力多久（力度主要看它）
D_RELEASE_PAUSE  = 0.1     # 松开 T 后停顿多久
D_TAP_SECONDS    = 0.08    # 最后点按 T 的时长

# ------------------------------------------------------------
# 二、Z 搓射参数（已实测稳定，建议不要动）
# ------------------------------------------------------------
Z_N_TO_T_DELAY    = 0.005    # N按下 → T按下（几乎立刻）
Z_CHARGE_SECONDS  = 0.221    # T按住时长（力度主要看它）
Z_N_RELEASE_DELAY = 0.005    # T松开 → N松开（几乎同时）
Z_COOLDOWN        = 1.5      # 按 Z 后多久内不能再按 Z

# ------------------------------------------------------------
# 三、F 组合键参数（Shift + Q + N + E，按一下就松开）
# ------------------------------------------------------------
F_TAP_SECONDS  = 0.05     # 四个键按下后保持多久再松开（“按一下”的时长）
F_RELEASE_GAP  = 0.01     # 四个键依次松开之间的间隔
F_COOLDOWN     = 0.3      # ★ 按 F 后 0.3 秒内再按 F 没任何反应

# ------------------------------------------------------------
# 四、R 触发 E 参数
# ------------------------------------------------------------
R_TAP_SECONDS  = 0.05     # E 按下后保持多久再松开（“按一下”的时长）
R_COOLDOWN     = 0.3      # ★ 按 R 后 0.3 秒内再按 R 没任何反应

# ============================================================
# 键位定义（一般不用改）
# ============================================================
TRIGGER_D     = 'd'          # 按 D 触发射门
Z_TRIGGER_KEY = 'z'          # 按 Z 触发搓射
Z_HOLD_KEY    = 'n'          # Z 流程里按住不放的键（游戏里原 Z 功能）
TARGET        = 't'          # 脚本操作的射门键（游戏里原 D 功能）
F_TRIGGER_KEY = 'f'          # 按 F 触发组合键
F_COMBO_SHIFT = Key.shift    # 组合键之一：Shift
F_COMBO_Q     = 'q'          # 组合键之二：Q
F_COMBO_N     = 'n'          # 组合键之三：N
F_COMBO_E     = 'e'          # 组合键之四：E
R_TRIGGER_KEY = 'r'          # 按 R 触发 E
R_TARGET_KEY  = 'e'          # R 流程里按下的键：E
STOP_KEY      = 'p'          # 停止键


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
    "z_held": False,
    "last_z_time": 0.0,
    "f_held": False,
    "last_f_time": 0.0,
    "r_held": False,
    "last_r_time": 0.0,
}
lock = threading.Lock()


# ============================================================
# 一、D 射门流程
# ============================================================
def t_core(charge, pause, tap):
    """射门核心动作：按住 T 蓄力 → 松开 → 停顿 → 快速点按 T"""
    kb.press(TARGET)
    precise_sleep(charge)
    kb.release(TARGET)
    precise_sleep(pause)
    kb.press(TARGET)
    precise_sleep(tap)
    kb.release(TARGET)


def do_d():
    """D 触发的射门"""
    try:
        t_core(D_CHARGE_SECONDS, D_RELEASE_PAUSE, D_TAP_SECONDS)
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
    """Z 搓射：N down → 几乎立刻 T down → T 按住 → T up → 几乎同时 N up"""
    try:
        kb.press(Z_HOLD_KEY)
        precise_sleep(Z_N_TO_T_DELAY)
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
# 三、F 组合键流程（Shift + Q + N + E，按一下就松开）
# ============================================================
def do_f_combo():
    """
    F 组合键：
      1. 同时按下 Shift + Q + N + E
      2. 保持很短时间（F_TAP_SECONDS，模拟“按一下”）
      3. 依次松开（E → N → Q → Shift）
    0.3 秒冷却由 F_COOLDOWN 控制，在 on_press 里判断。
    """
    try:
        kb.press(F_COMBO_SHIFT)
        kb.press(F_COMBO_Q)
        kb.press(F_COMBO_N)
        kb.press(F_COMBO_E)

        precise_sleep(F_TAP_SECONDS)

        kb.release(F_COMBO_E)
        precise_sleep(F_RELEASE_GAP)
        kb.release(F_COMBO_N)
        precise_sleep(F_RELEASE_GAP)
        kb.release(F_COMBO_Q)
        precise_sleep(F_RELEASE_GAP)
        kb.release(F_COMBO_SHIFT)
    except Exception:
        for k in (F_COMBO_E, F_COMBO_N, F_COMBO_Q, F_COMBO_SHIFT):
            try: kb.release(k)
            except Exception: pass
    finally:
        with lock:
            state["busy"] = False
            state["f_held"] = False


# ============================================================
# 四、R 触发 E 流程（按下 E，按一下就松开）
# ============================================================
def do_r():
    """
    R 触发 E：
      1. 按下 E
      2. 保持很短时间（R_TAP_SECONDS，模拟“按一下”）
      3. 松开 E
    0.3 秒冷却由 R_COOLDOWN 控制，在 on_press 里判断。
    """
    try:
        kb.press(R_TARGET_KEY)
        precise_sleep(R_TAP_SECONDS)
        kb.release(R_TARGET_KEY)
    except Exception:
        try: kb.release(R_TARGET_KEY)
        except Exception: pass
    finally:
        with lock:
            state["busy"] = False
            state["r_held"] = False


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

    # D：射门
    if ch == TRIGGER_D:
        with lock:
            if state["busy"]:
                return
            state["busy"] = True
        threading.Thread(target=do_d, daemon=True).start()
        return

    # Z：搓射
    if ch == Z_TRIGGER_KEY:
        with lock:
            if state["z_held"]:
                return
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

    # F：组合键（边沿锁 + 0.3 秒冷却 + busy）
    if ch == F_TRIGGER_KEY:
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
        threading.Thread(target=do_f_combo, daemon=True).start()
        return

    # R：触发 E（边沿锁 + 0.3 秒冷却 + busy）
    if ch == R_TRIGGER_KEY:
        with lock:
            if state["r_held"]:
                return
            state["r_held"] = True
            if state["busy"]:
                return
            now = time.perf_counter()
            if now - state["last_r_time"] < R_COOLDOWN:
                return
            state["busy"] = True
            state["last_r_time"] = now
        threading.Thread(target=do_r, daemon=True).start()


def on_release(key):
    ch = getattr(key, 'char', None)
    if not ch:
        return
    ch = ch.lower()

    if ch == Z_TRIGGER_KEY:
        with lock:
            state["z_held"] = False

    if ch == F_TRIGGER_KEY:
        with lock:
            state["f_held"] = False

    if ch == R_TRIGGER_KEY:
        with lock:
            state["r_held"] = False


# ============================================================
# 主入口
# ============================================================
def main():
    print("脚本启动：D 射门 / Z 搓射 / F 组合键 / R 触发 E / P 停止", flush=True)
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