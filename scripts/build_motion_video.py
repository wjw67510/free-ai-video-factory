from __future__ import annotations
import asyncio, json, os, re, shutil, subprocess, textwrap, time
from pathlib import Path
from urllib.parse import quote
import requests
import edge_tts
from scene_fallback import make_motion_clip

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
 # Prefer Mixkit free-stock footage: no API key and commercial-use Free licence.
 if media=="video":
  try:
   page=requests.get("https://mixkit.co/free-stock-video/",params={"q":term},headers={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"},timeout=30)
   page.raise_for_status()
   seen=set()
   for match in re.finditer(r'https://assets\\.mixkit\\.co/videos/(\\d+)/(\\d+)-(\\d{3,4})\\.mp4',page.text):
    vid=match.group(1)
    if vid in seen: continue
    seen.add(vid)
    preview=match.group(0)
    return {"title":"Mixkit stock video "+vid,"url":f"https://assets.mixkit.co/videos/{vid}/{vid}-1080.mp4","fallback_url":preview,"license":"Mixkit Stock Video Free License","artist":"Mixkit contributor","credit":"Mixkit (credit appreciated, not required)","source":"Mixkit","page_url":page.url}
  except Exception:
   pass
 # Commons fallback; verify the per-file licence before use.
 q={"action":"query","format":"json","generator":"search","gsrsearch":term+" filetype:video","gsrnamespace":6,"gsrlimit":20,"prop":"imageinfo","iiprop":"url|extmetadata"}
 try:
  r=requests.get("https://commons.wikimedia.org/w/api.php",params=q,headers={"User-Agent":UA},timeout=35); r.raise_for_status()
  for page in r.json().get("query",{}).get("pages",{}).values():
   info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata",{})
   lic=re.sub("<[^>]+>","",meta.get("LicenseShortName",{}).get("value",""))
   url=info.get("url","")
   if url and any(x.lower() in lic.lower() for x in ALLOW):
    return {"title":page.get("title",""),"url":url,"license":lic,"artist":re.sub("<[^>]+>","",meta.get("Artist",{}).get("value","")),"credit":re.sub("<[^>]+>","",meta.get("Credit",{}).get("value","")),"source":"Wikimedia Commons"}
 except Exception:
  pass
 return None
def download(url,path,fallback_url=None):
 urls=[url]+([fallback_url] if fallback_url else [])
 last_error=None
 for candidate in urls:
  try:
   with requests.get(candidate,headers={"User-Agent":UA},stream=True,timeout=60) as r:
    r.raise_for_status()
    total=0
    with open(path,"wb") as f:
     for chunk in r.iter_content(1024*512):
      if chunk:
       total+=len(chunk)
       if total>90*1024*1024: raise RuntimeError("source media exceeds 90MB cap")
       f.write(chunk)
   return
  except Exception as exc:
   last_error=exc
   Path(path).unlink(missing_ok=True)
 if last_error: raise last_error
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
   raw=WORK/f"raw-{i}.media"; download(asset["url"],raw,asset.get("fallback_url"))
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
 # Produce a real MP4 directly with FFmpeg. This avoids fragile browser-timeline linting.
 scene_dur=voice_dur/len(clips)
 concat_file=WORK/"clips.txt"
 concat_file.write_text("".join("file '"+str(p.resolve())+"'\n" for p in clips),encoding="utf-8")
 joined=WORK/"joined.mp4"
 run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat_file),"-c","copy",str(joined)])
 # Repeat the animated/stock sequence to cover the complete narration.
 srt=OUT/"字幕.srt"
 make_srt(STORY["script"],voice_dur,srt)
 subtitle_filter="subtitles="+str(srt.resolve())+":force_style='FontName=Noto Sans CJK SC,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=150'"
 final=OUT/"money-story.mp4"
 audio_filter="[1:a]volume=1.0[voice];[2:a]volume=0.16[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=2[a]"
 run(["ffmpeg","-y","-stream_loop","-1","-i",str(joined),"-i",str(voice),"-i",str(music),"-t",f"{voice_dur:.3f}","-vf",f"scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=25,setsar=1,{subtitle_filter}","-filter_complex",audio_filter,"-map","0:v:0","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-movflags","+faststart",str(final)])
 shutil.copy(voice,OUT/"旁白.mp3")
 shutil.copy(music,OUT/"背景音乐.mp3")
 (OUT/"发布文案.md").write_text("# "+STORY["title"]+"\n\n"+STORY["hook"]+"\n\n先储蓄，再记录，再设消费上限。你每个月最难控制的是哪类支出？\n\n#存钱 #生活常识 #理财习惯\n\n素材来源与许可证见 sources.json。待人工审核，不自动发布。",encoding="utf-8")
 (OUT/"sources.json").write_text(json.dumps({"footage":sources,"music":music_asset},ensure_ascii=False,indent=2),encoding="utf-8")
 probe=json.loads(run(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_type","-of","json",str(final)]))
 stream_types=[x.get("codec_type") for x in probe.get("streams",[])]
 if "video" not in stream_types or "audio" not in stream_types: raise RuntimeError("Final MP4 is missing audio/video stream")
 if float(probe.get("format",{}).get("duration",0))<voice_dur-1: raise RuntimeError("Final MP4 is shorter than narration")
 if final.stat().st_size<500000: raise RuntimeError("Final MP4 unexpectedly small")
 print(json.dumps({"title":STORY["title"],"duration":probe["format"]["duration"],"clips":len(clips),"audio_video_verified":True,"size":final.stat().st_size},ensure_ascii=False))
if __name__=="__main__": asyncio.run(main())
