from __future__ import annotations
import math, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# Procedural animated scene fallback. This is motion graphics, NOT falsely labelled
# as AI-generated video. It guarantees a moving, topic-related shot when licensed
# footage search fails and no explicitly-authorized free AI video provider exists.
W,H,FPS=720,1280,25
PALETTES={
 "shopping":((15,28,48),(34,89,111)),
 "city":((12,22,42),(46,74,105)),
 "phone":((22,27,48),(83,63,119)),
 "cash":((16,42,38),(34,106,77)),
 "saving":((20,45,39),(50,117,77)),
 "budget":((31,34,48),(76,83,112)),
 "sunrise":((28,34,66),(175,105,70)),
}
LABELS={
 "shopping":"消费现场","city":"城市生活","phone":"日常支出",
 "cash":"现金流","saving":"先存再花","budget":"记录预算","sunrise":"给未来留余地"
}
def make_motion_clip(key: str, out: Path, seconds: float=7.0):
    import numpy as np
    from PIL import Image
    frames=int(seconds*FPS)
    top,bottom=PALETTES.get(key,PALETTES["city"])
    font_path="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    try: font=ImageFont.truetype(font_path,42)
    except Exception: font=ImageFont.load_default()
    out.parent.mkdir(parents=True,exist_ok=True)
    raw=out.with_suffix(".frames.mp4")
    cmd=["ffmpeg","-y","-f","rawvideo","-vcodec","rawvideo","-pix_fmt","rgb24",
         "-s",f"{W}x{H}","-r",str(FPS),"-i","-","-an","-c:v","libx264",
         "-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(raw)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        for n in range(frames):
            t=n/frames
            ramp=np.linspace(0.0,1.0,H,dtype=np.float32)[:,None,None]
            top_arr=np.asarray(top,dtype=np.float32)[None,None,:]
            bottom_arr=np.asarray(bottom,dtype=np.float32)[None,None,:]
            gradient=np.broadcast_to((top_arr*(1-ramp)+bottom_arr*ramp).astype(np.uint8),(H,W,3)).copy()
            base=Image.fromarray(gradient,"RGB")
            d=ImageDraw.Draw(base,"RGBA")
            # Moving light bands, floating cards and orbiting coins provide visible motion.
            shift=int((t*W*1.4)%(W+220))-110
            d.ellipse((shift-180,150,shift+250,580),fill=(255,210,120,22))
            d.rounded_rectangle((70,360,650,850),radius=42,fill=(255,255,255,20),outline=(255,255,255,90),width=3)
            for j in range(5):
                yy=450+j*68+int(10*math.sin(t*2*math.pi+j))
                width=300+int(120*math.sin(t*2*math.pi+j*.7))
                d.rounded_rectangle((125,yy,125+width,yy+18),radius=9,fill=(255,255,255,95))
            cx=360+int(110*math.sin(t*2*math.pi))
            cy=650+int(22*math.cos(t*4*math.pi))
            d.ellipse((cx-72,cy-72,cx+72,cy+72),fill=(244,185,66,235),outline=(255,255,255,230),width=5)
            d.text((cx,cy), "¥",font=font,fill=(28,35,45,255),anchor="mm")
            d.text((W//2,1010),LABELS.get(key,"生活观察"),font=font,fill=(255,255,255,245),anchor="mm",stroke_width=1,stroke_fill=(0,0,0,120))
            # Subtle camera push-in is added by FFmpeg after frames are encoded.
            p.stdin.write(base.tobytes())
    finally:
        if p.stdin: p.stdin.close()
    err=p.stderr.read().decode("utf-8","replace") if p.stderr else ""
    rc=p.wait()
    if rc: raise RuntimeError("motion fallback encode failed: "+err[-1200:])
    subprocess.run(["ffmpeg","-y","-i",str(raw),"-vf","scale=720:1280,format=yuv420p","-an","-c:v","libx264","-preset","veryfast","-crf","23",str(out)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    raw.unlink(missing_ok=True)
    return {"kind":"procedural_motion_graphic","label":LABELS.get(key,key),"license":"Original generated graphics"}
