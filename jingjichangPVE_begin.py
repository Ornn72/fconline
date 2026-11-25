from pynput.keyboard import Controller, Listener, Key
import pygetwindow as gw
import mss
from PIL import Image
import cv2
import numpy as np
import time
import os
import ctypes
import logging

# ===== 配置 =====
TITLE = "FC ONLINE"
TPL_A = "templates/jietu-jingjichang.png"
TPL_B = "templates/duiwu.png"
TPL_C = "templates/qiudui.png"
TPL_D = "templates/team_confirm.png"
TPL_E = "templates/nanduxuanze.png"
TPL_F = "templates/jingjichang_queren.png"
TPL_G = "templates/jingjichang_pve_begin.png"
TPL_H = "templates/querenbisaizhenrong.png"
TPL_I = "templates/xuanzeqiuyi.png"
TPL_ESC = "templates/esc.png"
TPL_SKIP = "templates/anchuanqiutiaoguo.png"
TPL_J = "templates/duiwuxuanze2.png"
TPL_K = "templates/jiaolian.png"

THRESHOLDS = {
    "A": 0.92, "B": 0.92, "C": 0.92, "D": 0.92, "E": 0.92,
    "F": 0.92, "G": 0.92, "H": 0.92, "I": 0.92,
    "ESC": 0.92, "SKIP": 0.92, "J": 0.92, "K": 0.92,
}

BTN_NEXT_P3 = (1503, 936)
BTN_NEXT_P4 = (1530, 952)
BTN_NEXT_P5 = (1530, 952)
BTN_CONFIRM_F = (1521, 946)
BTN_BEGIN_G = (1518, 907)
BTN_CONFIRM_H = (1519, 978)
BTN_J = (1528, 947)
BTN_K = (1521, 947)

UNKNOWN_INTERVAL = 2.0
MATCH_PRESS_INTERVAL = 2.0

# 慢操作阈值（秒），超过就在日志里单独警告
SLOW_SCREENSHOT = 1.5
SLOW_MATCH = 1.0
SLOW_KEY = 0.5

# ===== 日志 =====
os.makedirs("logs", exist_ok=True)
logfile = f"logs/run_{time.strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(logfile, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger()

# ===== DPI =====
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# ===== 模板 =====
def load_tpl(p):
    if not os.path.exists(p):
        log.error(f"模板不存在: {p}"); exit()
    return cv2.imread(p, cv2.IMREAD_GRAYSCALE)

tpls = {
    "A": load_tpl(TPL_A), "B": load_tpl(TPL_B), "C": load_tpl(TPL_C),
    "D": load_tpl(TPL_D), "E": load_tpl(TPL_E), "F": load_tpl(TPL_F),
    "G": load_tpl(TPL_G), "H": load_tpl(TPL_H), "I": load_tpl(TPL_I),
    "ESC": load_tpl(TPL_ESC), "SKIP": load_tpl(TPL_SKIP),
    "J": load_tpl(TPL_J), "K": load_tpl(TPL_K),
}
tpl_names = {
    "A": TPL_A, "B": TPL_B, "C": TPL_C, "D": TPL_D, "E": TPL_E,
    "F": TPL_F, "G": TPL_G, "H": TPL_H, "I": TPL_I,
    "ESC": TPL_ESC, "SKIP": TPL_SKIP, "J": TPL_J, "K": TPL_K,
}
log.info("模板加载完成: " + ", ".join(f"{k}={v.shape}" for k, v in tpls.items()))

def find(gray, tpl):
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return max_val, max_loc

# ===== 窗口（只读取位置，不切前台）=====
wins = [w for w in gw.getWindowsWithTitle(TITLE) if w.title.strip()]
if not wins:
    log.error("没找到 FC ONLINE 窗口"); exit()
win = wins[0]

left, top, width, height = win.left, win.top, win.width, win.height
if left <= -30000:
    log.error("窗口最小化，请手动点开"); exit()
log.info(f"窗口区域: {left},{top} {width}x{height}")
log.info("提示：运行脚本前请手动点一下游戏窗口，确保焦点在游戏上")

