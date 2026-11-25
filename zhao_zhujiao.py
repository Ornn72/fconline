# 按P继续 ， 按ESC停止

from pynput.keyboard import Listener, Key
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

TEMPLATE_DIR = "templates"
TPL_FILES = {
    "zj1": os.path.join(TEMPLATE_DIR, "zj1.png"),
    "zj2": os.path.join(TEMPLATE_DIR, "zj2.png"),
    "zj3": os.path.join(TEMPLATE_DIR, "zj3.png"),
    "zj4": os.path.join(TEMPLATE_DIR, "zj4.png"),
}

THRESHOLD = 0.92          # 匹配阈值
CLICK_POINT = (1456, 914) # 点击坐标
CLICK_INTERVAL = 0.5      # 点击间隔（秒）
CLICK_POST_DELAY = 0.5    # 点击后等待画面刷新（秒）
REQUIRED_HITS = 2         # 需要同时命中的模板数量
CONFIRM_TIMES = 2         # 连续多少次识别都满足才暂停（防误判）
START_DELAY = 2.0         # 启动后等待秒数，留时间切到游戏窗口

# ===== 日志 =====
os.makedirs("logs", exist_ok=True)
logfile = f"logs/click_{time.strftime('%Y%m%d_%H%M%S')}.log"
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

# ===== 模板加载 =====
def load_tpl(p):
    if not os.path.exists(p):
        log.error(f"模板不存在: {p}")
        exit()
    return cv2.imread(p, cv2.IMREAD_GRAYSCALE)

tpls = {}
for k, p in TPL_FILES.items():
    tpls[k] = load_tpl(p)
log.info("模板加载完成: " + ", ".join(f"{k}={v.shape}" for k, v in tpls.items()))

def find(gray, tpl):
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(res)
    return max_val

# ===== 窗口 =====
wins = [w for w in gw.getWindowsWithTitle(TITLE) if w.title.strip()]
if not wins:
    log.error("没找到 FC ONLINE 窗口")
    exit()
win = wins[0]
left, top, width, height = win.left, win.top, win.width, win.height
if left <= -30000:
    log.error("窗口最小化，请手动点开")
    exit()
log.info(f"窗口区域: {left},{top} {width}x{height}")

# ===== 截图 =====
sct = mss.MSS()
monitor = {"left": left, "top": top, "width": width, "height": height}

def snap_gray():
    try:
        shot = sct.grab(monitor)
        img = np.array(Image.frombytes("RGB", shot.size, shot.rgb))
        return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    except Exception as e:
        log.warning(f"截图失败: {e}")
        return None

# ===== 点击 =====
def click(x, y):
    ctypes.windll.user32.SetCursorPos(int(x), int(y))
    time.sleep(0.1)
    ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.1)

# ===== 判断是否满足停止条件 =====
def check_hits():
    gray = snap_gray()
    if gray is None:
        return 0, {}
    scores = {k: find(gray, tpl) for k, tpl in tpls.items()}
    hit_count = sum(1 for v in scores.values() if v >= THRESHOLD)
    return hit_count, scores

# ===== 键盘监听：P 继续/退出，Esc 完全停止 =====
continue_flag = {"go": True}
stop_flag = {"stop": False}

def on_press(key):
    try:
        # Esc：完全停止
        if key == Key.esc:
            stop_flag["stop"] = True
            log.info("[监听] 检测到 Esc，完全停止程序")
            return False

        # P：暂停/继续
        if getattr(key, 'char', None) == 'p':
            if not continue_flag["go"]:
                continue_flag["go"] = True
                log.info("[监听] 检测到 P，继续点击")
            else:
                stop_flag["stop"] = True
                log.info("[监听] 检测到 P（运行中），准备退出")
                return False
    except Exception:
        pass

listener = Listener(on_press=on_press)
listener.start()

# ===== 启动前等待 =====
log.info(f"程序将在 {START_DELAY:.1f} 秒后开始，请现在切换到游戏窗口……")
time.sleep(START_DELAY)

# ===== 主循环 =====
log.info(f"启动：每 {CLICK_INTERVAL}s 点击一次 {CLICK_POINT}，"
         f"点击后等 {CLICK_POST_DELAY}s 再识别，"
         f"连续 {CONFIRM_TIMES} 次命中任意 {REQUIRED_HITS} 张模板才暂停，按 P 继续，按 Esc 完全停止")

while not stop_flag["stop"]:
    # 若处于暂停状态，等待 P 键
    if not continue_flag["go"]:
        time.sleep(0.1)
        continue

    # 点击一次
    click(CLICK_POINT[0], CLICK_POINT[1])

    # 等待画面刷新
    time.sleep(CLICK_POST_DELAY)

    # 连续确认
    confirmed = 0
    last_scores = {}
    last_hit_count = 0
    for _ in range(CONFIRM_TIMES):
        hit_count, scores = check_hits()
        last_scores = scores
        last_hit_count = hit_count
        if hit_count >= REQUIRED_HITS:
            confirmed += 1
        else:
            break
        time.sleep(0.2)  # 两次确认之间稍等

    if confirmed >= CONFIRM_TIMES:
        hit_desc = ", ".join(f"{k}={v:.3f}" for k, v in last_scores.items())
        log.info(f"连续 {CONFIRM_TIMES} 次命中 {last_hit_count} 张模板，暂停点击。分数: {hit_desc}")
        log.info("按 P 键继续……（按 Esc 完全停止）")
        continue_flag["go"] = False
        continue

    # 未满足，等待剩余时间，保持整体节奏为 CLICK_INTERVAL
    waited = 0.0
    remaining = max(0.0, CLICK_INTERVAL - CLICK_POST_DELAY)
    while waited < remaining and not stop_flag["stop"]:
        time.sleep(0.05)
        waited += 0.05

listener.stop()
try:
    sct.close()
except Exception:
    pass
log.info("已退出")