"""
Burn SRT captions into the demo video as a text overlay.
Usage: python scripts/burn_captions.py
"""

import re
from moviepy import VideoFileClip, TextClip, CompositeVideoClip


def parse_srt(path: str):
    """Parse an SRT file into a list of (start_sec, end_sec, text) tuples."""
    with open(path, "r") as f:
        content = f.read()

    blocks = content.strip().split("\n\n")
    entries = []

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue

        # Parse timestamp line: 00:00:01,000 --> 00:00:10,000
        ts_match = re.match(
            r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})",
            lines[1],
        )
        if not ts_match:
            continue

        g = ts_match.groups()
        start = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + int(g[3]) / 1000
        end = int(g[4]) * 3600 + int(g[5]) * 60 + int(g[6]) + int(g[7]) / 1000
        text = " ".join(lines[2:])

        entries.append((start, end, text))

    return entries


def main():
    video_path = "multi-agent-automation-demo-raw.mp4"
    srt_path = "tests/demo-captions.srt"
    output_path = "multi-agent-automation-demo-with-captions.mp4"

    print(f"Loading video: {video_path}")
    video = VideoFileClip(video_path)

    print(f"Parsing captions: {srt_path}")
    captions = parse_srt(srt_path)
    print(f"  Found {len(captions)} caption blocks")

    clips = [video]

    for start, end, text in captions:
        # Clamp to video duration
        if start >= video.duration:
            continue
        end = min(end, video.duration)

        txt_clip = (
            TextClip(
                text=text,
                font_size=22,
                color="white",
                font="Arial",
                stroke_color="black",
                stroke_width=2,
                method="caption",
                size=(video.w - 100, None),
                text_align="center",
            )
            .with_position(("center", video.h - 80))
            .with_start(start)
            .with_duration(end - start)
        )
        clips.append(txt_clip)

    print("Compositing video with captions...")
    final = CompositeVideoClip(clips)
    final.write_videofile(
        output_path,
        codec="libx264",
        fps=video.fps or 25,
        preset="medium",
        logger="bar",
    )

    print(f"\nDone! Output: {output_path}")


if __name__ == "__main__":
    main()
