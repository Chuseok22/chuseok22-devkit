#!/usr/bin/env python3
"""소재 폴더를 훑어 번호를 붙인 미리보기와 목록을 만든다. 원본은 건드리지 않는다.

사용: uv run --no-project --with pillow python scan.py 소재폴더 결과폴더"""
import argparse
import io
import json
import os
import shutil
import subprocess
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont, ImageOps

from common import fail, load_concept, run
from render import VIDEO, find_font

PHOTO = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif")
HDR = {"arib-std-b67": "HDR", "smpte2084": "HDR"}


def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height,color_transfer:format=duration", "-of", "json", path]))
    stream = data["streams"][0] if data.get("streams") else {}
    return float(data.get("format", {}).get("duration", 0)), stream


def photo(path, source, folder):
    """아이폰 HEIC는 Pillow가 읽지 못해 JPEG로 바꿔 둔다."""
    if path.lower().endswith((".heic", ".heif")):
        if not shutil.which("sips"):
            return None, "HEIC는 이 컴퓨터에서 바꾸지 못했습니다. JPEG로 넣어 주세요"
        target = os.path.join(folder, "converted", os.path.relpath(path, source) + ".jpg")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if not os.path.exists(target):
            subprocess.run(["sips", "-s", "format", "jpeg", path, "--out", target], capture_output=True, check=True)
        return target, None
    return path, None


def look(path, source, folder):
    """(보여 줄 그림들, 설명)"""
    if path.lower().endswith(VIDEO):
        seconds, stream = probe(path)
        shots = []
        for i in range(4):
            at = seconds * (i + .5) / 4
            raw = run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=300:300:force_original_aspect_ratio=decrease",
                       "-c:v", "png", "-f", "image2pipe", "-"])
            if raw:
                shots.append((f"{at:.0f}초", Image.open(io.BytesIO(raw)).convert("RGB")))
        notes = [f"영상 {seconds:.1f}초", f"{stream.get('width')}x{stream.get('height')}"]
        if stream.get("color_transfer") in HDR:
            notes.append("HDR: 색이 뜨면 SDR로 바꿔 쓰기")
        dark = sum(sum(im.convert("L").resize((16, 16)).tobytes()) / 256 < 20 for _, im in shots)
        if dark:
            notes.append(f"어두운 장면 {dark}/{len(shots)}")
        return shots, ", ".join(notes), path
    usable, problem = photo(path, source, folder)
    if problem:
        return [], problem, path
    im = ImageOps.exif_transpose(Image.open(usable))
    size = im.size
    im.thumbnail((300, 300))
    return [("", im.convert("RGB"))], f"사진 {size[0]}x{size[1]}", usable


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source")
    p.add_argument("result")
    args = p.parse_args()
    files = []
    for root, folders, names in os.walk(args.source):
        folders.sort()
        files += [os.path.join(root, n) for n in sorted(names) if n.lower().endswith(PHOTO + VIDEO) and not n.startswith(".")]
    if not files:
        fail("사진이나 영상이 없습니다")
    os.makedirs(args.result, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        looks = list(pool.map(lambda f: look(f, args.source, args.result), files))
    found = find_font(load_concept("beat-recap")["style"]["sans"], required=False)
    font = ImageFont.truetype(found[0], 18, index=found[1]) if found else ImageFont.load_default(18)  # 번호만 읽히면 된다
    tiles, listing = [], []
    for number, (path, (shots, note, usable)) in enumerate(zip(files, looks)):
        name = unicodedata.normalize("NFC", os.path.relpath(path, args.source))
        listing.append({"no": number, "file": name, "note": note, **({"use": usable} if usable != path else {})})
        tiles += [(f"{number} {when} {name}", im) for when, im in shots]
    for page in range(0, len(tiles), 30):
        part = tiles[page:page + 30]
        sheet = Image.new("RGB", (310 * 6, 335 * ((len(part) + 5) // 6)))
        draw = ImageDraw.Draw(sheet)
        for i, (label, im) in enumerate(part):
            x, y = i % 6 * 310, i // 6 * 335
            while font.getlength(label) > 300:
                label = label[:-2]
            draw.text((x + 4, y + 4), label, font=font, fill=(255, 210, 20))
            sheet.paste(im, (x + (310 - im.width) // 2, y + 30))
        out = os.path.join(args.result, f"materials-{page // 30 + 1}.jpg")
        sheet.save(out, quality=85)
        print(out)
    out = os.path.join(args.result, "materials.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(listing, f, ensure_ascii=False, indent=1)
    print(out, f"{len(files)}개")


if __name__ == "__main__":
    main()
