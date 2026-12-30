# Lightweight 2D cartoon renderer: Pillow draws 4 poses per scene, ffmpeg loops them.
import sys, json, os, subprocess
from PIL import Image, ImageDraw

W, H, FPS = 720, 1280, 10
SKIN, INK = (255, 194, 140), (35, 28, 48)

def person(d, x, shirt, action, p, speaking=True):
    up = p % 2
    bob = -14 if up else 0
    if action == "surprise": bob = -40 if up else 0
    stride = (45 if up else -45) if action == "run" else 0
    for side in (-1, 1):  # legs and shoes
        foot = x + side * 45 + side * stride
        d.line([(x + side * 40, 900), (foot, 1030)], fill=(30, 60, 160), width=50)
        d.ellipse([foot - 45, 1010, foot + 45, 1060], fill=INK)
    hands = {-1: (x - 150, 850), 1: (x + 150, 850)}
    if action == "point": hands[1] = (x + 210, 640 + 25 * up)
    elif action == "surprise": hands = {-1: (x - 170, 560), 1: (x + 170, 560)}
    elif action == "run": hands = {-1: (x - 150, 720 + 120 * up), 1: (x + 150, 840 - 120 * up)}
    elif up: hands[1] = (x + 165, 790)
    for side, (hx, hy) in hands.items():  # arms
        d.line([(x + side * 80, 700 + bob), (hx, hy + bob)], fill=shirt, width=44)
        d.ellipse([hx - 30, hy - 30 + bob, hx + 30, hy + 30 + bob], fill=SKIN)
    d.rounded_rectangle([x - 100, 660 + bob, x + 100, 920 + bob], 60, fill=shirt)
    d.ellipse([x - 130, 420 + bob, x + 130, 680 + bob], fill=SKIN)
    d.chord([x - 135, 405 + bob, x + 135, 640 + bob], 180, 360, fill=INK)
    for side in (-1, 1):
        ex = x + side * 48
        d.ellipse([ex - 26, 515 + bob, ex + 26, 575 + bob], fill="white")
        d.ellipse([ex - 12, 532 + bob, ex + 12, 562 + bob], fill=INK)
    mouth = 34 if (speaking and up) or action == "surprise" else 8
    d.ellipse([x - 32, 615 + bob, x + 32, 615 + mouth + bob], fill=(150, 40, 50))

def scene(i, item, p):
    night = item["environment"] == "night"
    im = Image.new("RGB", (W, H), (18, 28, 70) if night else (255, 168, 90))
    d = ImageDraw.Draw(im)
    if night:
        d.ellipse([520, 120, 650, 250], fill=(250, 245, 200))
        for n in range(30):
            x, y = (n * 137) % W, (n * 89) % 500
            d.ellipse([x, y, x + 5, y + 5], fill="white")
        for x in (60, 660):
            d.rectangle([x - 25, 750, x + 25, 1000], fill=(90, 55, 35))
            d.ellipse([x - 130, 520, x + 130, 820], fill=(25, 110, 70))
        d.rectangle([0, 1000, W, H], fill=(30, 70, 55))
    else:
        for x in (70, 470):
            d.rounded_rectangle([x, 160, x + 180, 420], 20, fill=(120, 200, 240), outline="white", width=14)
            d.line([(x + 90, 160), (x + 90, 420)], fill="white", width=10)
        d.rectangle([0, 1000, W, H], fill=(150, 90, 60))
    if i % 3 == 1:
        person(d, 190, (40, 130, 210), "talk", 0, speaking=False)
        person(d, 500, (220, 40, 50), item["action"], p)
    else:
        person(d, 360, (220, 40, 50), item["action"], p)
    return im

def main(planfile, out):
    plan = json.load(open(planfile, encoding="utf-8"))
    for i, item in enumerate(plan):
        for p in range(4):
            scene(i, item, p).save(os.path.join(out, f"pose_{p}.png"))
        subprocess.run(["ffmpeg", "-y", "-stream_loop", "-1", "-framerate", "5", "-i", os.path.join(out, "pose_%d.png"),
            "-frames:v", str(item["frames"]), "-r", str(FPS), "-c:v", "libx264", "-preset", "ultrafast",
            "-threads", "1", "-pix_fmt", "yuv420p", os.path.join(out, f"clip_{i:03d}.mp4")], check=True, capture_output=True)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