# ===== 键盘 =====
kb = Controller()
stop_flag = {"stop": False}

def on_press(key):
    try:
        if getattr(key, 'char', None) == 'p':
            stop_flag["stop"] = True
            log.info("[监听] 检测到 p，准备停止")
            return False
    except Exception:
        pass

listener = Listener(on_press=on_press)
listener.start()

# ===== 截图 =====
sct = mss.MSS()
monitor = {"left": left, "top": top, "width": width, "height": height}

def snap_rgb():
    t0 = time.time()
    try:
        shot = sct.grab(monitor)
        img = np.array(Image.frombytes("RGB", shot.size, shot.rgb))
    except Exception as e:
        log.warning(f"截图失败: {e}")
        return None
    dt = time.time() - t0
    if dt > SLOW_SCREENSHOT:
        log.warning(f"截图偏慢: {dt:.2f}s（阈值 {SLOW_SCREENSHOT}s）")
    return img

def save_debug(img_rgb, tag="unknown"):
    os.makedirs("shots", exist_ok=True)
    fname = f"shots/debug_{tag}_{time.strftime('%Y%m%d_%H%M%S')}.png"
    cv2.imwrite(fname, cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR))
    log.warning(f"已保存调试截图: {fname}")

def click(x, y, desc=""):
    log.info(f"点击 {desc} 坐标=({x},{y})")
    ctypes.windll.user32.SetCursorPos(int(x), int(y))
    time.sleep(0.1)
    ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.1)

def press_key(key, desc=""):
    t0 = time.time()
    log.info(f"按键 {desc}")
    kb.press(key)
    time.sleep(0.05)
    kb.release(key)
    dt = time.time() - t0
    if dt > SLOW_KEY:
        log.warning(f"按键偏慢: {desc} 用了 {dt:.2f}s（阈值 {SLOW_KEY}s）")

def press_a_and_space():
    t0 = time.time()
    log.info("按键 A + Space（同时）")
    kb.press('a')
    kb.press(Key.space)
    time.sleep(0.05)
    kb.release(Key.space)
    kb.release('a')
    dt = time.time() - t0
    if dt > SLOW_KEY:
        log.warning(f"按键偏慢: A+Space 用了 {dt:.2f}s（阈值 {SLOW_KEY}s）")

# ===== 主循环 =====
last_a_time = 0.0
unknown_count = 0

log.info("启动：每轮匹配所有模板；命中执行对应动作；全不命中按 a+space；按 p 停止")
log.info(f"慢操作阈值：截图>{SLOW_SCREENSHOT}s 匹配>{SLOW_MATCH}s 按键>{SLOW_KEY}s 会单独告警")

