"""Live check of your Gemini setup. Run on your own machine:  python -m scripts.check_gemini"""
from app import gemini
from app.config import settings

if not gemini.is_configured():
    raise SystemExit("GEMINI_API_KEY is not set in backend/.env")
print(f"Model: {settings.gemini_model}  (key loaded: yes, length {len(settings.gemini_api_key)})")
print("1) plain call  ->", gemini.generate("Reply with the single word: ready", "You are a test.")[:60])
print("2) JSON mode   ->", gemini.generate_json('Return {"ok": true}', "Return JSON only."))
hi = gemini.generate("Explain hemoglobin in one simple sentence.", "Answer in Hindi (हिन्दी) only.")
print("3) Hindi       ->", hi[:120])
print("All good.")
