
import subprocess
from pathlib import Path


import re
from collections import Counter
from urllib.parse import urlparse, parse_qs

from deep_translator import GoogleTranslator
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    CouldNotRetrieveTranscript,
)

# Stopwords عامة
STOPWORDS = {
    "a","about","above","after","again","against","all","am","an","and","any","are","as","at",
    "be","because","been","before","being","below","between","both","but","by",
    "can","could",
    "did","do","does","doing","down","during",
    "each",
    "few","for","from","further",
    "had","has","have","having","he","her","here","hers","herself","him","himself","his","how",
    "i","if","in","into","is","it","its","itself",
    "just",
    "me","more","most","my","myself",
    "no","nor","not","now",
    "of","off","on","once","only","or","other","our","ours","ourselves","out","over","own",
    "same","she","should","so","some","such",
    "than","that","the","their","theirs","them","themselves","then","there","these","they",
    "this","those","through","to","too",
    "under","until","up",
    "very",
    "was","we","were","what","when","where","which","while","who","whom","why","with","would",
    "you","your","yours","yourself","yourselves",
}

# ضمائر + fillers (كلام حشو) + كلمات عامة مزعجة في الكلام المحكي
EXTRA_STOPWORDS = {
    "im", "ive", "id", "ill", "dont", "cant", "wont", "isnt", "arent", "wasnt", "werent",
    "me", "my", "mine", "your", "yours", "our", "ours", "their", "theirs", "them", "they", "we", "you",
    "really", "actually", "basically", "literally",
    "kind", "sort", "right", "okay", "ok", "yeah", "yes", "no",
    "uh", "um", "hmm",
    # لو بدك تخفف أفعال عامة كثير بتطلع
    "going", "got", "get",
}

def extract_video_id(url: str) -> str | None:
    if not url:
        return None

    url = url.strip()

    # لو المستخدم حط ID مباشر (11 حرف غالبًا)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url

    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower()

        # youtu.be/VIDEO_ID
        if "youtu.be" in host:
            vid = parsed.path.strip("/").split("/")[0]
            return vid if vid else None

        # youtube.com/...
        if "youtube.com" in host:
            # /watch?v=
            if parsed.path == "/watch":
                q = parse_qs(parsed.query)
                vid = q.get("v", [None])[0]
                return vid

            # /shorts/VIDEO_ID
            m = re.match(r"^/shorts/([A-Za-z0-9_-]{11})", parsed.path)
            if m:
                return m.group(1)

            # /embed/VIDEO_ID
            m = re.match(r"^/embed/([A-Za-z0-9_-]{11})", parsed.path)
            if m:
                return m.group(1)

    except Exception:
        return None

    return None


def fetch_english_transcript(video_id: str) -> str:
    try:
        transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)

        # 1) English manual
        try:
            t = transcript_list.find_manually_created_transcript(["en"])
            data = t.fetch()
            return " ".join(item.get("text", "") for item in data).strip()
        except Exception:
            pass

        # 2) English generated
        try:
            t = transcript_list.find_generated_transcript(["en"])
            data = t.fetch()
            return " ".join(item.get("text", "") for item in data).strip()
        except Exception:
            pass

        # 3) fallback
        data = YouTubeTranscriptApi.get_transcript(video_id, languages=["en"])
        return " ".join(item.get("text", "") for item in data).strip()

    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable, CouldNotRetrieveTranscript) as e:
        raise RuntimeError(f"Transcript fetch failed: {type(e).__name__}") from e
    except Exception as e:
        raise RuntimeError("Transcript fetch failed: UnknownError") from e


def clean_text(text: str) -> str:
    if not text:
        return ""

    # شيل [Music] وما شابه
    text = re.sub(r"\[(.*?)\]", " ", text)

    # شيل الروابط
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)

    # lowercase
    text = text.lower()

    # (مهم) شيل apostrophe عشان i'm تصير im
    text = text.replace("'", "")

    # بدّل أي شيء غير حرف/رقم لمسافة
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    # وحّد المسافات
    text = re.sub(r"\s+", " ", text).strip()

    return text




ENGINE_PATH = Path("cpp_engine") / "engine.exe"

def extract_keywords_cpp(text: str, top_n: int = 50) -> list[tuple[str, int]]:
    """
    يستخدم محرك C++ لو موجود. يرجع [(word, freq), ...] مرتبة.
    """
    if not ENGINE_PATH.exists():
        raise RuntimeError("C++ engine not found. Build cpp_engine/engine.exe first.")

    # لاحظ: نرسل النص الخام للمحرك، هو نفسه يطلع كلمات 4+
    p = subprocess.Popen(
        [str(ENGINE_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="ignore"
    )
    out, err = p.communicate(text)

    if p.returncode != 0:
        raise RuntimeError(f"C++ engine failed: {err}")

    pairs = []
    for line in out.splitlines():
        if not line.strip():
            continue
        try:
            word, freq = line.split("\t")
            pairs.append((word, int(freq)))
        except ValueError:
            continue

    # رتب تنازليًا حسب التكرار
    pairs.sort(key=lambda x: x[1], reverse=True)
    return pairs[: max(1, int(top_n))]






def extract_keywords(text: str, top_n: int = 50) -> list[tuple[str, int]]:
    cleaned = clean_text(text)
    if not cleaned:
        return []

    tokens = cleaned.split()

    filtered: list[str] = []
    for w in tokens:
        # خلي الكلمة من 4 أحرف أو أكثر
        if len(w) < 4:
            continue

        if w in STOPWORDS or w in EXTRA_STOPWORDS:
            continue

        if w.isdigit():
            continue

        filtered.append(w)

    counter = Counter(filtered)

    # (اختياري) شيل الكلمات اللي تكرارها ضعيف لتقليل الزحمة والوقت
    MIN_FREQ = 2  # غيّرها لـ 1 إذا بدك كلشي
    counter = Counter({k: v for k, v in counter.items() if v >= MIN_FREQ})

    return counter.most_common(max(1, int(top_n)))


def translate_words_to_ar(words: list[str]) -> dict[str, str]:
    translator = GoogleTranslator(source="en", target="ar")
    cache: dict[str, str] = {}
    out: dict[str, str] = {}

    for w in words:
        if w in cache:
            out[w] = cache[w]
            continue
        try:
            ar = translator.translate(w) or ""
        except Exception:
            ar = ""
        cache[w] = ar
        out[w] = ar

    return out


def build_table(text: str, top_n: int) -> list[dict]:
    pairs = extract_keywords_cpp(text, top_n=top_n)
    print("ENGINE: C++")   # ← هون بالضبط

    en_words = [w for (w, _) in pairs]
    translations = translate_words_to_ar(en_words)

    table: list[dict] = []
    for w, freq in pairs:
        table.append({"en": w, "ar": translations.get(w, ""), "freq": freq})

    return table

