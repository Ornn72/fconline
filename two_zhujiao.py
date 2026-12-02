# 按P继续 ， 按ESC停止
# 模板配置用 JSON 风格：每个模板带 file（文件名）、name（中文说明）、enabled（开关）
# ★ 新增：只认“两张模板命中且位置挨在一起”才算满足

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
import math
import itertools

# ===== 配置 =====
TITLE = "FC ONLINE"
TEMPLATE_DIR = "templates"

# ★★★ 模板配置（JSON 风格，改这里切换/加注释）★★★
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
REQUIRED_HITS = 2         # 至少几张命中（保留，作为第一道门槛）
CONFIRM_TIMES = 2         # 连续多少次识别都满足才暂停（防误判）
START_DELAY = 2.0         # 启动后等待秒数

# ★★★ 新增：距离限制 ★★★
MAX_DISTANCE = 200        # 两张模板命中点之间的最大距离（像素），小于等于它才算“挨在一起”
                          # 先给 120，你按实际图标大小/间距调：太严就加大，太松就减小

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
def load_tpl(path):
    if not os.path.exists(path):
        log.error(f"模板不存在: {path}")
        exit()
    return cv2.imread(path, cv2.IMREAD_GRAYSCALE)

tpls = {}
tpl_names = {}
tpl_sizes = {}     # key -> (w, h)，算中心点用

for item in TEMPLATES:
    key = item["key"]
    name = item["name"]
    enabled = item["enabled"]
    path = os.path.join(TEMPLATE_DIR, item["file"])

    if not enabled:
        log.info(f"模板 {key}（{name}）已禁用，跳过加载")
        continue

    tpl = load_tpl(path)
    tpls[key] = tpl
    tpl_names[key] = name
    tpl_sizes[key] = (tpl.shape[1], tpl.shape[0])   # (宽, 高)
    log.info(f"模板 {key}（{name}）已加载: {tpl.shape}")

if not tpls:
    log.error("没有任何启用的模板，程序退出")
    exit()

log.info("启用的模板: " + ", ".join(f"{k}（{tpl_names[k]}）" for k in tpls))
log.info(f"距离限制：两张命中点距离 <= {MAX_DISTANCE} 像素才算“挨在一起”")

def find(gray, tpl):
    """返回 (最大匹配值, 命中点中心坐标)"""
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return max_val, max_loc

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

# ===== 判断是否满足停止条件（命中 + 位置挨在一起）=====
def check_hits():
    gray = snap_gray()
    if gray is None:
        return False, {}, {}

    scores = {}    # key -> 分数
    centers = {}   # key -> 命中点中心坐标 (cx, cy)

    for k, tpl in tpls.items():
        score, loc = find(gray, tpl)
        scores[k] = score
        if score >= THRESHOLD:
            tw, th = tpl_sizes[k]
            cx = loc[0] + tw // 2
            cy = loc[1] + th // 2
            centers[k] = (cx, cy)

    # 命中的模板数量不够，直接不满足
    if len(centers) < REQUIRED_HITS:
        return False, scores, centers

    # 在命中的模板里，找任意一对距离 <= MAX_DISTANCE 的
    hit_keys = list(centers.keys())
    for a, b in itertools.combinations(hit_keys, 2):
        (x1, y1), (x2, y2) = centers[a], centers[b]
        dist = math.hypot(x1 - x2, y1 - y2)
        if dist <= MAX_DISTANCE:
            log.info(f"找到挨在一起的一对：{a}（{tpl_names[a]}）与 {b}（{tpl_names[b]}），距离 {dist:.1f}px")
            return True, scores, centers

    return False, scores, centers

# ===== 键盘监听 =====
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
         f"连续 {CONFIRM_TIMES} 次满足“命中 {REQUIRED_HITS} 张且其中两张距离 <= {MAX_DISTANCE}px”才暂停，"
         f"按 P 继续，按 Esc 完全停止")

while not stop_flag["stop"]:
    if not continue_flag["go"]:
        time.sleep(0.1)
        continue

    click(CLICK_POINT[0], CLICK_POINT[1])
    time.sleep(CLICK_POST_DELAY)

    confirmed = 0
    last_scores = {}
    last_centers = {}

    for _ in range(CONFIRM_TIMES):
        ok, scores, centers = check_hits()
        last_scores = scores
        last_centers = centers
        if ok:
            confirmed += 1
        else:
            break
        time.sleep(0.2)

    if confirmed >= CONFIRM_TIMES:
        hit_desc = ", ".join(
            f"{k}（{tpl_names.get(k, k)}）={v:.3f}" for k, v in last_scores.items()
        )
        log.info(f"连续 {CONFIRM_TIMES} 次满足“两张挨在一起”，暂停点击。分数: {hit_desc}")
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