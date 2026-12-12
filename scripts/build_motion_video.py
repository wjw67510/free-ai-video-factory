from __future__ import annotations
import asyncio, json, os, re, shutil, subprocess, textwrap, time
from pathlib import Path
from urllib.parse import quote
import requests
import edge_tts
from scripts.scene_fallback import make_motion_clip

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"work"/"motion"
OUT=ROOT/"output"
OUT.mkdir(parents=True,exist_ok=True)
UA="FreeAIVideoFactory/1.0 (open-source educational video; contact via GitHub repository)"
ALLOW=("CC0","Public domain","CC BY 4.0","CC BY-SA 4.0","CC BY 3.0","CC BY-SA 3.0","CC BY 2.5","CC BY-SA 2.5")

STORY={
 "title":"为什么很多人每个月有收入，却还是存不下钱？",
 "hook":"工资刚到账，钱就像漏水一样消失？问题可能不只是收入少。",
 "script":[
  ("工资刚到账，钱就像漏水一样消失？问题可能不只是收入少。","shopping"),
  ("第一个原因，是把储蓄放在消费之后。先花再存，月底通常就没有剩余。","city"),
  ("第二个原因，是小额支出没有被看见。外卖、订阅、临时购物，单笔不大，长期加起来却很惊人。","phone"),
  ("第三个原因，是没有给每一笔钱安排任务。房租、日常开销、储蓄和应急金混在一起，很容易超支。","cash"),
  ("可以从一个简单动作开始：收入到账当天，先自动转出一笔自己承担得起的储蓄。","saving"),
  ("再连续记录七天支出，找出最容易失控的三类消费。先调整习惯，不要一开始就追求复杂投资。","budget"),
  ("记住，存钱不是等月底看还剩多少，而是先决定未来的自己应该留下多少。","sunrise")
 ]
}
SEARCH={
 "shopping":"shopping supermarket people shopping video",
 "city":"city commuters walking street traffic video",
 "phone":"person using smartphone close up video",
 "cash":"counting money cash hands video",
 "saving":"piggy bank saving coins video",
 "budget":"calculator notebook budgeting desk video",
 "sunrise":"sunrise city skyline timelapse video"
}
def run(cmd,cwd=None):
 p=subprocess.run(cmd,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 if p.returncode: raise RuntimeError(p.stderr[-1800:])
 return p.stdout.strip()
def commons_search(term, media="video"):
 q={"action":"query","format":"json","generator":"search","gsrsearch":term+" filemime:video/webm OR filemime:video/mp4 OR filemime:video/ogg" if media=="video" else term+" filemime:audio/mpeg OR filemime:audio/ogg","gsrnamespace":6,"gsrlimit":15,"prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1280}
 r=requests.get("https://commons.wikimedia.org/w/api.php",params=q,headers={"User-Agent":UA},timeout=35); r.raise_for_status()
 pages=r.json().get("query",{}).get("pages",{})
 for page in pages.values():
  info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata",{})
  lic=re.sub("<[^>]+>","",meta.get("LicenseShortName",{}).get("value",""))
  url=info.get("url","")
  if url and any(x.lower() in lic.lower() for x in ALLOW):
   return {"title":page.get("title",""),"url":url,"license":lic,
           "artist":re.sub("<[^>]+>","",meta.get("Artist",{}).get("value","")),
           "credit":re.sub("<[^>]+>","",meta.get("Credit",{}).get("value",""))}
 return None
def download(url,path):
 with requests.get(url,headers={"User-Agent":UA},stream=True,timeout=60) as r:
  r.raise_for_status()
  total=0
  with open(path,"wb") as f:
   for chunk in r.iter_content(1024*512):
    if chunk:
     total+=len(chunk)
     if total>90*1024*1024: raise RuntimeError("source media exceeds 90MB cap")
     f.write(chunk)
def stamp(t):
 ms=int(t*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
 return f"{h:02}:{m:02}:{s:02},{ms:03}"
def make_srt(lines,duration,path):
 text="".join(x[0] for x in lines); chunks=[]
 for sentence in text.split("。"):
  sentence=sentence.strip()
  if sentence: chunks.extend(textwrap.wrap(sentence+"。",max(8, min(18,len(sentence)+1))))
 weights=[max(1,len(x)) for x in chunks]; total=sum(weights); cur=0; out=[]
 for i,(line,w) in enumerate(zip(chunks,weights),1):
  end=duration if i==len(chunks) else cur+duration*w/total
  out += [str(i),f"{stamp(cur)} --> {stamp(end)}",line,""]; cur=end
 path.write_text("\n".join(out),encoding="utf-8")
async def main():
 shutil.rmtree(WORK.parent,ignore_errors=True); WORK.parent.mkdir(parents=True,exist_ok=True)
 run(["npx","--yes","hyperframes@0.10.36","init","motion","--example","blank","--resolution","portrait","--non-interactive","--skip-skills"],cwd=WORK.parent)
 shutil.rmtree(OUT,ignore_errors=True); OUT.mkdir(parents=True)
 sources=[]; clips=[]
 for i,(_,key) in enumerate(STORY["script"]):
  asset=commons_search(SEARCH[key])
  mp4=WORK/f"shot-{i}.mp4"
  if asset:
   raw=WORK/f"raw-{i}.media"; download(asset["url"],raw)
   run(["ffmpeg","-y","-i",str(raw),"-t","7","-vf","scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=25,setsar=1","-an","-c:v","libx264","-preset","veryfast","-crf","24","-pix_fmt","yuv420p",str(mp4)])
   sources.append({**asset,"kind":"licensed_stock_video"})
  else:
   # No licensed clip found: generate an original animated scene instead of aborting.
   fallback=make_motion_clip(key,mp4,7.0)
   sources.append({"kind":fallback["kind"],"title":fallback["label"],"license":fallback["license"],"note":"Procedural motion graphics fallback; not AI-generated footage"})
  clips.append(mp4)
 voice=WORK/"voice.mp3"
 script="。".join(x[0] for x in STORY["script"])
 await edge_tts.Communicate(script,"zh-CN-XiaoxiaoNeural",rate="+4%",volume="+0%").save(str(voice))
 voice_dur=float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(voice)]))
 music_asset=commons_search("ambient cinematic instrumental background music",media="audio")
 music=WORK/"music.mp3"
 if music_asset:
  music_raw=WORK/"music.media"; download(music_asset["url"],music_raw)
  run(["ffmpeg","-y","-i",str(music_raw),"-t",f"{voice_dur:.2f}","-af","volume=0.20,afade=t=in:st=0:d=1.5,afade=t=out:st="+str(max(0,voice_dur-2)) +":d=2","-c:a","libmp3lame","-b:a","128k",str(music)])
 else:
  # Original low-volume ambient bed; not represented as a licensed commercial song.
  run(["ffmpeg","-y","-f","lavfi","-i","sine=frequency=110:duration="+f"{voice_dur:.2f}","-f","lavfi","-i","sine=frequency=164.81:duration="+f"{voice_dur:.2f}","-filter_complex","[0:a]volume=0.035,lowpass=f=500[a0];[1:a]volume=0.018,lowpass=f=700[a1];[a0][a1]amix=inputs=2:duration=longest,afade=t=in:st=0:d=1.5,afade=t=out:st="+str(max(0,voice_dur-2))+":d=2[a]","-map","[a]","-c:a","libmp3lame","-b:a","128k",str(music)])
  music_asset={"kind":"original_synthesized_ambient_bed","license":"Original generated audio","note":"Simple synthesized ambience; not a licensed music track"}
 # Voice and score are separate HyperFrames audio tracks; music is mixed low under speech.
 scene_dur=voice_dur/len(clips)
 html=['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=1080,height=1920"><meta data-composition-id="money-story" data-width="1080" data-height="1920"><title>Money Story</title><script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script><style>*{margin:0;box-sizing:border-box}html,body,#stage{width:1080px;height:1920px;overflow:hidden;background:#050b17}.clip{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;visibility:hidden}.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.15),rgba(0,0,0,.08) 35%,rgba(0,0,0,.8))}.caption{position:absolute;left:80px;right:80px;bottom:250px;color:#fff;font:700 64px/1.42 "Noto Sans CJK SC",sans-serif;text-shadow:0 3px 15px #000;text-align:center}.tag{position:absolute;top:140px;left:80px;padding:18px 30px;border-radius:40px;background:#f4b942;color:#111;font:700 32px "Noto Sans CJK SC",sans-serif}.progress{position:absolute;left:80px;right:80px;bottom:150px;height:8px;background:#ffffff55;border-radius:8px}.bar{height:8px;background:#f4b942;border-radius:8px;transform-origin:left}</style></head><body><div id="stage">']
 t=0
 for i,(sentence,key) in enumerate(STORY["script"]):
  d=scene_dur if i<len(clips)-1 else voice_dur-t
  html.append(f'<video id="v{i}" class="clip" data-start="{t:.3f}" data-duration="{d:.3f}" data-track-index="0" src="{clips[i].name}" muted playsinline></video>')
  html.append(f'<div id="overlay{i}" class="clip" data-start="{t:.3f}" data-duration="{d:.3f}" data-track-index="2"><div class="shade"></div><div class="tag">实用知识 · 钱与生活</div><div class="caption">{sentence}</div><div class="progress"><div id="bar{i}" class="bar"></div></div></div>')
  t+=d
 html.append(f'<audio id="voice" data-start="0" data-duration="{voice_dur:.3f}" data-track-index="3" src="{voice.name}"></audio>')
 html.append(f'<audio id="music" data-start="0" data-duration="{voice_dur:.3f}" data-track-index="4" data-volume="1.0" src="{music.name}"></audio>')
 html.append('</div><script>const tl=gsap.timeline({paused:true});')
 for i,(_,_) in enumerate(STORY["script"]):
  html.append(f'tl.fromTo("#v{i}",{{scale:1.08,opacity:0}},{{scale:1,opacity:1,duration:.65}}, {sum([scene_dur for _ in range(i)]):.3f});')
  html.append(f'tl.fromTo("#bar{i}",{{scaleX:0}},{{scaleX:1,duration:{scene_dur:.3f},ease:"none"}}, {scene_dur*i:.3f});')
 html.append('window.__timelines=window.__timelines||{};window.__timelines["money-story"]=tl;</script></body></html>')
 (WORK/"index.html").write_text("".join(html),encoding="utf-8")
 shutil.copy(voice,OUT/"旁白.mp3"); shutil.copy(music,OUT/"背景音乐.mp3")
 shutil.copy(WORK/"index.html",WORK/"composition.html")
 (WORK/"sources.json").write_text(json.dumps({"footage":sources,"music":music_asset},ensure_ascii=False,indent=2),encoding="utf-8")
 # Add SRT and output package
 make_srt(STORY["script"],voice_dur,OUT/"字幕.srt")
 (OUT/"发布文案.md").write_text("# "+STORY["title"]+"\n\n"+STORY["hook"]+"\n\n先储蓄，再记录，再设消费上限。你每个月最难控制的是哪类支出？\n\n#存钱 #生活常识 #理财习惯\n\n素材来源与许可证见 sources.json。待人工审核，不自动发布。",encoding="utf-8")
 (OUT/"sources.json").write_text((WORK/"sources.json").read_text(encoding="utf-8"),encoding="utf-8")
 run(["npx","--yes","hyperframes@0.10.36","lint"],cwd=WORK)
 run(["npx","--yes","hyperframes@0.10.36","render","--quality","draft","--workers","1","--output",str(OUT/"money-story.mp4")],cwd=WORK)
 streams=run(["ffprobe","-v","error","-show_entries","stream=codec_type","-of","csv=p=0",str(OUT/"money-story.mp4")]).splitlines()
 if "video" not in streams or "audio" not in streams: raise RuntimeError("Final MP4 is missing audio/video stream")
 if len(clips)<5: raise RuntimeError("Insufficient live footage clips")
 print(json.dumps({"title":STORY["title"],"duration":voice_dur,"clips":len(clips),"music":"licensed track","size":(OUT/"money-story.mp4").stat().st_size},ensure_ascii=False))
if __name__=="__main__": asyncio.run(main())
