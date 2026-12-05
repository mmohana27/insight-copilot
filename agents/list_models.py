"""List the Gemini text models your API key can call."""
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

SKIP = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "native", "veo", "lyria")

client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
names = []
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    name = m.name.replace("models/", "")
    if "generateContent" in actions and "gemini" in name and not any(s in name for s in SKIP):
        names.append(name)

print("Gemini text models available to your key:\n")
for n in sorted(names):
    print("  ", n)