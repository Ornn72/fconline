from pynput.keyboard import Controller, Listener, Key
import time

kb = Controller()
stop_flag = {"stop": False}


def on_press(key):
    if key == Key.esc:
        print("检测到 ESC，准备退出", flush=True)
        stop_flag["stop"] = True


listener = Listener(on_press=on_press)
listener.start()

INTERVAL = 2.0  # 每隔 2 秒按一次空格

print(f"启动：每 {INTERVAL} 秒按一次空格，按 ESC 退出", flush=True)

count = 0
try:
    while not stop_flag["stop"]:
        count += 1
        kb.press(Key.space)
        time.sleep(0.05)              # 按住 50ms 再松开
        kb.release(Key.space)
        print(f"第 {count} 次按下空格 @ {time.strftime('%H:%M:%S')}", flush=True)

        # 用 monotonic 定时，避免 sleep 漂移累积
        deadline = time.monotonic() + INTERVAL
        while time.monotonic() < deadline and not stop_flag["stop"]:
            time.sleep(min(0.1, deadline - time.monotonic()))
finally:
    listener.stop()
    try:
        kb.release(Key.space)         # 兜底，防止按键卡住
    except Exception:
        pass
    print("已退出", flush=True) 