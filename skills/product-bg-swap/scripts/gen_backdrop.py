"""Generate a custom sci-fi / optics-lab backdrop image via a Gemini-compatible image endpoint.

NO hardcoded API keys. Set env vars:
  BG_GEN_KEY   = API key (or OPENAI/Gemini-compatible key)
  BG_GEN_BASE  = base URL, default https://direct.linkai.pics/v1beta
  BG_GEN_MODEL = model name, default gemini-3.1-flash-image

Usage: python gen_backdrop.py --out bg_A_optics_lab.jpg --preset optics_lab
"""
import argparse
import base64
import io
import os
import requests
from PIL import Image

COMMON = (
    " Wide 16:9 cinematic shot, eye-level slightly elevated about 12 degrees looking at an EMPTY center workbench surface. "
    "Leave the central foreground/midground bench area completely EMPTY and clean for placing a product later (no objects in the center). "
    "IMPORTANT: the bench top surface must be a medium-tone cool slate blue-gray (not pure black, not white), smooth matte metal with "
    "subtle cyan LED edge strips, so a matte-black rackmount instrument placed on it will have a clear silhouette. "
    "A slightly brighter soft blue glow on the back wall directly behind the empty center area separates a dark product silhouette. "
    "Photorealistic, cinematic lighting, shallow depth of field bokeh in background, high detail. No text, no logos, no watermarks, no people, no hands."
)
PROMPTS = {
    "optics_lab": (
        "An advanced photonics research laboratory in deep navy and cyan tones, blurred optical tables, fiber patch panels with tiny "
        "blue and cyan indicator LEDs, glass laser modules and oscilloscopes softly out of focus on the sides and back shelves, "
        "cool blue LED strip accents, clean high-tech laboratory bench running horizontally across the lower third of the frame, "
        "subtle realistic reflection on the bench surface." + COMMON
    ),
    "holo_chamber": (
        "A futuristic sci-fi technology showcase chamber, dark brushed-metal walls with geometric hexagonal and linear cyan light panels, "
        "soft volumetric blue rim light beams from above, a sleek dark-slate metallic presentation platform across the lower third of the frame "
        "with a glowing cyan perimeter line and faint holographic grid on the floor below, glowing blue halo light on the rear wall behind the empty center." + COMMON
    ),
}


def generate(prompt, out_path, key=None, base=None, model=None, aspect="16:9", size="2K"):
    key = key or os.environ.get("BG_GEN_KEY")
    base = base or os.environ.get("BG_GEN_BASE", "https://direct.linkai.pics/v1beta")
    model = model or os.environ.get("BG_GEN_MODEL", "gemini-3.1-flash-image")
    if not key:
        raise RuntimeError("set BG_GEN_KEY env var (never commit API keys)")
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"imageSize": size, "aspectRatio": aspect}},
    }
    r = requests.post(f"{base}/models/{model}:generateContent", params={"key": key},
                      headers={"Content-Type": "application/json", "Connection": "close"}, json=payload, timeout=(30, 300))
    if not r.ok:
        raise RuntimeError(f"API {r.status_code}: {r.text[:300]}")
    for part in r.json().get("candidates", [{}])[0].get("content", {}).get("parts", []):
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            im = Image.open(io.BytesIO(base64.b64decode(inline["data"]))).convert("RGB")
            im.save(out_path, quality=93)
            print("saved", out_path, im.size)
            return
    raise RuntimeError("no image returned")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--preset", default="optics_lab", choices=list(PROMPTS.keys()))
    ap.add_argument("--prompt", default=None, help="custom prompt (COMMON constraints appended automatically)")
    args = ap.parse_args()
    generate((args.prompt + COMMON) if args.prompt else PROMPTS[args.preset], args.out)
