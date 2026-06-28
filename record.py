import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageSequenceClip
import os, argparse, sys, json

parser = argparse.ArgumentParser(description="LED Board single-text video recorder")
parser.add_argument("--text", type=str, default="ともちん")
parser.add_argument("--duration", type=float, default=10)
parser.add_argument("--fps", type=int, default=30)
parser.add_argument("--color", type=str, default="#00ff41")
parser.add_argument("--speed", type=int, default=3, choices=range(1,6))
parser.add_argument("--size", type=int, default=3, choices=range(1,6))
parser.add_argument("--glow", type=int, default=2, choices=range(0,4))
parser.add_argument("--matrix", type=int, default=1, choices=range(0,3))
parser.add_argument("--output", type=str, default=None)
parser.add_argument("--json", action="store_true", help="Output result as JSON to stdout")
args = parser.parse_args()

FPS = args.fps
DURATION = args.duration
TOTAL = int(FPS * DURATION)

SPEED_MAP = [0.25, 0.5, 1, 1.5, 2.5]
SPD = SPEED_MAP[args.speed - 1]

MATRIX_ROWS = [5, 7, 9]
NR = MATRIX_ROWS[args.matrix] * args.size

GLOW_LVLS = [0, 4, 8 + 4 * args.size, 16 + 8 * args.size]
GLOW = GLOW_LVLS[args.glow]

IS_RAINBOW = args.color.lower() == "rainbow"
if IS_RAINBOW:
    RGB = (255, 0, 65)
else:
    color_hex = args.color.lstrip("#")
    RGB = tuple(int(color_hex[i:i+2], 16) for i in (0, 2, 4))

def hsl_rgb(h):
    h = h % 360
    sec = h // 60
    f = h / 60 - sec
    p, q, t = 0, 1-f, f
    r=g=b=0
    if sec==0: r,g=1,t
    elif sec==1: r,g=q,1
    elif sec==2: g,b=1,t
    elif sec==3: g,b=q,1
    elif sec==4: r,b=t,1
    else: r,b=1,q
    return (int(r*255),int(g*255),int(b*255))

VW, VH = 720, 1280

DS = max(4, int(VH * 0.65 / NR))
DR = max(2, int(DS * 0.42))
COLS = max(4, int((VW - DS) / DS))
GAP = COLS

PAD = (VW - COLS * DS) // 2 + DS // 2
PAD_Y = (VH - NR * DS) // 2 + DS // 2

FP = "C:/Windows/Fonts/msgothic.ttc"
FALLBACK_FONTS = [
  "C:/Windows/Fonts/msgothic.ttc",
  "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
  "/System/Library/Fonts/AppleSDGothicNeo.ttc",
  None,
]

def find_font():
  for p in FALLBACK_FONTS:
    if p and os.path.exists(p):
      return p
  return None

def text_to_cols(text, height):
  fs = int(height * 0.85)
  font_path = find_font()
  try:
    font = ImageFont.truetype(font_path, fs) if font_path else ImageFont.load_default()
  except:
    font = ImageFont.load_default()
  tmp = Image.new('L', (1,1), 0)
  bb = ImageDraw.Draw(tmp).textbbox((0,0), text, font=font)
  tw = max(1, min(bb[2]-bb[0], 4000))
  img = Image.new('L', (tw+4, height), 0)
  ImageDraw.Draw(img).text((-bb[0], -bb[1]), text, fill=255, font=font)
  a = np.array(img)
  return [[bool(a[y,x]>128) for y in range(height)] for x in range(tw)]

def render_frame(columns, scroll_pos, color=None):
  if color is None: color = RGB
  img = Image.new('RGB', (VW, VH), (3, 3, 3))
  d = ImageDraw.Draw(img)
  total = len(columns) + GAP if columns else 1
  sp = scroll_pos % total
  bi = int(sp)
  gi = Image.new('RGBA', (VW, VH), (0,0,0,0))
  gd = ImageDraw.Draw(gi)
  for ci in range(COLS):
    cx = PAD + ci * DS
    idx = bi + ci
    if columns and idx < len(columns):
      col = columns[idx]
      for ri in range(NR):
        if ri < len(col) and col[ri]:
          cy = PAD_Y + ri * DS
          if GLOW:
            for gr,ga in [(12,18),(8,35),(4,55)]:
              gd.ellipse([cx-gr,cy-gr,cx+gr,cy+gr], fill=(*color,ga))
          d.ellipse([cx-DR,cy-DR,cx+DR,cy+DR], fill=color)
          hr = DR // 2
          d.ellipse([cx-hr,cy-hr,cx+hr,cy+hr], fill=(255,255,255))
    else:
      for ri in range(NR):
        cy = PAD_Y + ri * DS
        d.ellipse([cx-DR,cy-DR,cx+DR,cy+DR], fill=(30,30,30))
  result = Image.alpha_composite(img.convert('RGBA'), gi).convert('RGB')
  arr = np.array(result, dtype=np.int16)
  for y in range(60):
    a = int(160 * (1 - y/60))
    arr[y] = np.maximum(arr[y] - a, 0)
    arr[VH-1-y] = np.maximum(arr[VH-1-y] - a, 0)
  return Image.fromarray(arr.astype(np.uint8))

print(f"Rendering '{args.text}' {DURATION}s @ {FPS}fps...", file=sys.stderr)
cols = text_to_cols(args.text, NR)
print(f"  text columns: {len(cols)}", file=sys.stderr)

px_per_tick = SPD * 12.5
total_cols = len(cols) + GAP

frames = []
rhue = 0
for fi in range(TOTAL):
  t = fi / FPS
  sp = (t * px_per_tick) % total_cols
  if IS_RAINBOW:
    rhue = (rhue + 3) % 360
    color = hsl_rgb(rhue)
  else:
    color = RGB
  frames.append(np.array(render_frame(cols, sp, color)))
  if (fi+1) % max(1, TOTAL//10) == 0:
    pct = int((fi+1)/TOTAL*100)
    print(f"  {fi+1}/{TOTAL} ({pct}%)", file=sys.stderr)

out = args.output or f"led-{args.text}-{DURATION}s.mp4"
out = os.path.abspath(out)
print(f"Writing {out}...", file=sys.stderr)
ImageSequenceClip(frames, fps=FPS).write_videofile(
  out, codec="libx264", audio=False,
  ffmpeg_params=["-pix_fmt","yuv420p","-preset","medium","-crf","18"],
  logger=None)

if args.json:
  print(json.dumps({"ok":True, "output": out, "text": args.text, "duration": DURATION, "frames": TOTAL, "fps": FPS}))
else:
  print(f"\nDone → {out}", file=sys.stderr)
