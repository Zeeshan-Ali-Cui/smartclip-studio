import os
import sys
import argparse
import time
import re

# Add current dir to sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.ffmpeg_utils import get_video_info, export_clip, format_seconds
from core.clippers import (
    detect_audio_peaks,
    detect_scenes_pyscenedetect,
    detect_silence_speech_clips,
    generate_interval_clips,
    parse_manual_clips
)
from core.downloader import download_video_from_url
from core.viral_hook import detect_hook_and_viral_clips
from core.captions import transcribe_clip_native_whisper, generate_stylish_ass_from_phrases
from core.metadata_generator import generate_youtube_metadata, save_metadata_file
from core.thumbnail_generator import ThumbnailGenerator
from core.clip_finder import find_clips_zero_token_semantic, format_transcript_for_analysis

def main():
    parser = argparse.ArgumentParser(description="SmartClip Studio — 100% Free Video Shorts Clipper")
    parser.add_argument("-i", "--input", help="Path to input video file")
    parser.add_argument("-u", "--url", help="Live video link (YouTube, TikTok, Instagram, Twitter, etc.)")
    parser.add_argument("-m", "--mode", choices=["autoclip", "viral_hook", "audio_peak", "scene", "interval", "silence", "manual"], default="autoclip", help="Clipping strategy (default: autoclip)")
    parser.add_argument("-d", "--duration", type=float, default=30.0, help="Target clip duration in seconds (default: 30)")
    parser.add_argument("-k", "--top-k", type=int, default=4, help="Number of viral/peak clips (default: 4)")
    parser.add_argument("-f", "--format", choices=["vertical_blur", "vertical_crop", "original", "square"], default="vertical_blur", help="Output aspect ratio format")
    parser.add_argument("-o", "--output", default="output_clips", help="Output directory")
    parser.add_argument("--captions", action="store_true", help="Burn stylish colorful subtitles with offline Whisper")
    parser.add_argument("--caption-color", choices=["yellow", "lime", "cyan", "white", "red"], default="yellow", help="Caption color theme")
    parser.add_argument("--progress-bar", action="store_true", default=True, help="Add animated retention progress bar")
    parser.add_argument("--whisper-model", choices=["tiny", "base", "small"], default="tiny", help="Whisper model size")
    parser.add_argument("--language", default="auto", help="Spoken language hint (auto, en, ur, hi, etc.)")
    parser.add_argument("--timestamps", help="Timestamps string or file for manual mode")

    args = parser.parse_args()

    video_path = args.input
    temp_dir = os.path.join(BASE_DIR, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    video_title = "Video"

    if args.url:
        print(f"🌐 Fetching live link: {args.url} (Zero AI Tokens)...")
        meta = download_video_from_url(args.url, temp_dir)
        video_path = meta["file_path"]
        video_title = meta.get("title", "Online_Video")
        print(f"✅ Video ready: {video_title} ({meta['duration']}s)")

    if not video_path or not os.path.exists(video_path):
        print("[Error] Please provide either -i <file_path> or -u <video_url>")
        sys.exit(1)

    print(f"🎬 Loading video: {video_path}")
    info = get_video_info(video_path)
    print(f"📊 Video Info: {info['width']}x{info['height']} | {format_seconds(info['duration'])} | {info['fps']} FPS | {info['size_mb']} MB")

    clips = []
    print(f"🔍 Analyzing with mode: {args.mode.upper()}...")

    if args.mode == "autoclip":
        print("  [AutoClip] Transcribing speech for semantic conversational analysis...")
        phrases = transcribe_clip_native_whisper(video_path, model_name=args.whisper_model, language=args.language)
        if phrases:
            rows = format_transcript_for_analysis(phrases)
            clips = find_clips_zero_token_semantic(rows, min_clip_sec=max(15.0, args.duration * 0.7), max_clip_sec=args.duration * 1.5, target_count=args.top_k)
            for c in clips:
                c["badge"] = "AutoClip AI"
        if not clips:
            print("  [Fallback] Switching to viral hook audio analysis...")
            clips = detect_hook_and_viral_clips(video_path, info["duration"], clip_duration=args.duration, top_k=args.top_k)
    elif args.mode == "viral_hook":
        clips = detect_hook_and_viral_clips(video_path, info["duration"], clip_duration=args.duration, top_k=args.top_k)
    elif args.mode == "audio_peak":
        clips = detect_audio_peaks(video_path, info["duration"], clip_duration=args.duration, top_k=args.top_k)
    elif args.mode == "scene":
        clips = detect_scenes_pyscenedetect(video_path, threshold=27.0, min_duration=10.0, max_duration=args.duration * 1.5)
    elif args.mode == "interval":
        clips = generate_interval_clips(info["duration"], clip_duration=args.duration)
    elif args.mode == "silence":
        clips = detect_silence_speech_clips(video_path, info["duration"], target_duration=args.duration)
    elif args.mode == "manual":
        if args.timestamps:
            if os.path.exists(args.timestamps):
                with open(args.timestamps, "r", encoding="utf-8") as tf:
                    clips = parse_manual_clips(tf.read())
            else:
                clips = parse_manual_clips(args.timestamps)
        else:
            print("[Error] --timestamps required for manual mode!")
            sys.exit(1)

    if not clips:
        print("⚠️ No clips found with the given settings.")
        sys.exit(0)

    print(f"\n✅ Found {len(clips)} candidate clips:")
    for c in clips:
        badge = c.get("badge", "🎬")
        print(f"  [{c['id']}] {badge} | {c['title']} : {format_seconds(c['start'])} -> {format_seconds(c['end'])} ({c['duration']}s)")

    out_session_dir = os.path.join(args.output, f"batch_{int(time.time())}")
    os.makedirs(out_session_dir, exist_ok=True)
    sub_dir = os.path.join(BASE_DIR, "temp_subs")
    os.makedirs(sub_dir, exist_ok=True)

    print(f"\n🚀 Exporting clips in format: {args.format} (Captions: {args.captions}) ...")
    for idx, c in enumerate(clips):
        clean_title = re.sub(r'[^a-zA-Z0-9_\-]', '_', c["title"])
        out_name = f"{c['id']:02d}_{clean_title}.mp4"
        out_path = os.path.join(out_session_dir, out_name)

        phrases = []
        sub_path = None
        if args.captions and info["has_audio"]:
            print(f"  [{idx+1}/{len(clips)}] Transcribing subtitles for {clean_title}...")
            phrases = transcribe_clip_native_whisper(
                video_path,
                start_time=c["start"],
                end_time=c["end"],
                model_name=args.whisper_model,
                language=args.language
            )
            if phrases:
                sub_path = os.path.join(sub_dir, f"sub_cli_{c['id']}_{int(time.time())}.ass")
                generate_stylish_ass_from_phrases(
                    phrases,
                    output_ass_path=sub_path,
                    color_theme=args.caption_color,
                    placement="safe_lower",
                    total_clip_duration=c["duration"],
                    aspect_mode=args.format
                )

        print(f"  [{idx+1}/{len(clips)}] Exporting {out_name} ...")
        export_clip(
            video_path,
            out_path,
            start_time=c["start"],
            end_time=c["end"],
            aspect_mode=args.format,
            preset="fast",
            subtitles_ass_path=sub_path,
            add_progress_bar=args.progress_bar,
            progress_bar_color="yellow",
            enhance_audio=True
        )

        # Generate SEO Metadata Pack
        meta = generate_youtube_metadata(c, video_title=video_title, phrases=phrases)
        meta_file = os.path.join(out_session_dir, f"{c['id']:02d}_{clean_title}_metadata.txt")
        save_metadata_file(meta_file, meta, c)

        # Generate AutoClip High-CTR Cover Thumbnail (.jpg)
        thumb_gen = ThumbnailGenerator()
        cover_path = os.path.join(out_session_dir, f"{c['id']:02d}_{clean_title}_cover.jpg")
        thumb_gen.generate_clip_cover(
            video_path=out_path,
            output_path=cover_path,
            title=c["title"],
            virality_score=c.get("score", 90),
            category=c.get("badge", "VIRAL HOOK")
        )

    print(f"\n🎉 Successfully exported all clips with YouTube SEO metadata to: {out_session_dir}")

if __name__ == "__main__":
    main()
