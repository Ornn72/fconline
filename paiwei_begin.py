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


# ==================游戏里空格按键绑定长传按键


# ===== 配置 =====
TITLE = "FC ONLINE"
TPL_ESC = "templates/esc.png"     # 结束画面锚点
THRESHOLD = 0.75
INTERVAL = 2.0                    # 每 2 秒一轮
HOLD_SECONDS = 1.5              # space 按住多久（蓄力时长），自己调
ESC_PRESS_COUNT = 5               # 找到后连续按 5 下 Esc

# ===== 日志 =====
os.makedirs("logs", exist_ok=True)
logfile = f"logs/space_run_{time.strftime('%Y%m%d_%H%M%S')}.log"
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
if not os.path.exists(TPL_ESC):
    log.error(f"模板不存在: {TPL_ESC}"); exit()
tpl_esc = cv2.imread(TPL_ESC, cv2.IMREAD_GRAYSCALE)
log.info(f"模板加载完成 esc={tpl_esc.shape}")

def find(gray, tpl):
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return max_val, max_loc

# ===== 窗口 =====
wins = [w for w in gw.getWindowsWithTitle(TITLE) if w.title.strip()]
if not wins:
    log.error("没找到 FC ONLINE 窗口"); exit()
win = wins[0]
if win.isMinimized:
    win.restore(); time.sleep(0.8)
try:
    ctypes.windll.user32.SetForegroundWindow(win._hWnd)
    log.info("已切到游戏前台")
except Exception as e:
    log.warning(f"切前台失败: {e}")
time.sleep(0.8)

left, top, width, height = win.left, win.top, win.width, win.height
if left <= -30000:
    log.error("窗口最小化，请手动点开"); exit()
log.info(f"窗口区域: {left},{top} {width}x{height}")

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

def check_esc():
    try:
        shot = sct.grab(monitor)
        img = np.array(Image.frombytes("RGB", shot.size, shot.rgb))
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        val, _ = find(gray, tpl_esc)
        return val >= THRESHOLD, val
    except Exception as e:
        log.warning(f"截图/匹配失败: {e}")
        return False, 0.0

# ===== 主循环 =====
log.info(f"启动：每 {INTERVAL} 秒按住 space {HOLD_SECONDS} 秒再释放，并查 esc.png；按 p 停止")

count = 0

while not stop_flag["stop"]:
    count += 1
    # 蓄力：按住 space，持续 HOLD_SECONDS
    kb.press(Key.space)
    log.info(f"第 {count} 次按住 space（蓄力 {HOLD_SECONDS}s）")
    hold_waited = 0.0
    while hold_waited < HOLD_SECONDS:
        if stop_flag["stop"]:
            break
        time.sleep(0.05)
        hold_waited += 0.05
    kb.release(Key.space)
    log.info(f"第 {count} 次松开 space（释放）")

    # 每轮都查 esc.png
    found, val = check_esc()
    log.info(f"检查 esc.png 分数={val:.3f} 找到={found}")
    if found:
        log.info(f"找到结束画面，连续按 {ESC_PRESS_COUNT} 下 Esc，然后继续")
        for i in range(ESC_PRESS_COUNT):
            kb.press(Key.esc)
            time.sleep(0.05)
            kb.release(Key.esc)
            time.sleep(0.15)
        log.info("Esc 已按完，继续 space 循环")

    # 等待 INTERVAL，拆段以便及时响应 p
    waited = 0.0
    while waited < INTERVAL:
        if stop_flag["stop"]:
            break
        time.sleep(0.1)
        waited += 0.1

listener.stop()
try:
    sct.close()
except Exception:
    pass
log.info("已退出")