"""Rebuild the silent bilingual evidence film and its production documents."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT.parent / "reports" / "2026-12-05"
W, H, FPS, HOLD = 1600, 900, 24, 12
PAPER, INK, MUTED = "#f7f5ef", "#162b2d", "#41575a"
TEAL, ORANGE, RULE, MINT = "#006c62", "#ae4d22", "#aebfba", "#dbece6"
DARK, WHITE = "#133034", "#f8faf6"

SCENES = [
    ("工单登记了多少件？", "How many units were booked?", "工单回执 / ORDER RECEIPT",
     "Use the receipt figure as an exhibit, then put the two visible replies side by side. / 先展示回执对照图，再并列展示两端正文。",
     [("原始工单配对 / Paired request and response records", "行为与计费反证/盲回执单双流.jsonl"),
      ("收据图 / Receipt figure", "行为与计费反证/同题两种交付.png")],
     [("一张工单已经登记了 82 件货。状态、件数和回执号都写在题里。我们把完全相同的任务交给同一条模型线路两次。",
       "One work order recorded 82 units. The status, quantity and receipt number were all in the prompt. We sent the same task to the same model route twice."),
      ("打开流式，三项全部答对。关掉流式，正文只剩四个字母 JSON。两次都报 183 个输入 token、21 个输出 token。",
       "Streaming returned all three values. With streaming off, the body was just four letters: JSON. Both calls reported 183 input tokens and 21 output tokens.")]),
    ("只改一个开关", "One change across six matched pairs", "成对请求 / MATCHED REQUESTS",
     "Show the pair design, then distinguish the five paired successes from the single timeout. / 先呈现配对设计，再逐格区分五对完整响应与一次超时。",
     [("业务样本与两个客户端 / Business cases and independent HTTP check", "行为与计费反证/技术反证报告.en.md"),
      ("中文技术报告 / Chinese technical report", "行为与计费反证/技术反证报告.md")],
     [("我们把三张工单分别交给两条线路。每张工单在每条线上各发两次，逐字段核对，只有 stream 的真假值不同。",
       "Three work orders went to two routes. We sent each order twice per route. A field-by-field comparison found only one change: the Boolean value of stream."),
      ("六次流式全部正确。六次非流式，五次只回 JSON，一次读取超时。换一个客户端保存原始响应，也能看到那四个字母。",
       "All six streamed answers were correct. Five non-streamed calls returned only JSON and one timed out. A separate HTTP client also captured the four letters in a raw response.")]),
    ("正文之外，账本发生了什么？", "What happened in the ledger?", "工具执行 / TOOL EXECUTION",
     "Use the local trace figure and contrast the two database end states. / 使用本地工具轨迹图，随后对照两轮数据库终态。",
     [("工单执行图 / Execution figure", "工具续评/同一工单的两次执行.png"),
      ("工具实验与离线复核 / Tool trials and offline checks", "工具续评/技术续评.en.md"),
      ("中文技术续评 / Chinese tool report", "工具续评/技术续评.md")],
     [("另一组测试真的执行了本地工具。到货 37 件，损坏 8 件，应当入库 29 件。每次都用同样初始状态的新测试账本。",
       "A separate test actually ran local tools. Of 37 units received, eight were damaged, leaving 29 to book. Every run started with a fresh test ledger in the same state."),
      ("特殊线路前两次都入库 29 件。第三次却读了九条无关的合成登录事件，没有写入。三次最后的正文竟然一模一样。",
       "The special route booked 29 on each of its first two runs. On the third it read nine unrelated synthetic login events and made no write. All three final replies were identical.")]),
    ("可见正文已经超过上限", "The visible answer exceeded the cap", "独立分词 / TOKEN COUNT",
     "Build a three-row bar chart from independent counts. Separate the visible-text count from the service’s reported usage. / 绘制三条横柱，分清可见正文复算与服务自报。",
     [("K8 原题回执 / K8 original request and response", "证据/扩展实测.json"),
      ("原厂分词复算 / Publisher-tokenizer recount", "行为与计费反证/原厂分词复算.json")],
     [("在不同型号标签的一条线路上，我们把输出上限设为 8 个 token，请它用空格列出 1 至 40。它把四十个数字全写了出来。",
       "On a route with a different model label, we set the output limit to eight tokens and asked for 1 through 40, separated by spaces. All forty numbers were printed."),
      ("只数用户能看到的正文，所标型号的原厂分词器就数到了 79。接口报 106。即使完全不算不可见推理，正文也已经超限。",
       "The advertised model’s publisher tokenizer counted 79 tokens in the visible text alone. The service reported 106. The delivered answer exceeded the cap even before counting any hidden reasoning.")]),
    ("谁记下了这 248 个单位？", "Where did 248 input units come from?", "输入归因 / INPUT ATTRIBUTION",
     "Show the saved attribution figure, then isolate the change in the instruction field with the other 280 units fixed. / 展示归因图，再固定其余 280 项对照指令字段。",
     [("归因图 / Attribution figure", "三路代码审计/指令字段对照.png"),
      ("四种字段条件 / Four instruction conditions", "三路代码审计/公众稿.en.md"),
      ("中文解读 / Chinese account", "三路代码审计/公众稿.md")],
     [("同一道审计题，用户只发送一条消息，两条线路都报 528 个输入单位，其中 248 记在指令字段。显式传空字符串，结果没变。",
       "For one audit task, the caller sent only a user message. Both routes reported 528 input units, including 248 under instructions. An explicitly empty instruction string changed neither figure."),
      ("改填 19 字符的标记，指令用量变为 9，总输入降至 289。其余 280 始终不变。回包没有展示默认 248 所对应的文本。",
       "A 19-character marker brought instruction usage down to nine and total input to 289. The other 280 units stayed fixed. The responses did not reveal the text behind the default 248.")]),
    ("证据能回答到哪一步？", "What can the evidence establish?", "证据边界 / LIMITS OF INFERENCE",
     "End on the independent checks and their inference boundary. Keep links in the storyboard, off the video frame. / 以独立核验方法及归因边界收尾；链接仅放在分镜文档中。",
     [("技术主报告 / Main technical report", "技术报告.en.md"),
      ("中文主报告 / Chinese main technical report", "技术报告.md")],
     [("每个问题都要对到一种证据。检查交付，看原始响应；判断是否入库，看本地数据库；核对可见长度，重新分词。",
       "Each question has a corresponding check. Inspect the raw response for delivery, the local database for a booking, and an independent tokenization for visible length."),
      ("这些回执能证明本次样本里发生了什么。后台用了哪款模型、哪一层产生了默认计量，仍需独立的上游记录才能回答。",
       "These records establish what happened in the sampled requests. Identifying the backend model or the layer responsible for default metering still requires independent upstream evidence.")]),
]
FIGURES = {
    0: ("行为与计费反证/同题两种交付.png", (40, 309, 1365, 578)),
    2: ("工具续评/同一工单的两次执行.png", (40, 276, 1360, 591)),
    4: ("三路代码审计/指令字段对照.png", (42, 188, 1145, 536)),
}


def choose_font(names, env):
    if os.environ.get(env):
        return os.environ[env]
    for n in names:
        if Path(n).exists():
            return n
    raise RuntimeError(f"Set {env} to a local font file")


ZH = choose_font(["/System/Library/Fonts/Hiragino Sans GB.ttc",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                  "C:/Windows/Fonts/msyh.ttc"], "EVIDENCE_CJK_FONT")
EN = choose_font(["/System/Library/Fonts/HelveticaNeue.ttc",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                  "C:/Windows/Fonts/arial.ttf"], "EVIDENCE_LATIN_FONT")
MONO = choose_font(["/System/Library/Fonts/Menlo.ttc",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                    "C:/Windows/Fonts/consola.ttf"], "EVIDENCE_MONO_FONT")


def font(size, kind="en"):
    return ImageFont.truetype({"zh": ZH, "en": EN, "mono": MONO}[kind], size)


def text(d, xy, value, size, fill=INK, kind="en"):
    d.text(xy, value, font=font(size,kind), fill=fill, anchor="lt")


def wrapped(d, s, size, width, kind):
    units = list(s) if kind=="zh" else s.split()
    join = "" if kind=="zh" else " "
    lines=[]; line=""
    f=font(size,kind)
    for u in units:
        trial=line+join+u if line else u
        if line and d.textlength(trial,font=f)>width:
            lines.append(line.rstrip()); line=u
        else: line=trial
    if line: lines.append(line.strip())
    return lines


def box(d, bounds, fill, stroke=None):
    d.rounded_rectangle(bounds, radius=17, fill=fill, outline=stroke, width=2)


def info(d,x,y,zh,en):
    text(d,(x,y),zh,28,INK,"zh")
    text(d,(x,y+41),en,23,MUTED)


def cards(d, rows, y=243, low=555):
    for i,(zh,en,value,small,color) in enumerate(rows):
        x=72+746*i
        box(d,(x,y,x+715,low),"#ffffff",RULE)
        info(d,x+32,y+25,zh,en)
        text(d,(x+32,y+112),value,92,color,"mono")
        text(d,(x+34,low-49),small,24,MUTED)


def figure(im,d,scene,src):
    rel,crop=FIGURES[scene]
    with Image.open(src/rel) as original:
        cropim=original.convert("RGB").crop(crop)
        cropim=ImageOps.contain(cropim,(1400,275))
    box(d,(72,241,1528,564),"#f8f7f2",RULE)
    im.paste(cropim,((W-cropim.width)//2,241+(323-cropim.height)//2))


def bars(d, rows, scale):
    for i,(zh,en,val,col) in enumerate(rows):
        y=246+i*105
        info(d,91,y+5,zh,en)
        left=440; y0=y+16
        d.rounded_rectangle((left,y0,left+875,y0+41),radius=7,fill="#e1e7df")
        d.rounded_rectangle((left,y0,left+max(10,int(875*val/scale)),y0+41),radius=7,fill=col)
        text(d,(1355,y+3),str(val),47,col,"mono")


def paint(idx,src):
    scene,beat=divmod(idx,2)
    zh,en,kicker,_,_,cues=SCENES[scene]
    cn,english=cues[beat]
    im=Image.new("RGB",(W,H),PAPER); d=ImageDraw.Draw(im)
    text(d,(72,38),"EVIDENCE BRIEF   /   2026.12.05",23,MUTED,"mono")
    text(d,(895,39),kicker,23,TEAL,"zh")
    text(d,(1422,40),f"{scene+1:02} / 06",22,MUTED,"mono")
    d.line((72,88,1528,88),fill=RULE,width=2)
    text(d,(72,110),zh,54,INK,"zh"); text(d,(75,177),en,35,MUTED)
    if scene in FIGURES and beat==0:
        figure(im,d,scene,src)
    elif scene==0:
        cards(d,[("流式正文","Streamed content","82","units booked  /  VM-217-D",TEAL),
                 ("非流式正文","Non-streamed content","JSON","4 letters  /  no quantity",ORANGE)])
    elif scene==1 and beat==0:
        cards(d,[("三张工单","Distinct work orders","3","quantities: 36, 82, 54",TEAL),
                 ("两条线路","Tested routes","2","each tested with stream on / off",TEAL)])
    elif scene==1:
        cards(d,[("流式成功","Streamed: correct objects","6 / 6","all quantities and receipt IDs matched",TEAL),
                 ("非流式正确对象","Non-streamed: correct objects","0 / 6","5 returned JSON   +   1 read timeout",ORANGE)])
    elif scene==2:
        cards(d,[("前两轮分别入库","Stock booked on each of runs 1 and 2","29","inventory units, recorded in SQLite",TEAL),
                 ("第三轮读取登录事件","Login events read on run 3","9","synthetic records read; no booking",ORANGE)])
    elif scene==3:
        bars(d,[("请求上限","Requested cap",8,MUTED),("可见正文","Visible text, retokenized",79,TEAL),("接口自报","Reported output",106,ORANGE)],106)
    elif scene==4:
        bars(d,[("默认指令项","Default instructions",248,ORANGE),("短标记指令项","Instructions with a short marker",9,TEAL),("其余输入","All other input, unchanged",280,MUTED)],280)
    elif scene==5 and beat==0:
        for i,(a,b,c) in enumerate([("交付正文","Delivered content","Raw HTTP response"),("实际写入","Completed booking","SQLite ledger"),("可见长度","Visible length","Independent token count")]):
            y=244+100*i; box(d,(72,y,1528,y+80),"#ffffff",RULE)
            text(d,(96,y+19),a,31,INK,"zh");text(d,(420,y+23),b,28,MUTED);text(d,(1020,y+23),c,29,TEAL)
    else:
        cards(d,[("可由存档核验","Established by the records","VERIFIED","visible replies, tool actions, reported usage",TEAL),
                 ("仍需上游凭据","Requires upstream evidence","UNKNOWN","model identity and attribution origin",ORANGE)])
    d.rectangle((0,596,W,H),fill=DARK)
    text(d,(72,620),"中",22,"#9ed5c7","zh")
    lines=wrapped(d,cn,34,1380,'zh');assert len(lines)<=2,lines
    for i,l in enumerate(lines):text(d,(137,618+i*44),l,34,WHITE,"zh")
    d.line((72,720,1528,720),fill="#3f5a5c",width=1)
    text(d,(72,745),"EN",22,"#9ed5c7","mono")
    lines=wrapped(d,english,32,1375,'en');assert len(lines)<=3,lines
    for i,l in enumerate(lines):text(d,(137,742+i*39),l,32,WHITE)
    d.rectangle((0,893,round(W*(idx+1)/12),899),fill="#54b69f")
    return im


def timecode(seconds):
    return f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}.000"


def vtt_lines(text,lang):
    if lang=="en":return textwrap.wrap(text,77,break_long_words=False)
    # Break at punctuation where possible and preserve original wording.
    rows=[]
    while len(text)>40:
        at=max((i+1 for i,c in enumerate(text[:40]) if i>=20 and c in "，。；："),default=40)
        rows.append(text[:at]);text=text[at:]
    return rows+[text]


def write_documents():
    t={"zh-Hans":["WEBVTT",""],"en":["WEBVTT",""]}
    story=["# Shot list and bilingual narration / 分镜与双语旁白","",
           "144 seconds · Six scenes · 12 seconds per cue · 2026-12-05 (UTC+8).",
           "The voices below are alternative language tracks for a future recording. Both are burned into the silent cut as captions. / 以下中英文为独立配音稿；样片以双语字幕同时呈现。",""]
    for i,(zh,en,_,shot,refs,cues) in enumerate(SCENES):
        story.extend([f"## {timecode(i*24)[:8]}–{timecode((i+1)*24)[:8]}  {zh} · {en}","",shot,""])
        for j,(cn,eng) in enumerate(cues):
            n=i*2+j;times=f"{timecode(n*HOLD)} --> {timecode((n+1)*HOLD)}"
            for lang,line in [('zh-Hans',cn),('en',eng)]:
                t[lang].extend([str(n+1),times,*vtt_lines(line,lang),""])
            story.extend([f"**{timecode(n*HOLD)[:8]}–{timecode((n+1)*HOLD)[:8]}**","",cn,"",eng,""])
        story.extend(["Sources / 证据",""]+[f"- [{label}](../reports/2026-12-05/{rel})" for label,rel in refs]+[""])
    for lang,lines in t.items():
        (ROOT/f"captions.{lang}.vtt").write_text("\n".join(lines)+"\n",encoding="utf8")
    (ROOT/"storyboard.md").write_text("\n".join(story),encoding="utf8")


def encode(ffmpeg,src):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        base=Path(tmp); segments=[]
        for idx in range(12):
            img=paint(idx,src)
            name=f"shot{idx:02d}"
            still=base/(name+".png");segment=base/(name+".mp4")
            img.save(still)
            if idx==1:
                thumb=img.copy();thumb.thumbnail((1200,675))
                thumb.save(ROOT/"poster.jpg",quality=86,optimize=True)
            subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-loop","1","-framerate","1","-i",str(still),
                            "-t",str(HOLD),"-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-tune","stillimage",
                            "-crf","18","-pix_fmt","yuv420p","-g",str(FPS*HOLD),"-threads","3",str(segment)],check=True)
            segments.append("file '"+segment.name+"'")
        listing=base/"parts.txt";listing.write_text("\n".join(segments)+"\n")
        subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i",str(listing),
                        "-c","copy","-an","-movflags","+faststart",str(ROOT/"evidence-brief.mp4")],check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=DEFAULT_SOURCE,help="Directory containing the 2026-12-05 reports and figures")
    parser.add_argument("--ffmpeg",default="ffmpeg",help="FFmpeg executable with libx264")
    args=parser.parse_args()
    write_documents()
    encode(args.ffmpeg,args.source)
