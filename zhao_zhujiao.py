# 按P继续 ， 按ESC停止
# 模板配置用 JSON 风格：每个模板带 file（文件名）、name（中文说明）、enabled（开关）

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

# ★★★ 模板配置（JSON 风格，改这里切换/加注释）★★★
# 每个模板：
#   file    : 图片文件名（放在 templates 目录下）
#   name    : 中文说明，方便记忆这个模板是干嘛的
#   enabled : True 启用 / False 禁用（禁用后不加载、不匹配，文件保留）
TEMPLATES = [
    {"key": "zj1", "file": "zj1.png", "name": "鼓",   "enabled": False},
    {"key": "zj2", "file": "zj2.png", "name": "牛",   "enabled": True},
    {"key": "zj3", "file": "zj3.png", "name": "趟",   "enabled": True},
    {"key": "zj4", "file": "zj4.png", "name": "灯",   "enabled": False},
    {"key": "zj5", "file": "zj5.png", "name": "搓",   "enabled": False}, 
]

THRESHOLD = 0.92          # 匹配阈值
CLICK_POINT = (1456, 914) # 点击坐标
CLICK_INTERVAL = 0.5      # 点击间隔（秒）
CLICK_POST_DELAY = 0.5    # 点击后等待画面刷新（秒）
REQUIRED_HITS = 2         # 需要同时命中的模板数量（在启用的模板里算）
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

# ===== 模板加载（只加载 enabled=True 的）=====
def load_tpl(path):
    if not os.path.exists(path):
        log.error(f"模板不存在: {path}")
        exit()
    return cv2.imread(path, cv2.IMREAD_GRAYSCALE)

tpls = {}          # key -> 图片矩阵
tpl_names = {}     # key -> 中文名（日志用）

for item in TEMPLATES:
    key = item["key"]
    name = item["name"]
    enabled = item["enabled"]
    path = os.path.join(TEMPLATE_DIR, item["file"])

    if not enabled:
        log.info(f"模板 {key}（{name}）已禁用，跳过加载")
        continue

    tpls[key] = load_tpl(path)
    tpl_names[key] = name
    log.info(f"模板 {key}（{name}）已加载: {tpls[key].shape}")

if not tpls:
    log.error("没有任何启用的模板，程序退出")
    exit()

log.info("启用的模板: " + ", ".join(f"{k}（{tpl_names[k]}）" for k in tpls))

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

# ===== 判断是否满足停止条件（只在启用的模板里算）=====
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
        if key == Key.esc:
            stop_flag["stop"] = True
            log.info("[监听] 检测到 Esc，完全停止程序")
            return False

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
    if not continue_flag["go"]:
        time.sleep(0.1)
        continue

    click(CLICK_POINT[0], CLICK_POINT[1])
    time.sleep(CLICK_POST_DELAY)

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
        time.sleep(0.2)

    if confirmed >= CONFIRM_TIMES:
        # 日志里用中文名显示，方便对照
        hit_desc = ", ".join(
            f"{k}（{tpl_names.get(k, k)}）={v:.3f}" for k, v in last_scores.items()
        )
        log.info(f"连续 {CONFIRM_TIMES} 次命中 {last_hit_count} 张模板，暂停点击。分数: {hit_desc}")
        log.info("按 P 键继续……（按 Esc 完全停止）")
        continue_flag["go"] = False
        continue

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