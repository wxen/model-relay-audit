# Evidence behind a model relay evaluation / 模型中转评测的证据

[![Preview of the bilingual film, showing the matched 82-unit order / 82 件工单的配对回执预览](poster.jpg)](evidence-brief.mp4)

**[Play or download the film / 播放或下载样片](evidence-brief.mp4)** · [中文 WebVTT](captions.zh-Hans.vtt) · [English WebVTT](captions.en.vtt) · [Shot list, narration and evidence / 分镜、旁白与证据](storyboard.md)

A 2:24 silent evidence film for technical readers. A streamed and a non-streamed call reported identical usage but delivered different answers. Later scenes check what actually reached a local database, how long a visible answer was, and which input units a response attributed to instructions. All examples come from the December 5, 2026 evaluation in Singapore time.

这部 2 分 24 秒的无声取证样片从两份用量相同、交付却不同的工单回执入手，依次查看本地数据库、用户可见正文的分词结果，以及回包如何给输入用量分类。取材于 2026 年 12 月 5 日的新加坡时间评测。视频里出现的工单编号、库存和登录事件均为合成业务材料。

## Playback and voice production / 播放与配音

- The MP4 is H.264, 1600 × 900, 24 fps, with no audio track. Both language captions are visible on every shot. The separate WebVTT files are for accessible transcripts, future voice production and players that support external captions. Leave external captions off during ordinary playback to avoid duplicating the burned-in text.
- 样片使用 H.264 横屏编码，无音轨；两种语言字幕均已烧录。普通播放直接打开 MP4 即可。两份独立字幕供无障碍阅读、对时与后续配音使用。每个字幕段 12 秒，每幕两段，共六幕。
- For a voiced edition, record one language per version against the matching VTT, with a short breath between adjacent shots. The Chinese and English scripts are alternatives, not consecutive voice lines. Use the storyboard to verify numbers and case IDs before recording. No voice or music has been generated or licensed with this cut.
- 制作有声版时，中、英文各录一个版本。依对应字幕时码完成配音，镜头间留出换气时间；数字和工单编号可直接回查分镜里的证据链接。本包未附配音或配乐。

## Editing and rebuilding / 编辑与重建

The storyboard names the local figure or evidence behind each scene. The first beats of scenes 1, 3 and 5 use crops of previously published, redacted figures. The other graphics are drawn from the cited measurements. Colors reinforce labels and values. The player does not need to load a web page or fetch a font.

分镜按幕附图像与证据路径。第 1、3、5 幕的首镜取自脱敏实测图，其余图卡根据列出的数据绘制。数字和标签可独立于颜色阅读。播放无需联网。

To rebuild, install Python 3 with Pillow and a local FFmpeg executable that includes PNG input, the concat demuxer and libx264. From this directory run:

```sh
python3 render.py --source ../reports/2026-12-05 --ffmpeg ffmpeg
```

The script regenerates the storyboard, both caption files, poster and MP4. Source figures must occupy the relative paths used in the reports. On a machine with different fonts, set `EVIDENCE_CJK_FONT`, `EVIDENCE_LATIN_FONT` and `EVIDENCE_MONO_FONT` to suitable local font files. The renderer makes no network requests. The public package does not redistribute fonts or an encoder.

重建需安装 Pillow 与支持 PNG、concat 和 libx264 的本地 FFmpeg。脚本会生成分镜、字幕、封面以及视频。图片的相对位置与报告一致。可通过上列三个环境变量选择本机中文、西文和等宽字体。渲染脚本全程离线，发布包不附字体或编码器。
