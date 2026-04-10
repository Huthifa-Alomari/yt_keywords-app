from flask import Flask, render_template, request

from core import extract_video_id, fetch_english_transcript, build_table

app = Flask(__name__)


@app.get("/")
def index():
    return render_template(
        "index.html", error=None, info=None, url="", top_n=50, transcript_text=""
    )


@app.post("/generate")
def generate():
    try:
        url = (request.form.get("url") or "").strip()
        top_n_raw = (request.form.get("top_n") or "50").strip()
        transcript_text = (request.form.get("transcript_text") or "").strip()

        try:
            top_n = int(top_n_raw)
        except ValueError:
            top_n = 50
        top_n = max(10, min(top_n, 500))

        if transcript_text:
            table = build_table(transcript_text, top_n=top_n)
            return render_template(
                "results.html", video_id="(manual)", top_n=top_n, table=table
            )

        video_id = extract_video_id(url)
        if not video_id:
            return render_template(
                "index.html",
                error="الرابط غير صحيح. حط رابط يوتيوب صحيح أو حط Video ID.",
                info=None,
                url=url,
                top_n=top_n,
                transcript_text="",
            )

        try:
            transcript = fetch_english_transcript(video_id)
            if not transcript:
                raise RuntimeError("Empty transcript")
        except Exception:
            return render_template(
                "index.html",
                error="فشل جلب الترجمة تلقائيًا (هذا طبيعي أحيانًا). الحل: افتح الفيديو → Show transcript → Copy → Paste هنا.",
                info=f"Video ID: {video_id}",
                url=url,
                top_n=top_n,
                transcript_text="",
            )

        table = build_table(transcript, top_n=top_n)
        return render_template(
            "results.html", video_id=video_id, top_n=top_n, table=table
        )

    except Exception as e:
        return (
            render_template(
                "index.html",
                error=f"صار خطأ داخلي: {str(e)}",
                info=None,
                url=request.form.get("url", ""),
                top_n=request.form.get("top_n", 50),
                transcript_text=request.form.get("transcript_text", ""),
            ),
            500,
        )


if __name__ == "__main__":
    app.run(debug=True)