while not stop_flag["stop"]:
    img_rgb = snap_rgb()
    if img_rgb is None:
        time.sleep(1.0)
        continue

    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)

    t_match0 = time.time()
    scores = {}
    locs = {}
    per_tpl_time = {}
    for k, tpl in tpls.items():
        t_k = time.time()
        v, loc = find(gray, tpl)
        per_tpl_time[k] = time.time() - t_k
        scores[k] = v
        locs[k] = loc
    match_dt = time.time() - t_match0

    if match_dt > SLOW_MATCH:
        slowest = sorted(per_tpl_time.items(), key=lambda x: x[1], reverse=True)[:3]
        detail = ", ".join(f"{k}={t:.2f}s" for k, t in slowest)
        log.warning(f"匹配偏慢: 总 {match_dt:.2f}s（阈值 {SLOW_MATCH}s），最慢3张: {detail}")

    ok = {k: scores[k] >= THRESHOLDS[k] for k in tpls}

    def hit_desc(k):
        return f"命中模板 {k} ({tpl_names[k]}) 分数={scores[k]:.3f}"

    # ===== 命中分支（只在命中时打印）=====
    if ok["ESC"]:
        unknown_count = 0
        log.info(f"== 比赛结束 == {hit_desc('ESC')}，连按 3 次 ESC")
        for _ in range(3):
            press_key(Key.esc, "Esc")
            time.sleep(0.5)
        time.sleep(1.0)
        continue

    if ok["SKIP"]:
        unknown_count = 0
        log.info(f"== 按传球跳过 == {hit_desc('SKIP')}，连按 2 次 A")
        press_key('a', "A")
        time.sleep(0.3)
        press_key('a', "A")
        last_a_time = time.time()
        time.sleep(1.0)
        continue

    if ok["I"]:
        unknown_count = 0
        log.info(f"== 选择球衣页 == {hit_desc('I')}，按 2 次空格")
        press_key(Key.space, "Space")
        time.sleep(0.3)
        press_key(Key.space, "Space")
        last_a_time = time.time()
        time.sleep(0.5)
        continue

    if ok["H"]:
        unknown_count = 0
        log.info(f"== 确认比赛阵容页 == {hit_desc('H')}，点击确认")
        click(BTN_CONFIRM_H[0], BTN_CONFIRM_H[1], "确认比赛阵容")
        time.sleep(1.0)
        continue

    if ok["G"]:
        unknown_count = 0
        log.info(f"== PVE 开始页 == {hit_desc('G')}，点击开始")
        click(BTN_BEGIN_G[0], BTN_BEGIN_G[1], "PVE 开始")
        time.sleep(1.0)
        continue

    if ok["F"]:
        unknown_count = 0
        log.info(f"== 竞技场确认页 == {hit_desc('F')}，点击确认")
        click(BTN_CONFIRM_F[0], BTN_CONFIRM_F[1], "确认")
        time.sleep(1.0)
        continue

    if ok["E"]:
        unknown_count = 0
        log.info(f"== 难度选择页 == {hit_desc('E')}，点击下一步")
        click(BTN_NEXT_P5[0], BTN_NEXT_P5[1], "下一步")
        time.sleep(1.0)
        continue

    if ok["D"]:
        unknown_count = 0
        log.info(f"== 代表队信息确认页 == {hit_desc('D')}，点击下一步")
        click(BTN_NEXT_P4[0], BTN_NEXT_P4[1], "下一步")
        time.sleep(1.0)
        continue

    if ok["C"]:
        unknown_count = 0
        log.info(f"== 选球队页 == {hit_desc('C')}，点击下一步")
        click(BTN_NEXT_P3[0], BTN_NEXT_P3[1], "下一步")
        time.sleep(1.0)
        continue

    if ok["B"]:
        unknown_count = 0
        h, w = tpls["B"].shape
        lx, ly = locs["B"]
        log.info(f"== 队伍选择页 == {hit_desc('B')}，点击队伍")
        click(left + lx + w // 2, top + ly + h // 2, "队伍选择")
        time.sleep(1.0)
        continue

    if ok["J"]:
        unknown_count = 0
        log.info(f"== 队伍选择2 == {hit_desc('J')}，点击下一步")
        click(BTN_J[0], BTN_J[1], "队伍选择2 下一步")
        time.sleep(1.0)
        continue

    if ok["K"]:
        unknown_count = 0
        log.info(f"== 教练页 == {hit_desc('K')}，点击下一步")
        click(BTN_K[0], BTN_K[1], "教练页 下一步")
        time.sleep(1.0)
        continue

    if ok["A"]:
        unknown_count = 0
        h, w = tpls["A"].shape
        lx, ly = locs["A"]
        log.info(f"== 竞技场入口页 == {hit_desc('A')}，点击竞技场PVE")
        click(left + lx + w // 2, top + ly + h // 2, "竞技场PVE")
        time.sleep(1.0)
        continue

    # ===== 全不命中：比赛中，按 a + space =====
    unknown_count += 1
    if unknown_count == 1:
        save_debug(img_rgb, "in_match")
        log.info("未匹配到任何已知模板，判定为比赛中，开始按 a + space")

    if time.time() - last_a_time >= MATCH_PRESS_INTERVAL:
        press_a_and_space()
        last_a_time = time.time()

    waited = 0.0
    while waited < UNKNOWN_INTERVAL and not stop_flag["stop"]:
        time.sleep(0.1)
        waited += 0.1

listener.stop()
try:
    sct.close()
except Exception:
    pass
log.info("已退出")