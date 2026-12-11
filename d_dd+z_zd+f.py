# -*- coding: utf-8 -*-
# ============================================================
# 五功能按键辅助脚本（低射 + 搓射(手动跟手) + 花式1 + 花式2 + 直塞）
# ============================================================
# 功能：
#   1. 低射     ：按 X，脚本按住 F 蓄力 → 松开 → 快速点按 F
#   2. 搓射     ：★改为手动跟手★ 按住 Z → 脚本同时按下 N(精准射门)+D(射门) 一起蓄力
#                                松开 Z → 脚本同时松开 D+N。蓄力时长完全由你手动控制
#   3. 花式1    ：假射门，F + S 按固定节奏
#   4. 花式2    ：人球分过，Shift + Q + N，0.3 秒冷却
#   5. 直塞     ：按 W → 快速点按一次 Q → 按住 G 不放 → 松 W 时松 G
#
# 停止：按 P 完全停止程序
#
# ============================================================
# ★ 游戏内必须先做好的设置：
# ============================================================
#   - W 键解绑，只给 Python
#   - 精准射门 = N
#   - 传球 = S
#   - 直塞 = G（原本 W 的直塞功能挪到 G）
# ============================================================

from pynput.keyboard import Listener, Key, Controller
import time
import threading
import queue

# ============================================================
# 触发键（只改这里）
# ============================================================
KEY_LOW_SHOT   = 'x'    # 低射触发键
KEY_FAKE_SHOT  = 'z'    # 搓射触发键（按住=蓄力，松开=射门）
KEY_SKILL      = 'l'    # 花式1 触发键
KEY_COMBO      = 'f'    # 花式2 触发键
KEY_THROUGH    = 'w'    # 直塞触发键
KEY_STOP       = 'p'    # 停止键

# ============================================================
# 参数区（一般不用动）
# ============================================================

# 一、低射
D_CHARGE_SECONDS = 0.3
D_RELEASE_PAUSE  = 0.05
D_TAP_SECONDS    = 0.05

# 二、搓射（手动跟手版）
#   现在不再用固定蓄力时长，改为跟随你按住 Z 的时长。
#   下面两个只控制 N 与 D 按下的微小错峰，正常不用改。
Z_SIMULTANEOUS_GAP = 0.005   # 先按 N 后按 D 的间隔
Z_RELEASE_GAP      = 0.005   # 松 D 后松 N 的间隔
Z_COOLDOWN         = 0.10    # 两次搓射之间的最小间隔（防抖，可设 0）

# 三、花式1
F_T_TO_S_DELAY    = 0.0639
F_S_TO_T_RELEASE  = 0.0483
F_T_TO_S_RELEASE  = 0.0397
F_COOLDOWN        = 0.3

# 四、花式2
G_TAP_SECONDS  = 0.05
G_RELEASE_GAP  = 0.01
G_COOLDOWN     = 0.3

# 五、直塞
W_Q_TAP_SECONDS = 0.03    # Q 点按时长
W_Q_TO_G_GAP    = 0.01    # Q 松开后到按 G 的间隔

# ============================================================
# 内部操作的键（一般不用改）
# ============================================================
TARGET        = 'd'          # 射门键
Z_HOLD_KEY    = 'n'          # 精准射门键（搓射时与 D 同时按）
F_KEY_T       = 'd'          # 花式1 射门键
F_KEY_S       = 's'          # 花式1 传球键
G_COMBO_SHIFT = Key.shift
G_COMBO_Q     = 'q'
G_COMBO_N     = 'n'
W_THROUGH_KEY = 'g'          # 直塞键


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
    "z_active": False,      # 搓射是否正在进行（Z 被按住期间为 True）
    "z_key_down": False,    # 物理 Z 是否处于按下状态
    "last_z_done": 0.0,     # 上一次搓射松开的时间
    "w_key_down": False,
    "f_held": False,
    "last_f_time": 0.0,
    "g_held": False,
    "last_g_time": 0.0,
}
lock = threading.Lock()
z_lock = threading.Lock()   # 保证“按下→松开”成对，不会漏松
w_lock = threading.Lock()   # 直塞串行化，防止松 W 太快导致 G 没按/卡住

q_d = queue.Queue(maxsize=1)
q_f = queue.Queue(maxsize=1)
q_g = queue.Queue(maxsize=1)


# ============================================================
# 一、低射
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
        try:
            kb.release(TARGET)
        except Exception:
            pass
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
# 二、搓射（手动跟手版）
#   z_press  : 按下 Z 时调用，脚本同步按下 N + D 开始蓄力
#   z_release: 松开 Z 时调用，脚本同步松开 D + N 完成射门
#   蓄力时长 = 你按住 Z 的时长，脚本不再管
# ============================================================
def z_press():
    with z_lock:
        try:
            kb.press(Z_HOLD_KEY)                 # 先按精准射门 N
            precise_sleep(Z_SIMULTANEOUS_GAP)
            kb.press(TARGET)                     # 再按射门 D，开始同步蓄力
            with lock:
                state["z_active"] = True
        except Exception:
            for k in (Z_HOLD_KEY, TARGET):
                try:
                    kb.release(k)
                except Exception:
                    pass


