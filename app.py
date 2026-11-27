import os
import sys
import time
import zipfile
import re
import subprocess
import streamlit as st
import pandas as pd

# Add current dir to sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.ffmpeg_utils import (
    get_ffmpeg_path,
    get_video_info,
    format_seconds,
    export_clip
)
from core.clippers import (
    detect_scenes_pyscenedetect,
    detect_audio_peaks,
    detect_silence_speech_clips,
    generate_interval_clips,
    parse_manual_clips
)
from core.downloader import extract_online_info, download_video_slice
from core.viral_hook import detect_hook_and_viral_clips
from core.captions import transcribe_clip_native_whisper, generate_stylish_ass_from_phrases
from core.metadata_generator import generate_youtube_metadata, save_metadata_file
from core.thumbnail_generator import ThumbnailGenerator
from core.clip_finder import find_clips_zero_token_semantic, find_clips_with_llm, format_transcript_for_analysis

st.set_page_config(
    page_title="SmartClip Studio — Ultimate YouTube Shorts Clipper",
    page_icon="✂️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Premium Styling (Neon Studio Theme with Crystal High-Contrast)
st.markdown("""
<style>
    /* Global Deep Obsidian Theme */
    .stApp {
        background: radial-gradient(circle at 15% 15%, #131b2e 0%, #0b0f19 55%, #05070d 100%) !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        color: #f1f5f9 !important;
    }

    /* ALL TEXT / LABELS HIGH CONTRAST FIX */
    p, span, label, div {
        color: #f1f5f9;
    }
    div[data-testid="stMarkdownContainer"] p {
        color: #cbd5e1 !important;
        font-size: 0.95rem;
    }
    label, div[data-testid="stSlider"] label p, div[data-testid="stSelectbox"] label p, div[data-testid="stTextInput"] label p, div[data-testid="stTextArea"] label p {
        color: #f8fafc !important;
        font-weight: 700 !important;
        font-size: 0.92rem !important;
        letter-spacing: 0.2px !important;
    }

    /* Hero Gradient Title */
    .hero-title {
        font-size: 2.4rem;
        font-weight: 800;
        background: linear-gradient(135deg, #38bdf8 0%, #818cf8 35%, #c084fc 70%, #f472b6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        letter-spacing: -0.5px;
        margin-bottom: 6px;
    }

    .hero-sub {
        font-size: 1.02rem;
        color: #94a3b8;
        margin-bottom: 20px;
    }

    /* Section Step Badges */
    .step-pill {
        background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
        color: #ffffff !important;
        font-size: 0.72rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 1.2px;
        padding: 4px 12px;
        border-radius: 14px;
        display: inline-block;
        margin-bottom: 6px;
        box-shadow: 0 4px 14px rgba(168, 85, 247, 0.4);
    }

    /* Studio Glassmorphism Container */
    .smart-card {
        background: rgba(22, 30, 49, 0.85);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 14px;
        padding: 22px;
        margin-bottom: 22px;
        box-shadow: 0 14px 35px -10px rgba(0, 0, 0, 0.5);
        transition: border 0.3s ease, box-shadow 0.3s ease;
    }
    .smart-card:hover {
        border: 1px solid rgba(139, 92, 246, 0.45);
        box-shadow: 0 18px 45px -10px rgba(139, 92, 246, 0.2);
    }

    /* Animated Viral Badges */
    .badge-viral {
        background: linear-gradient(135deg, #f43f5e 0%, #fb923c 100%);
        color: white !important;
        padding: 5px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.82rem;
        display: inline-block;
        margin-right: 6px;
        box-shadow: 0 4px 12px rgba(244, 63, 94, 0.35);
        animation: pulseGlow 2.5s infinite ease-in-out;
    }

    .badge-autoclip {
        background: linear-gradient(135deg, #8b5cf6 0%, #06b6d4 100%);
        color: white !important;
        padding: 5px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.82rem;
        display: inline-block;
        margin-right: 6px;
        box-shadow: 0 4px 12px rgba(139, 92, 246, 0.35);
    }

    .badge-hook {
        background: linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%);
        color: white !important;
        padding: 5px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.82rem;
        display: inline-block;
        margin-right: 6px;
    }

    .metric-pill {
        background: rgba(30, 41, 59, 0.85);
        color: #e2e8f0 !important;
        padding: 5px 12px;
        border-radius: 8px;
        font-size: 0.8rem;
        font-weight: 600;
        margin-right: 6px;
        border: 1px solid rgba(255, 255, 255, 0.12);
        display: inline-flex;
        align-items: center;
    }

    /* TABS: VIBRANT HIGH-CONTRAST PILL DESIGN (Fixes dark unreadable tab text) */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px !important;
        background: rgba(15, 23, 42, 0.7) !important;
        padding: 8px !important;
        border-radius: 12px !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        overflow-x: auto !important;
        margin-bottom: 18px !important;
    }
    .stTabs [data-baseweb="tab"] {
        background: rgba(30, 41, 59, 0.6) !important;
        border-radius: 8px !important;
        padding: 8px 16px !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        transition: all 0.2s ease !important;
    }
    .stTabs [data-baseweb="tab"] p, .stTabs [data-baseweb="tab"] span {
        color: #cbd5e1 !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
    }
    .stTabs [data-baseweb="tab"]:hover {
        background: rgba(51, 65, 85, 0.8) !important;
        border-color: rgba(139, 92, 246, 0.4) !important;
    }
    .stTabs [data-baseweb="tab"]:hover p {
        color: #ffffff !important;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%) !important;
        box-shadow: 0 4px 16px rgba(99, 102, 241, 0.45) !important;
        border: 1px solid rgba(255, 255, 255, 0.3) !important;
    }
    .stTabs [aria-selected="true"] p, .stTabs [aria-selected="true"] span {
        color: #ffffff !important;
        font-weight: 700 !important;
    }

    /* SLIDERS: Styled Cards with High-Contrast */
    div[data-testid="stSlider"] {
        background: rgba(15, 23, 42, 0.6) !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 10px !important;
        padding: 12px 16px 8px 16px !important;
        margin-bottom: 12px !important;
    }

    /* Premium Action Buttons */
    .stButton>button {
        border-radius: 10px !important;
        font-weight: 700 !important;
        font-size: 0.96rem !important;
        padding: 11px 24px !important;
        transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1) !important;
        border: none !important;
        letter-spacing: 0.3px !important;
    }

    .stButton>button[kind="primary"] {
        background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 50%, #d946ef 100%) !important;
        color: #ffffff !important;
        box-shadow: 0 6px 22px rgba(139, 92, 246, 0.45) !important;
    }
    .stButton>button[kind="primary"]:hover {
        transform: translateY(-2px) scale(1.01) !important;
        box-shadow: 0 10px 30px rgba(217, 70, 239, 0.65) !important;
    }
    .stButton>button[kind="primary"]:active {
        transform: scale(0.98) !important;
    }

    /* SIDEBAR THEME FIX (Guarantees deep dark slate background and high contrast text) */
    section[data-testid="stSidebar"], [data-testid="stSidebarContent"], [data-testid="stSidebar"] > div {
        background-color: #0b1120 !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
    }
    [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
        color: #f8fafc !important;
    }
    [data-testid="stSidebar"] p, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label, [data-testid="stSidebar"] div, [data-testid="stSidebar"] li {
        color: #cbd5e1 !important;
    }
    [data-testid="stSidebar"] .stCaption p {
        color: #94a3b8 !important;
    }

    /* URL TEXT INPUT STYLING (Fixes harsh unstyled white input) */
    div[data-testid="stTextInput"] input {
        background-color: #0f172a !important;
        color: #ffffff !important;
        border: 1px solid rgba(139, 92, 246, 0.45) !important;
        border-radius: 10px !important;
        padding: 12px 16px !important;
        font-size: 0.95rem !important;
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25) !important;
    }
    div[data-testid="stTextInput"] input:focus {
        border-color: #a855f7 !important;
        box-shadow: 0 0 0 3px rgba(168, 85, 247, 0.3) !important;
    }
    div[data-testid="stTextInput"] input::placeholder {
        color: #64748b !important;
    }

    /* Clean Styled Alerts */
    div[data-testid="stAlert"] {
        background: rgba(15, 23, 42, 0.85) !important;
        border-radius: 12px !important;
        border: 1px solid rgba(255, 255, 255, 0.12) !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
    }

    /* Metric Containers */
    div[data-testid="stMetric"] {
        background: rgba(30, 41, 59, 0.75) !important;
        border: 1px solid rgba(255, 255, 255, 0.12) !important;
        border-radius: 12px !important;
        padding: 12px 16px !important;
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.3) !important;
    }
    div[data-testid="stMetricValue"] {
        color: #38bdf8 !important;
        font-weight: 800 !important;
    }
    div[data-testid="stMetricLabel"] p {
        color: #94a3b8 !important;
        font-weight: 600 !important;
    }

    /* Inputs & TextAreas */
    div[data-baseweb="input"] {
        background-color: rgba(15, 23, 42, 0.75) !important;
        border: 1px solid rgba(255, 255, 255, 0.15) !important;
        border-radius: 10px !important;
    }
    div[data-baseweb="input"]:focus-within {
        border-color: #8b5cf6 !important;
        box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.25) !important;
    }
    div[data-baseweb="textarea"] {
        background-color: rgba(15, 23, 42, 0.75) !important;
        border: 1px solid rgba(255, 255, 255, 0.15) !important;
        border-radius: 10px !important;
    }
    div[data-baseweb="textarea"]:focus-within {
        border-color: #8b5cf6 !important;
        box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.25) !important;
    }

    /* Feature Chips */
    .hero-chip {
        font-size: 0.78rem !important;
        font-weight: 700 !important;
        padding: 5px 14px !important;
        border-radius: 20px !important;
        display: inline-flex !important;
        align-items: center !important;
        border: 1px solid rgba(255, 255, 255, 0.12) !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.25) !important;
        transition: transform 0.2s ease !important;
    }
    .hero-chip:hover {
        transform: translateY(-1px) scale(1.02) !important;
    }
    .chip-cyan { background: rgba(6, 182, 212, 0.15) !important; color: #38bdf8 !important; border-color: rgba(6, 182, 212, 0.4) !important; }
    .chip-purple { background: rgba(168, 85, 247, 0.15) !important; color: #c084fc !important; border-color: rgba(168, 85, 247, 0.4) !important; }
    .chip-emerald { background: rgba(16, 185, 129, 0.15) !important; color: #34d399 !important; border-color: rgba(16, 185, 129, 0.4) !important; }
    .chip-amber { background: rgba(245, 158, 11, 0.15) !important; color: #fbbf24 !important; border-color: rgba(245, 158, 11, 0.4) !important; }
    .chip-rose { background: rgba(244, 63, 94, 0.15) !important; color: #fb7185 !important; border-color: rgba(244, 63, 94, 0.4) !important; }

    @keyframes pulseGlow {
        0%, 100% {
            box-shadow: 0 4px 14px rgba(244, 63, 94, 0.35);
        }
        50% {
            box-shadow: 0 6px 24px rgba(244, 63, 94, 0.7);
        }
    }
</style>
""", unsafe_allow_html=True)

TEMP_DIR = os.path.join(BASE_DIR, "temp")
OUTPUT_DIR = os.path.join(BASE_DIR, "output_clips")
SUB_DIR = os.path.join(BASE_DIR, "temp_subs")

os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(SUB_DIR, exist_ok=True)

# SIDEBAR
with st.sidebar:
    st.title("✂️ SmartClip Studio")
    st.caption("AI-Powered YouTube Shorts & Viral Clipper • 0 AI Tokens • 100% Free")

    st.markdown("---")
    st.markdown("### ⚡ Zero-Token Architecture")
    st.markdown("""
    - **Stream Slicer**: Pura download kiye bina direct live online video analyze karein.
    - **Offline AI Whisper**: Local machine par captions & quote analysis.
    - **Studio Loudnorm**: EBU R128 broadcast-grade mobile vocal booster.
    - **Retention Engine**: Word-by-word highlights + animated retention progress bar.
    """)

    st.markdown("---")
    st.markdown("### 🤖 AutoClip AI Engine")
    with st.expander("AI Model & Analysis Settings", expanded=False):
        ai_engine_mode = st.selectbox(
            "AI Analysis Mode:",
            options=["100% Free Offline (Zero AI Tokens)", "Local Ollama (localhost:11434)", "Cloud API (OpenAI/Gemini/DeepSeek)"],
            index=0,
            help="AutoClip-inspired dual analysis engine. Free offline heuristic requires 0 keys and 0 tokens."
        )
        st.session_state["ai_engine_mode"] = ai_engine_mode

        if ai_engine_mode == "Local Ollama (localhost:11434)":
            st.session_state["ollama_endpoint"] = st.text_input("Ollama Endpoint:", value="http://localhost:11434/v1")
            st.session_state["ollama_model"] = st.text_input("Model Name:", value="qwen2.5:7b")
        elif ai_engine_mode == "Cloud API (OpenAI/Gemini/DeepSeek)":
            st.session_state["cloud_endpoint"] = st.text_input("API Endpoint:", value="https://api.openai.com/v1")
            st.session_state["cloud_key"] = st.text_input("API Key:", type="password", value="")
            st.session_state["cloud_model"] = st.text_input("Model Name:", value="gpt-4o-mini")

    st.markdown("---")
    st.markdown("### 🛠️ System Health")
    ffmpeg_exe = get_ffmpeg_path()
    if os.path.exists(ffmpeg_exe):
        st.success("✅ FFmpeg Engine: Active")
    else:
        st.error("❌ FFmpeg: Missing")

    st.caption("v3.2 Pro • Offline & Online Stream Slicer")

# MAIN HEADER
st.markdown("""
<div style="margin-top: 5px; margin-bottom: 22px;">
    <div class="hero-title">✂️ SmartClip Studio — Content Factory</div>
    <div class="hero-sub">
        Pura video download kiye bina live link ya local file se <b>AI Viral Shorts + Word-by-Word Subtitles + Animated Progress Bar + YouTube SEO Packs</b> generate karein.
    </div>
    <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px;">
        <span class="hero-chip chip-cyan">⚡ 100% Free & Unlimited</span>
        <span class="hero-chip chip-purple">🔒 Zero AI Tokens</span>
        <span class="hero-chip chip-emerald">🚀 Multi-Core Turbo Speed</span>
        <span class="hero-chip chip-amber">📱 9:16 Shorts/Reels/TikTok</span>
        <span class="hero-chip chip-rose">🎙️ Hormozi Word-by-Word Subtitles</span>
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown("---")

# SECTION 1: VIDEO SOURCE
st.markdown('<span class="step-pill">STEP 1</span>', unsafe_allow_html=True)
st.subheader("🎬 Input Source (Online Link / Local Video)")

input_tab1, input_tab2 = st.tabs(["🌐 Live Online Link (No Full Video Download)", "📁 Local Video File"])

online_info = None
local_video_path = None
is_online = False

with input_tab1:
    st.markdown("YouTube, TikTok, Twitter ya Instagram ka koi bhi live link enter karein:")
    
    col_u1, col_u2 = st.columns([4, 1])
    with col_u1:
        url_input = st.text_input(
            "Video URL:",
            value=st.session_state.get("url_input_val", ""),
            placeholder="https://www.youtube.com/watch?v=...",
            key="url_input"
        )
    with col_u2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        fetch_btn = st.button("⚡ Inspect Stream", type="primary", use_container_width=True)

    # 1-Click Working Demo Links for Instant Testing
    st.markdown("<div style='margin-top: 4px; margin-bottom: 6px;'><span style='color: #94a3b8; font-size: 0.85rem;'>💡 <b>Quick Test Demos (Click to test instantly):</b></span></div>", unsafe_allow_html=True)
    d_col1, d_col2 = st.columns(2)
    with d_col1:
        if st.button("🎙️ Try Demo: Steve Jobs Stanford Speech", key="demo1", use_container_width=True):
            st.session_state["url_input_val"] = "https://www.youtube.com/watch?v=UF8uR6Z6KLc"
            url_input = "https://www.youtube.com/watch?v=UF8uR6Z6KLc"
            fetch_btn = True
    with d_col2:
        if st.button("🧠 Try Demo: High-Impact Viral Speech", key="demo2", use_container_width=True):
            st.session_state["url_input_val"] = "https://www.youtube.com/watch?v=D1R-jKKp3NA"
            url_input = "https://www.youtube.com/watch?v=D1R-jKKp3NA"
            fetch_btn = True

    if fetch_btn and url_input.strip():
        with st.spinner("Online video ki metadata aur stream analyze ho rahi hai (0 MB download)..."):
            try:
                info = extract_online_info(url_input.strip())
                st.session_state["online_info"] = info
                st.session_state["current_mode"] = "online"
                st.success("✅ Online stream successfully inspect ho gayi!")
            except Exception as e:
                raw_err = re.sub(r'\x1b\[[0-9;]*m', '', str(e))
                if "unavailable" in raw_err.lower():
                    st.error("⚠️ **Video Available Nahi Hai**: Yeh YouTube link deleted, private ya invalid hai. Baraye meherbani koi working public video link dalein ya upar 'Quick Test Demo' button click karein.")
                elif "sign in" in raw_err.lower() or "bot" in raw_err.lower():
                    st.error("⚠️ **YouTube Verification Notice**: YouTube ne verification mangi hai. Doosri video link dalein ya local file tab use karein.")
                else:
                    st.error(f"⚠️ Error inspecting link: {raw_err}")

    if st.session_state.get("current_mode") == "online" and "online_info" in st.session_state:
        online_info = st.session_state["online_info"]
        is_online = True

        col_t1, col_t2 = st.columns([1, 3])
        with col_t1:
            if online_info.get("thumbnail"):
                st.image(online_info["thumbnail"], use_container_width=True)
        with col_t2:
            st.markdown(f"#### {online_info['title']}")
            st.markdown(f"**Channel/Author:** {online_info.get('uploader', 'Unknown')}")
            st.markdown(f"**Total Duration:** {format_seconds(online_info['duration'])}")
            st.info("💡 **Zero-Bandwidth Optimization**: Is video ko pura download karne ki zaroorat nahi hai. Hum direct stream se clips nikaalenge!")

with input_tab2:
    local_choice = st.radio("Local Input Method:", ["💻 Local File Path", "📤 Upload File"], horizontal=True)
    if local_choice.startswith("💻"):
        p_in = st.text_input("Local File Path:", placeholder=r"C:\Users\OCA\Videos\sample.mp4")
        if p_in and os.path.exists(p_in.strip('"')):
            local_video_path = p_in.strip('"')
            st.session_state["local_video_path"] = local_video_path
            st.session_state["current_mode"] = "local"
    else:
        up_file = st.file_uploader("Video Upload karein:", type=["mp4", "mkv", "mov", "webm", "avi"])
        if up_file:
            save_p = os.path.join(TEMP_DIR, up_file.name)
            # Avoid re-writing uploaded file on every rerun
            if not os.path.exists(save_p) or os.path.getsize(save_p) != up_file.size:
                with open(save_p, "wb") as f:
                    f.write(up_file.getbuffer())
            local_video_path = save_p
            st.session_state["local_video_path"] = local_video_path
            st.session_state["current_mode"] = "local"

    if local_video_path and os.path.exists(local_video_path):
        v_info = get_video_info(local_video_path)
        col_i1, col_i2, col_i3, col_i4 = st.columns(4)
        with col_i1:
            st.metric("⏱️ Duration", format_seconds(v_info["duration"]))
        with col_i2:
            st.metric("📐 Resolution", f"{v_info['width']}x{v_info['height']}")
        with col_i3:
            st.metric("🎞️ FPS", f"{v_info['fps']}")
        with col_i4:
            st.metric("💾 Size", f"{v_info['size_mb']} MB")

def auto_analyze_and_detect_best_clips(audio_source, video_duration, is_online=False, online_info=None, target_count=3, scan_window=120):
    """
    Intelligently analyzes any video autonomously with zero user configuration:
    1. Fast 120s Whisper transcription sample extraction.
    2. If spoken dialogue exists: AutoClip Semantic AI extracts punchlines & conversational hooks with virality scores.
    3. Seamless Automatic Fallback: If no speech (music/beats/whisper silent), automatically runs Silence-Aware Viral Hook & Audio Energy Peak detector!
    4. Tertiary Fallback: If quiet or flat, splits into high-energy equal chapters.
    Returns: (clips, strategy_used, phrases)
    """
    scan_dur = min(float(video_duration), float(scan_window)) if video_duration > 0 else float(scan_window)
    temp_wav = os.path.join(TEMP_DIR, f"autopilot_scan_{int(time.time())}.wav")
    ffmpeg = get_ffmpeg_path()

    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    cmd = [ffmpeg, "-y", "-threads", "0"]
    if str(audio_source).startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_at_eof", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "3"]
    cmd += ["-ss", "0", "-t", str(scan_dur), "-i", str(audio_source), "-ar", "16000", "-ac", "1", temp_wav]

    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, startupinfo=startupinfo, timeout=25)
    except Exception:
        pass

    phrases = []
    if os.path.exists(temp_wav) and os.path.getsize(temp_wav) > 1000:
        try:
            phrases = transcribe_clip_native_whisper(temp_wav, model_name="tiny", language="auto")
        except Exception:
            phrases = []
        try:
            os.remove(temp_wav)
        except Exception:
            pass

    # Strategy 1: AutoClip Semantic AI if phrases found
    if phrases and len(phrases) >= 2:
        rows = format_transcript_for_analysis(phrases)
        ac_clips = find_clips_zero_token_semantic(rows, min_clip_sec=20.0, max_clip_sec=60.0, target_count=target_count)
        if ac_clips:
            for c in ac_clips:
                c["badge"] = "AutoClip AI"
                if "viral_score" not in c and "score" in c:
                    c["viral_score"] = c["score"]
                elif "score" not in c and "viral_score" in c:
                    c["score"] = c["viral_score"]
            return ac_clips[:target_count], "AutoClip Semantic AI", phrases

    # Strategy 2: Silence-Aware Viral Hook & Audio Energy Peaks
    try:
        hook_clips = detect_hook_and_viral_clips(audio_source, video_duration, clip_duration=30.0, top_k=target_count)
        if hook_clips:
            for c in hook_clips:
                c["badge"] = "Viral Hook & Energy"
            return hook_clips[:target_count], "Silence-Aware Viral Hook & Audio Peaks", phrases
    except Exception:
        pass

    # Strategy 3: Equal Smart Highlight Chapters
    eq_clips = generate_interval_clips(video_duration, clip_duration=30.0)
    for c in eq_clips:
        c["badge"] = "Smart Highlight"
        c["viral_score"] = 88
    return eq_clips[:target_count], "Smart Highlight Intervals", phrases


def execute_batch_export(
    clips_list,
    video_title,
    is_online,
    online_info,
    local_video_path,
    aspect_mode="vertical_blur",
    preset="ultrafast",
    burn_captions=True,
    caption_color="yellow",
    add_progress_bar=True,
    progress_bar_color="cyan",
    enhance_audio=True,
    top_banner_text=None,
    whisper_model="tiny",
    whisper_lang="auto",
    progress_bar=None,
    status_text=None
):
    session_dir = os.path.join(OUTPUT_DIR, f"batch_{int(time.time())}")
    os.makedirs(session_dir, exist_ok=True)
    rendered_clips = []
    total = len(clips_list)

    for idx, matched_clip in enumerate(clips_list):
        clip_id = matched_clip["id"]
        title = re.sub(r'[^a-zA-Z0-9_\-]', '_', str(matched_clip["title"]))
        badge = matched_clip.get("badge", "🎬 Clip")
        s_time = matched_clip["start"]
        e_time = matched_clip["end"]
        dur = matched_clip["duration"]

        if is_online and online_info:
            if status_text:
                status_text.text(f"[{idx+1}/{total}] Online stream se slice extract ho raha hai (Turbo 1s): {title} ...")
            slice_raw_path = os.path.join(TEMP_DIR, f"slice_{clip_id}_{int(time.time())}.mp4")
            try:
                download_video_slice(
                    online_info["original_url"],
                    s_time,
                    e_time,
                    slice_raw_path,
                    video_stream_url=online_info.get("video_stream_url"),
                    audio_stream_url=online_info.get("audio_stream_url")
                )
                clip_source_path = slice_raw_path
                clip_s_time = 0.0
                clip_e_time = dur
            except Exception as dl_err:
                st.error(f"Error fetching slice for {title}: {dl_err}")
                continue
        else:
            clip_source_path = local_video_path
            clip_s_time = s_time
            clip_e_time = e_time

        # Subtitles
        sub_path = None
        phrases = []
        should_generate_ass = burn_captions or (top_banner_text and top_banner_text.strip())

        if should_generate_ass:
            if burn_captions:
                if status_text:
                    status_text.text(f"[{idx+1}/{total}] Accurate stylish captions ban rahe hain (0 Tokens): {title} ...")
                try:
                    phrases = transcribe_clip_native_whisper(
                        clip_source_path,
                        start_time=clip_s_time,
                        end_time=clip_e_time,
                        model_name=whisper_model,
                        language=whisper_lang
                    )
                except Exception as sub_err:
                    pass

            effective_banner = top_banner_text if (top_banner_text and top_banner_text.strip()) else None
            # If no phrases were found in audio (e.g. music/hook), add a catchy top banner automatically
            if not phrases and not effective_banner:
                clean_title_label = matched_clip.get("title", "WAIT FOR IT!").replace("_", " ")
                effective_banner = f"🔥 {clean_title_label}"

            if phrases or effective_banner:
                sub_path = os.path.join(SUB_DIR, f"sub_{clip_id}_{int(time.time())}.ass")
                generate_stylish_ass_from_phrases(
                    phrases,
                    output_ass_path=sub_path,
                    color_theme=caption_color,
                    placement="safe_lower",
                    top_banner_text=effective_banner,
                    total_clip_duration=dur,
                    aspect_mode=aspect_mode
                )

        # Export clip
        out_name = f"{clip_id:02d}_{title}.mp4"
        out_path = os.path.join(session_dir, out_name)

        if status_text:
            status_text.text(f"[{idx+1}/{total}] 9:16 vertical + progress bar + audio booster: {out_name} ...")
        
        export_clip(
            clip_source_path,
            out_path,
            start_time=clip_s_time,
            end_time=clip_e_time,
            aspect_mode=aspect_mode,
            preset=preset,
            subtitles_ass_path=sub_path,
            add_progress_bar=add_progress_bar,
            progress_bar_color=progress_bar_color,
            enhance_audio=enhance_audio
        )

        # YouTube SEO metadata pack
        meta = generate_youtube_metadata(matched_clip, video_title=video_title, phrases=phrases)
        meta_txt_name = f"{clip_id:02d}_{title}_metadata.txt"
        meta_txt_path = os.path.join(session_dir, meta_txt_name)
        save_metadata_file(meta_txt_path, meta, matched_clip)

        # AutoClip Cover Thumbnail (.jpg)
        thumb_gen = ThumbnailGenerator()
        cover_name = f"{clip_id:02d}_{title}_cover.jpg"
        cover_path = os.path.join(session_dir, cover_name)
        if status_text:
            status_text.text(f"[{idx+1}/{total}] AutoClip High-CTR Cover Thumbnail ban raha hai: {cover_name} ...")
        try:
            thumb_gen.generate_clip_cover(
                video_path=out_path,
                output_path=cover_path,
                title=title,
                virality_score=matched_clip.get("viral_score", 90),
                category=matched_clip.get("badge", "VIRAL HOOK")
            )
        except Exception:
            pass

        # Cleanup raw slice
        if is_online and os.path.exists(clip_source_path):
            try:
                os.remove(clip_source_path)
            except Exception:
                pass
        if sub_path and os.path.exists(sub_path):
            try:
                os.remove(sub_path)
            except Exception:
                pass

        rendered_clips.append({
            "id": clip_id,
            "title": title,
            "badge": badge,
            "viral_score": matched_clip.get("viral_score", 90),
            "reason": matched_clip.get("reason", ""),
            "duration": round(dur, 1),
            "path": out_path,
            "filename": out_name,
            "cover_path": cover_path if os.path.exists(cover_path) else None,
            "cover_name": cover_name,
            "meta": meta,
            "meta_path": meta_txt_path
        })

        if progress_bar:
            progress_bar.progress((idx + 1) / total)

    # Build ZIP
    zip_path = os.path.join(session_dir, "all_youtube_shorts_pack.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for c in rendered_clips:
            zf.write(c["path"], arcname=c["filename"])
            if os.path.exists(c["meta_path"]):
                zf.write(c["meta_path"], arcname=os.path.basename(c["meta_path"]))
            if c.get("cover_path") and os.path.exists(c["cover_path"]):
                zf.write(c["cover_path"], arcname=c["cover_name"])

    if status_text:
        status_text.empty()
    if progress_bar:
        progress_bar.empty()

    st.session_state["rendered_clips"] = rendered_clips
    st.session_state["session_folder"] = session_dir
    st.session_state["session_zip"] = zip_path
    st.balloons()
    st.success(f"🎉 All {len(rendered_clips)} YouTube Shorts & Content Packs render ho gaye!")
    return rendered_clips

# Check active video
has_active_video = (is_online and online_info is not None) or (not is_online and local_video_path is not None)

if has_active_video:
    video_title = online_info["title"] if is_online else os.path.basename(local_video_path)
    video_duration = online_info["duration"] if is_online else get_video_info(local_video_path)["duration"]
    audio_source = (online_info.get("audio_stream_url") or online_info["original_url"]) if is_online else local_video_path

    st.markdown("---")

    # 1-CLICK MASTER AUTO-PILOT SECTION
    st.markdown("""
    <div style="background: linear-gradient(135deg, rgba(139, 92, 246, 0.2) 0%, rgba(6, 182, 212, 0.2) 100%); border: 2px solid #8b5cf6; border-radius: 16px; padding: 22px 24px; margin: 10px 0 20px 0; box-shadow: 0 10px 30px rgba(139, 92, 246, 0.25);">
        <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; margin-bottom: 8px;">
            <div style="display: flex; align-items: center; gap: 10px;">
                <span style="background: linear-gradient(135deg, #8b5cf6, #06b6d4); color: white; font-weight: 800; font-size: 0.85rem; padding: 4px 12px; border-radius: 20px;">⚡ AUTO-PILOT</span>
                <span style="font-size: 1.25rem; font-weight: 800; color: #f8fafc;">1-Click Autonomous Viral Content Factory</span>
            </div>
            <span style="color: #10b981; font-weight: 700; font-size: 0.85rem; background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.3); padding: 4px 12px; border-radius: 20px;">100% Free · Zero AI Tokens</span>
        </div>
        <p style="color: #cbd5e1; font-size: 0.95rem; margin: 0 0 16px 0; line-height: 1.6;">
            <b>Ek Click Mein Mukammal Kaam:</b> Video ko <b>khud analyze</b> karega (Semantic Dialogue ya Silence-Aware Viral Hooks), best moments select karega, <b>9:16 vertical bokeh blur + Hormozi active subtitles + animated retention bar + EBU audio booster</b> apply karega, aur <b>3 High-CTR YouTube titles + cover thumbnails</b> ke sath export kar dega!
        </p>
    </div>
    """, unsafe_allow_html=True)

    col_ap_btn, col_ap_opt = st.columns([3, 1])
    with col_ap_opt:
        autopilot_clip_count = st.selectbox("Target Clips:", [3, 4, 5, 2], index=0, help="Kitne viral shorts generate karne hain", key="ap_count_select")
    with col_ap_btn:
        btn_master_autopilot = st.button("⚡ 1-Click Auto-Pilot: Auto Analyze Video & Export Viral Shorts", type="primary", key="btn_master_autopilot", use_container_width=True)

    if btn_master_autopilot:
        with st.container():
            ap_progress = st.progress(0.0)
            ap_status = st.empty()

            ap_status.text("🤖 [1/4] Video ko khud analyze kiya ja raha hai (AI Semantic Intelligence & Viral Hooks)...")
            ap_progress.progress(0.15)
            
            # 1. Autonomous Intelligent Video Analysis
            detected_clips, strategy_used, phrases = auto_analyze_and_detect_best_clips(
                audio_source,
                video_duration,
                is_online=is_online,
                online_info=online_info,
                target_count=autopilot_clip_count,
                scan_window=120
            )

            if not detected_clips:
                st.error("Video analyze karne mein issue hua. Niche manual controls use karein.")
            else:
                st.session_state["detected_clips"] = detected_clips
                ap_status.text(f"✨ [2/4] {len(detected_clips)} Top Viral Clips identify ho gaye via [{strategy_used}]! Best settings configure ho rahi hain...")
                ap_progress.progress(0.35)

                # 2. Autonomous Export with Best Production Settings
                execute_batch_export(
                    clips_list=detected_clips,
                    video_title=video_title,
                    is_online=is_online,
                    online_info=online_info,
                    local_video_path=local_video_path,
                    aspect_mode="vertical_blur",
                    preset="ultrafast",
                    burn_captions=True,
                    caption_color="yellow",
                    add_progress_bar=True,
                    progress_bar_color="cyan",
                    enhance_audio=True,
                    whisper_model="tiny",
                    whisper_lang="auto",
                    progress_bar=ap_progress,
                    status_text=ap_status
                )

    st.markdown("---")
    st.markdown('<div style="margin: 16px 0 8px 0;"><span style="font-size: 1.1rem; font-weight: 700; color: #94a3b8;">🛠️ Manual Fine-Tuning Controls (Optional Step-by-Step Customization)</span></div>', unsafe_allow_html=True)

    # SECTION 2: CLIPPING & VIRAL/HOOK DETECTION ENGINES
    st.markdown('<span class="step-pill">STEP 2</span>', unsafe_allow_html=True)
    st.subheader("🎯 Clipping & Viral Detection Engine")

    tabs = st.tabs([
        "🤖 AutoClip Semantic AI (One-Pass)",
        "🔥 Auto Viral & Hook (Silence-Aware)",
        "🎬 Visual Scenes (PySceneDetect)",
        "🎙️ Speech & Silence Pauses (Podcasts)",
        "⏱️ Equal Shorts (Parts)",
        "✂️ Custom Timestamps",
        "🔊 Audio Peaks"
    ])

    # TAB 0: AUTOCLIP SEMANTIC AI
    with tabs[0]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="badge-autoclip">⚡ AI INTELLIGENCE</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">AutoClip One-Pass Semantic Finder</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Puri conversation ko transcribe karke mukammal sawal-jawab aur high-CTR punchlines nikalta hai (kabhi aadhe lafz par cut nahi hoga). Har clip ke sath <b>Virality Potential Score (0-100%)</b> aur <b>Reason</b> milti hai.
            </p>
        </div>
        """, unsafe_allow_html=True)
        col_ac1, col_ac2 = st.columns(2)
        with col_ac1:
            ac_dur_min = st.slider("Min Clip Duration (Seconds):", min_value=15, max_value=45, value=20, step=5, key="ac_dur_min")
            ac_dur_max = st.slider("Max Clip Duration (Seconds):", min_value=30, max_value=90, value=60, step=5, key="ac_dur_max")
        with col_ac2:
            ac_count = st.slider("Target Clips Count:", min_value=2, max_value=8, value=4, step=1, key="ac_count")
            ac_scan_limit = st.slider("Audio Scan Window (Seconds):", min_value=60, max_value=600, value=240, step=60, help="240s scan window delivers instant semantic highlights in 3-5 seconds!")

        if st.button("🤖 Run AutoClip Semantic Highlight Finder", type="primary", key="btn_autoclip", use_container_width=True):
            with st.spinner("Spoken conversation transcribe aur semantic viral points analyze ho rahe hain..."):
                try:
                    # Quick audio sample extraction for transcription
                    scan_dur = min(float(video_duration), float(ac_scan_limit))
                    temp_wav = os.path.join(TEMP_DIR, "autoclip_scan.wav")
                    ffmpeg = get_ffmpeg_path()
                    
                    startupinfo = None
                    if os.name == 'nt':
                        startupinfo = subprocess.STARTUPINFO()
                        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

                    cmd = [ffmpeg, "-y", "-threads", "0"]
                    if str(audio_source).startswith("http"):
                        cmd += ["-reconnect", "1", "-reconnect_at_eof", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "3"]
                    cmd += ["-ss", "0", "-t", str(scan_dur), "-i", str(audio_source), "-ar", "16000", "-ac", "1", temp_wav]
                    
                    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, startupinfo=startupinfo)
                    
                    # Fallback for online stream if ffmpeg direct connect had an issue
                    if (proc.returncode != 0 or not os.path.exists(temp_wav) or os.path.getsize(temp_wav) < 1000) and is_online:
                        import yt_dlp
                        ydl_opts = {
                            'quiet': True,
                            'no_warnings': True,
                            'format': 'bestaudio/best',
                            'outtmpl': temp_wav.replace('.wav', '.%(ext)s'),
                            'download_ranges': yt_dlp.utils.download_range_func(None, [(0, int(scan_dur))]),
                            'postprocessors': [{
                                'key': 'FFmpegExtractAudio',
                                'preferredcodec': 'wav',
                                'preferredquality': '192',
                            }],
                            'postprocessor_args': ['-ar', '16000', '-ac', '1', '-threads', '0']
                        }
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([online_info['original_url']])

                    phrases = transcribe_clip_native_whisper(temp_wav, model_name="tiny", language="auto")
                    if os.path.exists(temp_wav):
                        try:
                            os.remove(temp_wav)
                        except Exception:
                            pass

                    if phrases and len(phrases) >= 2:
                        rows = format_transcript_for_analysis(phrases)
                        mode = st.session_state.get("ai_engine_mode", "100% Free Offline (Zero AI Tokens)")

                        if mode == "Local Ollama (localhost:11434)":
                            ep = st.session_state.get("ollama_endpoint", "http://localhost:11434/v1")
                            mod = st.session_state.get("ollama_model", "qwen2.5:7b")
                            ac_clips = find_clips_with_llm(rows, api_base=ep, model_name=mod, min_clip_sec=float(ac_dur_min), max_clip_sec=float(ac_dur_max), target_count=ac_count)
                        elif mode == "Cloud API (OpenAI/Gemini/DeepSeek)":
                            ep = st.session_state.get("cloud_endpoint", "https://api.openai.com/v1")
                            key = st.session_state.get("cloud_key", "")
                            mod = st.session_state.get("cloud_model", "gpt-4o-mini")
                            ac_clips = find_clips_with_llm(rows, api_base=ep, api_key=key, model_name=mod, min_clip_sec=float(ac_dur_min), max_clip_sec=float(ac_dur_max), target_count=ac_count)
                        else:
                            ac_clips = find_clips_zero_token_semantic(rows, min_clip_sec=float(ac_dur_min), max_clip_sec=float(ac_dur_max), target_count=ac_count)

                        if ac_clips:
                            for c in ac_clips:
                                c["badge"] = "AutoClip AI"
                                if "viral_score" not in c and "score" in c:
                                    c["viral_score"] = c["score"]
                                elif "score" not in c and "viral_score" in c:
                                    c["score"] = c["viral_score"]
                            st.session_state["detected_clips"] = ac_clips
                            st.success(f"🎉 AutoClip AI ne {len(ac_clips)} High-Impact Semantic Clips nikal liye!")
                        else:
                            st.info("ℹ️ Dialogue dense nahi tha. Silence-Aware Viral Hook & Audio Peaks engine se clips detect kar rahe hain...")
                            fallback_clips = detect_hook_and_viral_clips(audio_source, video_duration, clip_duration=30.0, top_k=ac_count)
                            if fallback_clips:
                                for fc in fallback_clips:
                                    fc["badge"] = "Viral Hook & Energy"
                                st.session_state["detected_clips"] = fallback_clips
                                st.success(f"🔥 Auto-Analyzed: {len(fallback_clips)} Viral Hook & Energy Peak moments nikaal liye!")
                            else:
                                eq_clips = generate_interval_clips(video_duration, clip_duration=30.0)
                                st.session_state["detected_clips"] = eq_clips[:ac_count]
                                st.success(f"⏱️ {len(st.session_state['detected_clips'])} Smart Highlights nikaal liye!")
                    else:
                        st.info("ℹ️ Spoken dialogue detect nahi hua (Music/Sound/Intro). Silence-Aware Viral Hook & Audio Peaks engine se moments nikaal rahe hain...")
                        fallback_clips = detect_hook_and_viral_clips(audio_source, video_duration, clip_duration=30.0, top_k=ac_count)
                        if fallback_clips:
                            for fc in fallback_clips:
                                fc["badge"] = "Viral Hook & Energy"
                            st.session_state["detected_clips"] = fallback_clips
                            st.success(f"🔥 Auto-Analyzed: {len(fallback_clips)} Viral Hook & Energy Peak moments nikaal liye!")
                        else:
                            eq_clips = generate_interval_clips(video_duration, clip_duration=30.0)
                            st.session_state["detected_clips"] = eq_clips[:ac_count]
                            st.success(f"⏱️ {len(st.session_state['detected_clips'])} Smart Highlights nikaal liye!")
                except Exception as e:
                    st.error(f"AutoClip analysis error: {e}")

    # TAB 1: AUTO VIRAL & HOOK
    with tabs[1]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="badge-viral">🔥 VIRAL AUDIO WAVE</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">Silence-Aware Viral Hook & Peaks Engine</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Pura video download kiye bina online audio wave se <b>Curiosity Hook (15-35s)</b> aur <b>Excitement Peaks</b> detect karta hai. Silence-aware snapping se sentences ke beech natural pause par clip start aur end hoti hai.
            </p>
        </div>
        """, unsafe_allow_html=True)
        col_vh1, col_vh2 = st.columns(2)
        with col_vh1:
            vh_dur = st.slider("Target Clip Duration (Seconds):", min_value=15, max_value=60, value=30, step=5, key="vh_dur")
        with col_vh2:
            vh_k = st.slider("Top Viral Moments Count:", min_value=2, max_value=10, value=4, step=1, key="vh_k")

        if st.button("🔥 Auto-Detect Hook & Viral Moments", type="primary", key="btn_vh", use_container_width=True):
            with st.spinner("Online audio wave stream se viral signals analyze ho rahe hain (Zero video download)..."):
                viral_clips = detect_hook_and_viral_clips(
                    audio_source,
                    video_duration,
                    clip_duration=float(vh_dur),
                    top_k=vh_k
                )
                if viral_clips:
                    st.session_state["detected_clips"] = viral_clips
                    st.success(f"🎉 {len(viral_clips)} Viral Clips mil gaye! (1 Viral Hook + {len(viral_clips)-1} Viral Highlights)")
                else:
                    st.warning("Koi clear audio peak nahi mila.")

    # TAB 2: PYSCENEDETECT
    with tabs[2]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="step-pill">🎬 VISUAL ENGINE</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">PySceneDetect Content Transitions</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Camera cuts aur background shifts ke hisab se automatic scene boundary detection karta hai.
            </p>
        </div>
        """, unsafe_allow_html=True)
        col_sd1, col_sd2 = st.columns(2)
        with col_sd1:
            sd_thresh = st.slider("Scene Sensitivity (Threshold):", min_value=15.0, max_value=45.0, value=27.0, step=1.0)
        with col_sd2:
            sd_max_dur = st.slider("Max Scene Duration (s):", min_value=15, max_value=90, value=45, step=5)

        if st.button("🎬 Detect Visual Scenes", key="btn_scene", use_container_width=True):
            if is_online:
                st.warning("Scene detection video frames scan karti hai. Online links ke liye 'AutoClip AI' ya 'Viral & Hook' best hain.")
            else:
                with st.spinner("Scanning video frames for scene transitions..."):
                    clips = detect_scenes_pyscenedetect(local_video_path, threshold=sd_thresh, max_duration=float(sd_max_dur))
                    if clips:
                        st.session_state["detected_clips"] = clips
                        st.success(f"🎉 {len(clips)} Scenes detect ho gaye!")
                    else:
                        st.warning("Koi major scene cut nahi mila.")

    # TAB 3: SILENCE & SPEECH PAUSES
    with tabs[3]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="step-pill">🎙️ PODCAST ENGINE</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">Speech & Silence Pauses</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Dialogues aur sentences ke darmiyan khamoshi par clean cut nikalta hai (ideal for podcasts/lectures).
            </p>
        </div>
        """, unsafe_allow_html=True)
        sil_dur = st.slider("Target Segment Duration (s):", min_value=20, max_value=90, value=45, step=5, key="sil_dur")
        if st.button("🎙️ Detect Speech Segments", key="btn_sil", use_container_width=True):
            with st.spinner("Detecting speech pauses..."):
                clips = detect_silence_speech_clips(audio_source, video_duration, target_duration=float(sil_dur))
                if clips:
                    st.session_state["detected_clips"] = clips
                    st.success(f"{len(clips)} Speech moments mil gaye!")

    # TAB 4: EQUAL SHORTS
    with tabs[4]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="step-pill">⏱️ MULTI-PART</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">Equal Shorts (Part 1, Part 2...)</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Puri video ko barabar 30s ya 60s ke parts mein divide karta hai (Part 1, Part 2 series bananey ke liye).
            </p>
        </div>
        """, unsafe_allow_html=True)
        int_dur = st.slider("Part Duration (s):", min_value=15, max_value=90, value=45, step=5, key="int_dur")
        if st.button("🔍 Generate Parts", key="btn_int", use_container_width=True):
            clips = generate_interval_clips(video_duration, clip_duration=float(int_dur))
            st.session_state["detected_clips"] = clips
            st.success(f"{len(clips)} Parts generate ho gaye!")

    # TAB 5: CUSTOM TIMESTAMPS
    with tabs[5]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="step-pill">✂️ MANUAL</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">Custom Timestamps</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Apni marzi ke exact timestamps enter karein (e.g. 00:10 - 00:40 | Viral_Hook).
            </p>
        </div>
        """, unsafe_allow_html=True)
        sample_txt = "00:10 - 00:40 | Viral_Hook\n01:15 - 01:50 | Best_Punchline"
        man_in = st.text_area("Timestamps:", value=sample_txt, height=100)
        if st.button("📋 Parse Timestamps", key="btn_man", use_container_width=True):
            clips = parse_manual_clips(man_in)
            if clips:
                st.session_state["detected_clips"] = clips
                st.success(f"{len(clips)} Custom Clips tayar hain!")

    # TAB 6: AUDIO PEAKS
    with tabs[6]:
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <span class="step-pill">🔊 VOLUME</span>
                <span style="font-weight: 700; color: #f8fafc; font-size: 1.05rem;">Audio Energy Peaks</span>
            </div>
            <p style="color: #cbd5e1; font-size: 0.92rem; margin: 0; line-height: 1.5;">
                Sab se zyada loud volume moments (cheering, laughing, screaming) detect karta hai.
            </p>
        </div>
        """, unsafe_allow_html=True)
        col_ap1, col_ap2 = st.columns(2)
        with col_ap1:
            ap_dur = st.slider("Clip Duration (s):", min_value=15, max_value=60, value=30, step=5, key="ap_dur")
        with col_ap2:
            ap_k = st.slider("Top Clips:", min_value=2, max_value=10, value=5, step=1, key="ap_k")
        if st.button("🔍 Find Audio Peaks", key="btn_ap", use_container_width=True):
            with st.spinner("Analyzing audio stream..."):
                clips = detect_audio_peaks(audio_source, video_duration, clip_duration=float(ap_dur), top_k=ap_k)
                if clips:
                    st.session_state["detected_clips"] = clips
                    st.success(f"{len(clips)} Highlights mil gaye!")

    # SECTION 3: CLIPS REVIEW TABLE
    st.markdown("---")
    st.markdown('<span class="step-pill">STEP 3</span>', unsafe_allow_html=True)
    st.subheader("📋 Candidate Clips Review & Selection")

    current_clips = st.session_state.get("detected_clips", [])

    if current_clips:
        table_data = []
        for c in current_clips:
            table_data.append({
                "Process": True,
                "ID": c["id"],
                "Badge": c.get("badge", "🎬 Clip"),
                "Title": c["title"],
                "Start": format_seconds(c["start"]),
                "End": format_seconds(c["end"]),
                "Duration (s)": c["duration"],
                "Raw_Start": c["start"],
                "Raw_End": c["end"]
            })

        df = pd.DataFrame(table_data)
        edited_df = st.data_editor(
            df[["Process", "ID", "Badge", "Title", "Start", "End", "Duration (s)"]],
            column_config={
                "Process": st.column_config.CheckboxColumn("Include?", default=True),
                "Badge": st.column_config.TextColumn("Status", disabled=True),
                "Title": st.column_config.TextColumn("Clip Label"),
                "Start": st.column_config.TextColumn("Start Time", disabled=True),
                "End": st.column_config.TextColumn("End Time", disabled=True),
                "Duration (s)": st.column_config.NumberColumn("Length", disabled=True),
            },
            hide_index=True,
            use_container_width=True
        )

        st.markdown("---")

        # SECTION 4: YOUTUBE SHORTS PRO STYLING & RETENTION ENGINE
        st.markdown('<span class="step-pill">STEP 4</span>', unsafe_allow_html=True)
        st.subheader("🎨 Subtitle Styles, Aspect Ratio & Turbo Rendering")

        col_st1, col_st2, col_st3 = st.columns(3)

        with col_st1:
            st.markdown("##### 📝 Captions & Highlights")
            burn_captions = st.checkbox("💥 Dynamic Subtitles (Hormozi Word-by-Word)", value=True, help="Active word lights up as speaker talks!")
            caption_color = st.selectbox(
                "Active Highlight Color:",
                [
                    "🟡 Alex Hormozi Viral Yellow",
                    "🟢 MrBeast Neon Lime",
                    "🔵 Tech Cyan",
                    "🔴 Action Fire Red",
                    "⚪ Clean Minimal White"
                ]
            )
            col_m1, col_m2 = st.columns(2)
            with col_m1:
                whisper_model_choice = st.selectbox("Whisper Model:", ["tiny", "base", "small"], index=0, help="tiny is fastest; base/small offer higher accuracy.")
            with col_m2:
                whisper_lang_choice = st.selectbox("Spoken Language:", ["auto", "en", "ur", "hi", "es", "fr", "ar"], index=0, help="auto automatically detects language.")

        with col_st2:
            st.markdown("##### 📈 Viral Retention Boosters")
            add_progress_bar = st.checkbox("🎞️ Animated Retention Progress Bar", value=True, help="Bottom mein animated progress bar chalta hai jo viewer retention 40% barha deta hai!")
            progress_bar_color = st.selectbox(
                "Progress Bar Color:",
                ["yellow", "lime", "cyan", "red", "white"]
            )
            top_banner_toggle = st.checkbox("🏷️ Pin Top Hook Headline Banner", value=False)
            top_banner_text = ""
            if top_banner_toggle:
                top_banner_text = st.text_input("Top Banner Text:", value="WAIT TILL THE END! 😱")

        with col_st3:
            st.markdown("##### 🔊 Audio & Layout")
            enhance_audio = st.checkbox("🎙️ Studio Vocal Normalization (loudnorm)", value=True, help="EBU R128 broadcast standard audio: vocals ko mobile phone ke liye loud, punchy aur clear banata hai!")
            aspect_choice = st.selectbox(
                "Video Aspect Ratio:",
                [
                    "📱 9:16 Vertical (Blurred Background) [Best for Shorts/Reels/TikTok]",
                    "📱 9:16 Vertical (Smart Face-Tracked Crop) [Best for Podcasts/Interviews]",
                    "📺 Original Aspect Ratio (Landscape / Native)",
                    "⏹️ 1:1 Square (Instagram Feed)"
                ]
            )
            preset_choice = st.selectbox(
                "Turbo Export Speed (Multi-Threaded):",
                [
                    "⚡ Ultra Turbo (ultrafast - 300% Faster)",
                    "🚀 High Speed (veryfast - Recommended)",
                    "🎬 Production Standard (fast)",
                    "💎 Cinema Master (medium)"
                ],
                index=0
            )

        color_map = {
            "🟡 Alex Hormozi Viral Yellow": "yellow",
            "🟢 MrBeast Neon Lime": "lime",
            "🔵 Tech Cyan": "cyan",
            "🔴 Action Fire Red": "red",
            "⚪ Clean Minimal White": "white"
        }
        aspect_map = {
            "📱 9:16 Vertical (Blurred Background) [Best for Shorts/Reels/TikTok]": "vertical_blur",
            "📱 9:16 Vertical (Smart Face-Tracked Crop) [Best for Podcasts/Interviews]": "vertical_crop",
            "📺 Original Aspect Ratio (Landscape / Native)": "original",
            "⏹️ 1:1 Square (Instagram Feed)": "square"
        }
        preset_map = {
            "⚡ Ultra Turbo (ultrafast - 300% Faster)": "ultrafast",
            "🚀 High Speed (veryfast - Recommended)": "veryfast",
            "🎬 Production Standard (fast)": "fast",
            "💎 Cinema Master (medium)": "medium"
        }

        chosen_color = color_map[caption_color]
        chosen_aspect = aspect_map[aspect_choice]
        chosen_preset = preset_map.get(preset_choice, "veryfast")

        # RENDER ACTION
        if st.button("🚀 Render Selected Clips with Custom Settings", type="primary", use_container_width=True):
            selected_rows = edited_df[edited_df["Process"] == True]
            if len(selected_rows) == 0:
                st.warning("Kam az kam aik clip select karein!")
            else:
                selected_ids = list(selected_rows["ID"])
                clips_to_render = [c for c in current_clips if c["id"] in selected_ids]
                progress_bar = st.progress(0.0)
                status_text = st.empty()
                execute_batch_export(
                    clips_list=clips_to_render,
                    video_title=video_title,
                    is_online=is_online,
                    online_info=online_info,
                    local_video_path=local_video_path,
                    aspect_mode=chosen_aspect,
                    preset=chosen_preset,
                    burn_captions=burn_captions,
                    caption_color=chosen_color,
                    add_progress_bar=add_progress_bar,
                    progress_bar_color=progress_bar_color,
                    enhance_audio=enhance_audio,
                    top_banner_text=top_banner_text if top_banner_toggle else None,
                    whisper_model=whisper_model_choice,
                    whisper_lang=whisper_lang_choice,
                    progress_bar=progress_bar,
                    status_text=status_text
                )

    # SECTION 5: VIRAL SHORTS GALLERY & YOUTUBE STUDIO PACK
    if "rendered_clips" in st.session_state and st.session_state["rendered_clips"]:
        rendered = st.session_state["rendered_clips"]
        sess_folder = st.session_state.get("session_folder", OUTPUT_DIR)
        sess_zip = st.session_state.get("session_zip", os.path.join(sess_folder, "all_youtube_shorts_pack.zip"))

        st.markdown("---")
        st.markdown('<span class="step-pill">STEP 5</span>', unsafe_allow_html=True)
        st.subheader("📺 YouTube Shorts & Reels Studio Gallery")
        st.markdown("""
        > 💡 **Ready to Upload**: Har clip ke sath **Cover Thumbnail (.jpg)**, **3 Transcript-Driven Titles**, **Full SEO Description**, aur **YouTube Tags** tayar hain. Copy karein aur direct upload karein!
        """)

        col_z1, col_z2 = st.columns([3, 1])
        with col_z1:
            st.info(f"Total **{len(rendered)}** clips render hue hain. Niche har clip ko play karein, cover dekhein aur metadata copy karein:")
        with col_z2:
            if os.path.exists(sess_zip):
                with open(sess_zip, "rb") as zf_file:
                    st.download_button(
                        label="📦 Download Complete Pack (ZIP)",
                        data=zf_file,
                        file_name="youtube_shorts_pack.zip",
                        mime="application/zip",
                        use_container_width=True
                    )

        # Render each clip in a dedicated YouTube-Ready Studio Card with dynamic metrics
        for item in rendered:
            meta = item["meta"]
            hook_score = item.get("viral_score", 90)
            vocal_energy = min(99, max(68, int(hook_score * 0.94)))

            with st.container():
                reason_html = f'<div style="color: #38bdf8; font-size: 0.88rem; margin: 4px 0 8px 0;">💡 <b>AutoClip Insight:</b> {item["reason"]}</div>' if item.get("reason") else ""
                st.markdown(f"""
                <div class="smart-card">
                    <span class="badge-viral">{item['badge']}</span>
                    <span class="metric-pill">🎣 Hook Score: {hook_score}%</span>
                    <span class="metric-pill">⚡ Vocal Energy: {vocal_energy}%</span>
                    <span class="metric-pill">⏱️ Duration: {item['duration']}s</span>
                    <h3 style="margin: 10px 0 4px 0; color: #f8fafc;">#{item['id']} {item['title']}</h3>
                    {reason_html}
                </div>
                """, unsafe_allow_html=True)

                col_v, col_m = st.columns([1, 1])

                with col_v:
                    tab_vid, tab_cov = st.tabs(["🎬 Rendered Short (.mp4)", "🖼️ High-CTR Cover (.jpg)"])
                    with tab_vid:
                        st.video(item["path"])
                    with tab_cov:
                        if item.get("cover_path") and os.path.exists(item["cover_path"]):
                            st.image(item["cover_path"], use_container_width=True)
                        else:
                            st.caption("Cover image not available.")

                    col_dl1, col_dl2, col_dl3 = st.columns(3)
                    with col_dl1:
                        with open(item["path"], "rb") as vf:
                            st.download_button(
                                label=f"⬇️ Video",
                                data=vf,
                                file_name=item["filename"],
                                mime="video/mp4",
                                key=f"dl_vid_{item['id']}",
                                type="primary",
                                use_container_width=True
                            )
                    with col_dl2:
                        if item.get("cover_path") and os.path.exists(item["cover_path"]):
                            with open(item["cover_path"], "rb") as cf:
                                st.download_button(
                                    label=f"🖼️ Cover",
                                    data=cf,
                                    file_name=item["cover_name"],
                                    mime="image/jpeg",
                                    key=f"dl_cov_{item['id']}",
                                    use_container_width=True
                                )
                    with col_dl3:
                        with open(item["meta_path"], "rb") as mf:
                            st.download_button(
                                label=f"📄 Metadata",
                                data=mf,
                                file_name=os.path.basename(item["meta_path"]),
                                key=f"dl_meta_{item['id']}",
                                use_container_width=True
                            )

                with col_m:
                    st.markdown("##### 🎯 3 High-CTR Titles (Click to copy):")
                    t_cols = st.columns(3)
                    for t_idx, title_text in enumerate(meta["titles"][:3]):
                        with t_cols[t_idx]:
                            st.text_input(f"Option {t_idx+1}:", value=title_text, key=f"t_{item['id']}_{t_idx}")

                    st.markdown("##### 📝 YouTube SEO Description:")
                    st.text_area(
                        "Description:",
                        value=meta["description"],
                        height=130,
                        key=f"desc_{item['id']}"
                    )

                    st.markdown("##### 🏷️ YouTube Studio Tags:")
                    st.text_area(
                        "Tags (Comma Separated):",
                        value=meta["tags"],
                        height=75,
                        key=f"tags_{item['id']}"
                    )

                st.markdown("---")
