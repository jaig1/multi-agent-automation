"""
Generate TTS voiceover from SRT captions and merge with video.

Usage: python scripts/add_voiceover.py

Requires: OPENAI_API_KEY env var, ffmpeg on PATH
"""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from openai import OpenAI

# ── Config ────────────────────────────────────────────────────────────────────

VIDEO_INPUT = "multi-agent-automation-demo-with-captions.mp4"
VIDEO_OUTPUT = "multi-agent-automation-demo-final.mp4"
SRT_PATH = "tests/demo-captions.srt"
TTS_VOICE = "onyx"  # Options: alloy, echo, fable, onyx, nova, shimmer
TTS_MODEL = "tts-1-hd"


# ── SRT Parsing ───────────────────────────────────────────────────────────────

def parse_srt(path: str):
    """Parse SRT file into list of (start_sec, end_sec, text) tuples."""
    with open(path, "r") as f:
        content = f.read()

    blocks = content.strip().split("\n\n")
    entries = []

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue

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


# ── TTS Generation ────────────────────────────────────────────────────────────

def generate_tts(client: OpenAI, text: str, output_path: str):
    """Generate a TTS audio file for the given text."""
    with client.audio.speech.with_streaming_response.create(
        model=TTS_MODEL,
        voice=TTS_VOICE,
        input=text,
        speed=1.0,
    ) as response:
        response.stream_to_file(output_path)


def get_audio_duration(path: str) -> float:
    """Get duration of an audio file in seconds using ffprobe."""
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True,
    )
    return float(result.stdout.strip())


# ── Audio Assembly ────────────────────────────────────────────────────────────

def build_narration_track(captions, tts_dir: str, video_duration: float, output_path: str):
    """
    Build a narration track by concatenating each TTS clip with
    correctly-timed silence gaps between them using sequential ffmpeg calls.
    """
    import wave
    import struct

    # Step 1: Convert all MP3 clips to WAV (16-bit mono 24kHz)
    wav_clips = []
    for i, (start, end, _text) in enumerate(captions):
        mp3_path = os.path.join(tts_dir, f"caption_{i:02d}.mp3")
        wav_path = os.path.join(tts_dir, f"caption_{i:02d}.wav")
        if not os.path.exists(mp3_path):
            continue
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3_path, "-ar", "24000", "-ac", "1",
             "-sample_fmt", "s16", wav_path],
            capture_output=True,
        )
        wav_clips.append((i, start, end, wav_path))

    if not wav_clips:
        print("  No WAV clips produced.")
        return False

    # Step 2: Build a single WAV by writing silence + clip data at correct offsets
    sample_rate = 24000
    total_samples = int(video_duration * sample_rate)
    audio_data = [0] * total_samples  # silence buffer

    for i, start, end, wav_path in wav_clips:
        start_sample = int(start * sample_rate)
        with wave.open(wav_path, "rb") as wf:
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)
            samples = struct.unpack(f"<{n_frames}h", raw)

        # Write samples into the buffer at the correct offset
        for j, sample in enumerate(samples):
            pos = start_sample + j
            if pos < total_samples:
                audio_data[pos] = max(-32768, min(32767, audio_data[pos] + sample))

    # Step 3: Write combined WAV
    combined_wav = os.path.join(tts_dir, "narration.wav")
    with wave.open(combined_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(audio_data)}h", *audio_data))

    # Step 4: Convert to AAC
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", combined_wav, "-c:a", "aac", "-b:a", "128k", output_path],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"  ffmpeg error: {result.stderr[-300:]}")
        return False

    return True


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    client = OpenAI()

    print(f"Parsing captions: {SRT_PATH}")
    captions = parse_srt(SRT_PATH)
    print(f"  Found {len(captions)} caption blocks\n")

    # Get video duration
    video_duration = get_audio_duration(VIDEO_INPUT)
    print(f"Video duration: {video_duration:.1f}s\n")

    with tempfile.TemporaryDirectory() as tts_dir:
        # Step 1: Generate TTS for each caption
        print("Generating TTS audio clips...")
        for i, (start, end, text) in enumerate(captions):
            clip_path = os.path.join(tts_dir, f"caption_{i:02d}.mp3")
            print(f"  [{i+1}/{len(captions)}] {start:.1f}s-{end:.1f}s: {text[:60]}...")
            generate_tts(client, text, clip_path)
            duration = get_audio_duration(clip_path)
            print(f"           TTS duration: {duration:.1f}s (window: {end-start:.1f}s)")

        # Step 2: Build narration audio track
        print("\nBuilding narration track...")
        narration_path = os.path.join(tts_dir, "narration.m4a")
        success = build_narration_track(captions, tts_dir, video_duration, narration_path)

        if not success:
            print("Failed to build narration track.")
            return

        print(f"  Narration track: {narration_path}")
        narration_duration = get_audio_duration(narration_path)
        print(f"  Duration: {narration_duration:.1f}s")

        # Step 3: Merge video + narration
        print(f"\nMerging video + narration → {VIDEO_OUTPUT}")
        cmd = [
            "ffmpeg", "-y",
            "-i", VIDEO_INPUT,
            "-i", narration_path,
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            VIDEO_OUTPUT,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  ffmpeg error: {result.stderr[-500:]}")
            return

        size_mb = os.path.getsize(VIDEO_OUTPUT) / (1024 * 1024)
        print(f"\nDone! Output: {VIDEO_OUTPUT} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
