import re

STOPWORDS = {
    "the", "and", "is", "in", "it", "to", "of", "you", "that", "he", "was", "for", "on", "are", "with",
    "as", "i", "his", "they", "be", "at", "one", "have", "this", "from", "or", "had", "by", "not", "word",
    "but", "what", "some", "we", "can", "out", "other", "were", "all", "there", "when", "up", "use", "your",
    "how", "said", "an", "each", "she", "which", "do", "their", "time", "if", "will", "way", "about", "many",
    "then", "them", "write", "would", "like", "so", "these", "her", "long", "make", "thing", "see", "him",
    "two", "has", "look", "more", "day", "could", "go", "come", "did", "number", "sound", "no", "most", "people",
    "my", "over", "know", "water", "than", "call", "first", "who", "may", "down", "side", "been", "now", "find"
}

def extract_transcript_insights(phrases):
    """
    Extracts the opening sentence/question, top punchy quote, and keyword tags
    directly from the spoken Whisper transcription.
    """
    if not phrases:
        return "", "", []

    all_text = " ".join([p.get("text", "") for p in phrases]).strip()
    if not all_text:
        return "", "", []

    # 1. Opening hook sentence
    sentences = re.split(r'[.!?]+', all_text)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 8]

    opening_sentence = ""
    if sentences:
        opening_sentence = sentences[0]
        # Keep title length punchy
        if len(opening_sentence) > 65:
            words = opening_sentence.split()[:8]
            opening_sentence = " ".join(words)

    # 2. Punchy quote
    punchy_quote = ""
    for s in sentences:
        if any(w in s.lower() for w in ["never", "always", "insane", "crazy", "truth", "secret", "why", "how", "what", "actually"]):
            punchy_quote = s[:60]
            break
    if not punchy_quote and sentences:
        punchy_quote = sentences[min(1, len(sentences) - 1)][:60]

    # 3. Dynamic keywords extracted from spoken transcript
    words = re.findall(r'\b[a-zA-Z]{3,15}\b', all_text.lower())
    freq = {}
    for w in words:
        if w not in STOPWORDS:
            freq[w] = freq.get(w, 0) + 1

    sorted_kw = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    keywords = [k for k, v in sorted_kw[:8]]

    return opening_sentence, punchy_quote, keywords

def generate_youtube_metadata(clip_info, video_title="Video", phrases=None):
    """
    Generates YouTube Shorts-ready metadata using real transcript insights:
    - 3 Catchy, High-CTR Titles (Driven by actual spoken quotes)
    - Full SEO Description with Spoken Quotes, CTA and Hashtags
    - Comma-separated YouTube Studio Tags (Derived from spoken words)
    """
    clean_topic = re.sub(r'[^\w\s]', '', video_title).strip()
    topic_words = [w for w in clean_topic.split() if len(w) > 3][:4]
    topic_phrase = " ".join(topic_words).title() if topic_words else "This Moment"
    topic_tag = topic_phrase.replace(' ', '')

    clip_id = clip_info.get("id", 1)
    badge = clip_info.get("badge", "Viral")
    clip_type = clip_info.get("type", "viral_moment")
    score = clip_info.get("viral_score", 90)

    # Extract real quotes & keywords from transcription
    opening_hook, punchy_quote, spoken_keywords = extract_transcript_insights(phrases)

    # 1. GENERATE 3 VIRAL TITLES
    if opening_hook:
        title_options = [
            f'"{opening_hook.capitalize()}" 😱 #{topic_tag}',
            f'Wait For It: "{punchy_quote or opening_hook}" 🔥 #Shorts',
            f'The Real Truth About {topic_phrase}... 🤯 #Viral'
        ]
    elif clip_type == "hook":
        title_options = [
            f"You Need To Hear This! 😱 #{topic_tag}",
            f"The Real Truth About {topic_phrase}... 🤯 #Shorts",
            f"Wait For The Plot Twist! 🔥 #Viral"
        ]
    elif score >= 90:
        title_options = [
            f"This ONE Thing Changes Everything! 🔥 #{topic_tag}",
            f"Nobody Expected This To Happen... 😱 #Shorts",
            f"Watch What Happens Next! 🤯 #{topic_tag}"
        ]
    else:
        title_options = [
            f"Best Moment From {topic_phrase}! ✨ #Shorts",
            f"Did You Notice This Detail? 🤔 #Trending",
            f"Save This For Later! 💡 #{topic_tag}"
        ]

    chosen_title = title_options[0]

    # 2. GENERATE SEO DESCRIPTION
    hashtags = [
        "#Shorts",
        "#YouTubeShorts",
        "#Viral",
        "#Trending",
        "#FYP",
        f"#{topic_tag}",
        "#ViralShorts",
        "#Reels",
        "#TikTok"
    ]
    hashtags_str = " ".join(hashtags)

    quote_section = f'\n🎙️ Spoken Highlight: "{opening_hook}"\n' if opening_hook else ""

    description = f"""🔥 {chosen_title}
{quote_section}
📌 Watch till the end and let us know your thoughts in the comments!
Don't forget to Like 👍 and Subscribe 🔔 for more daily viral clips!

⏱️ Clip Duration: {clip_info.get('duration', 30)}s | From: {video_title}

{hashtags_str}
"""

    # 3. GENERATE HIGH-RANKING YOUTUBE TAGS (Transcript + Topic)
    base_tags = [
        "shorts",
        "youtube shorts",
        "viral shorts",
        "trending",
        "fyp",
        topic_phrase.lower(),
        f"{topic_phrase.lower()} shorts",
        "best clips",
        "highlights",
        "viral video 2026",
        "podcast clips",
        "tiktok viral",
        "reels"
    ]

    # Prepend real spoken keywords from the transcript
    all_tags = []
    seen = set()
    for kw in spoken_keywords + base_tags:
        kw_clean = kw.strip().lower()
        if kw_clean and kw_clean not in seen:
            seen.add(kw_clean)
            all_tags.append(kw_clean)

    tags_str = ", ".join(all_tags[:20])

    return {
        "titles": title_options,
        "recommended_title": chosen_title,
        "description": description.strip(),
        "tags": tags_str,
        "hashtags": hashtags_str
    }

def save_metadata_file(output_txt_path, metadata, clip_info):
    """Saves metadata to a clean text file alongside the clip."""
    content = f"""============================================================
🎬 YOUTUBE SHORTS CONTENT PACK — CLIP #{clip_info.get('id', 1)}
============================================================

🎯 VIRAL TITLES (Choose the one you like best):
1. {metadata['titles'][0]}
2. {metadata['titles'][1]}
3. {metadata['titles'][2]}

📝 SEO DESCRIPTION:
------------------------------------------------------------
{metadata['description']}

🏷️ YOUTUBE STUDIO TAGS (Copy & Paste directly):
------------------------------------------------------------
{metadata['tags']}

#️⃣ VIRAL HASHTAGS:
------------------------------------------------------------
{metadata['hashtags']}
============================================================
"""
    with open(output_txt_path, "w", encoding="utf-8") as f:
        f.write(content)