def z_release():
    with z_lock:                                 # 等 z_press 跑完，保证 N/D 已按下
        try:
            kb.release(TARGET)                   # 先松射门 D → 触发射门
            precise_sleep(Z_RELEASE_GAP)
            kb.release(Z_HOLD_KEY)               # 再松精准射门 N
        except Exception:
            for k in (TARGET, Z_HOLD_KEY):
                try:
                    kb.release(k)
                except Exception:
                    pass
        finally:
            with lock:
                state["z_active"] = False
                state["busy"] = False
                state["last_z_done"] = time.perf_counter()


# ============================================================
# 三、花式1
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
            try:
                kb.release(k)
            except Exception:
                pass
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
# 四、花式2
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
            try:
                kb.release(k)
            except Exception:
                pass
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
# 五、直塞：按 W → 点按 Q → 按住 G；松 W → 松 G
# w_lock 保证：松 W 太快时，会等 G 按下去再松，不会漏按/卡键
# ============================================================
def w_press():
    with w_lock:
        try:
            kb.press(G_COMBO_Q)          # 按 Q
            precise_sleep(W_Q_TAP_SECONDS)
            kb.release(G_COMBO_Q)        # 松 Q
            precise_sleep(W_Q_TO_G_GAP)
            kb.press(W_THROUGH_KEY)      # 按住 G
        except Exception:
            for k in (G_COMBO_Q, W_THROUGH_KEY):
                try:
                    kb.release(k)
                except Exception:
                    pass


def w_release():
    with w_lock:                         # 等 w_press 跑完（G 一定已按下）
        try:
            kb.release(W_THROUGH_KEY)    # 松 G
        except Exception:
            pass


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

    # 直塞
    if ch == KEY_THROUGH:
        with lock:
            if state["w_key_down"]:
                return
            state["w_key_down"] = True
        threading.Thread(target=w_press, daemon=True).start()
        return

    # 搓射（手动跟手）：按下 Z → 同步按下 N + D
    if ch == KEY_FAKE_SHOT:
        with lock:
            if state["z_key_down"]:
                return                       # 已按住，忽略自动重复
            state["z_key_down"] = True
            if state["z_active"] or state["busy"]:
                return
            now = time.perf_counter()
            if now - state["last_z_done"] < Z_COOLDOWN:
                return
            state["z_active"] = True
            state["busy"] = True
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

    # 搓射（手动跟手）：松开 Z → 同步松开 D + N
    if ch == KEY_FAKE_SHOT:
        with lock:
            state["z_key_down"] = False
            if not state["z_active"]:
                return
        threading.Thread(target=z_release, daemon=True).start()

    if ch == KEY_THROUGH:
        with lock:
            state["w_key_down"] = False
        threading.Thread(target=w_release, daemon=True).start()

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
    print(
        "脚本启动：低射[{}] / 搓射[{}] / 花式1[{}] / 花式2[{}] / 直塞[{}] / 停止[{}]".format(
            KEY_LOW_SHOT.upper(), KEY_FAKE_SHOT.upper(), KEY_SKILL.upper(),
            KEY_COMBO.upper(), KEY_THROUGH.upper(), KEY_STOP.upper(),
        ),
        flush=True,
    )
    print("游戏内：射门=F，精准射门=N，传球=S，直塞=G，Q=呼叫跑位，D/W/Z 已解绑", flush=True)
    print("搓射（手动跟手）：按住 {} → 脚本同步按 N+D 蓄力；松开 {} → 同时松开射门".format(
        KEY_FAKE_SHOT.upper(), KEY_FAKE_SHOT.upper()), flush=True)
    print("直塞：按 W → 点按 Q → 按住 G；松 W → 松 G", flush=True)

    for worker in (d_worker, f_worker, g_worker):
        threading.Thread(target=worker, daemon=True).start()

    listener = Listener(on_press=on_press, on_release=on_release)
    listener.start()
    try:
        while not state["stop"]:
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        state["stop"] = True
        listener.stop()
        time.sleep(0.2)
        for k in (TARGET, Z_HOLD_KEY, F_KEY_T, F_KEY_S,
                  G_COMBO_Q, G_COMBO_N, G_COMBO_SHIFT, W_THROUGH_KEY):
            try:
                kb.release(k)
            except Exception:
                pass
        print("已退出", flush=True)


if __name__ == "__main__":
    main()