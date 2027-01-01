#!/usr/bin/env python3
"""프로젝트 파일(shorts.json)로 쇼츠를 만든다.

사용: uv run --no-project --with pillow python render.py 작업폴더 [--sheet]
만들 때마다 out/이름-v번호.mp4로 저장하고 이전 버전은 그대로 둔다.
--sheet는 영상 대신 모든 컷을 한 장에 모은 out/sheet-N.jpg를 만든다."""
import argparse
import io
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageFont, ImageOps

from common import fail, latest_version, load_concept, load_project, run

VIDEO = (".mp4", ".mov", ".m4v", ".webm")
FONT_DIRS = ["~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
             "~/.local/share/fonts", "~/.fonts", "/usr/share/fonts", "/usr/local/share/fonts", "C:/Windows/Fonts"]
BASE = (1080, 1920)  # 글자 크기와 위치는 이 크기를 기준으로 적고, 출력 크기에 맞춰 줄인다


def find_font(names, required=True):
    """앞에 적은 글꼴부터 찾는다. '파일#번호'는 묶음 글꼴(ttc)의 몇 번째인지를 뜻한다."""
    found = {}
    for folder in FONT_DIRS:
        for root, _, files in os.walk(os.path.expanduser(folder)):
            for f in files:
                found.setdefault(f.lower(), os.path.join(root, f))
    for name in names:
        file, _, index = name.partition("#")
        path = file if os.path.isabs(file) and os.path.exists(file) else found.get(file.lower())
        if path:
            return path, int(index or 0)
    if not required:
        return None
    fail(f"글꼴이 하나도 없습니다: {', '.join(names)}")


class Maker:
    def __init__(self, folder):
        self.folder = folder
        self.project = load_project(folder)
        self.concept = load_concept(self.project["concept"], folder)
        self.style = {**self.concept["style"], **self.project.get("style", {})}
        self.step = self.project["song"]["step"]
        self.fps = self.project.get("fps", 60)
        self.w, self.h = self.project.get("size", BASE)
        self.k = self.w / BASE[0]
        self.fonts = {kind: find_font(self.style[kind]) for kind in ("sans", "light", "serif")}
        self.plan = self.schedule()

    # ---- 구성 ----
    def frame(self, cell):
        return round(cell * self.step * self.fps)

    def schedule(self):
        """(시작 프레임, 끝 프레임, 항목) 목록. 칸 수가 컨셉과 다르면 바로 멈춘다."""
        cell = self.concept["opening_cells"]
        plan = [(0, self.frame(cell), {**self.project["opening"], "kind": "opening"})]
        for number, cycle in enumerate(self.project["cycles"], 1):
            for slot in self.concept["cycle"]:
                items = cycle.get(slot["slot"])
                if items is None:
                    fail(f"{number}번째 묶음에 {slot['slot']}이 없습니다")
                items = items if isinstance(items, list) else [{**items, "cells": slot["cells"]}]
                total = sum(i.get("cells", 1) for i in items)
                if total != slot["cells"]:
                    fail(f"{number}번째 묶음 {slot['slot']}은 {slot['cells']}칸이어야 하는데 {total}칸입니다")
                for item in items:
                    cells = item.get("cells", 1)
                    extra = {"result_frame": self.frame(cell + slot["result_at"]) - self.frame(cell)} if "result_at" in slot else {}
                    plan.append((self.frame(cell), self.frame(cell + cells), {**item, **extra, "kind": slot["kind"]}))
                    cell += cells
        ending = self.project.get("ending")
        if ending:
            start = self.frame(cell)
            plan.append((start, start + round(ending.get("seconds", 2.5) * self.fps), {**ending, "kind": "ending"}))
        used = [(i["src"], i.get("at")) for _, _, i in plan if "src" in i]
        again = {src for src, at in used if used.count((src, at)) > 1}
        if again and not self.project.get("allow_repeat"):
            fail(f"같은 소재를 두 번 썼습니다: {', '.join(sorted(again))}")
        missing = [src for src, _ in used if not os.path.exists(self.path(src))]
        if missing:
            fail("파일이 없습니다: " + ", ".join(missing))
        return plan

    def path(self, src):
        return os.path.join(self.folder, src)

    # ---- 소재 ----
    def photo(self, src):
        im = Image.open(self.path(src))
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
        im.thumbnail((3200, 3200))
        im = im.convert("RGB")
        if icc:
            try:
                im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
            except ImageCms.PyCMSError:
                pass  # 색 정보가 RGB용이 아니면 그대로 쓴다
        return im

    def clip(self, item, frames):
        turn = {90: "transpose=1,", 180: "hflip,vflip,", 270: "transpose=2,"}.get(item.get("rotate"), "")
        size = f"scale='if(gt(iw,ih),-2,{self.w})':'if(gt(iw,ih),{self.h},-2)'"
        raw = run(["ffmpeg", "-v", "error", "-ss", str(item.get("at", 0)), "-i", self.path(item["src"]), "-frames:v", str(frames),
                   "-vf", f"{turn}setpts=PTS/{item.get('speed', 1)},fps={self.fps},{size}", "-c:v", "ppm", "-f", "image2pipe", "-"])
        out, stream = [], io.BytesIO(raw)
        while stream.tell() < len(raw):
            _, size, _ = (stream.readline() for _ in range(3))  # PPM 머리: 형식, 크기, 최댓값
            w, h = map(int, size.split())
            out.append(Image.frombytes("RGB", (w, h), stream.read(w * h * 3)))
        if not out:
            fail(f"{item['src']}의 {item.get('at', 0)}초에서 화면을 읽지 못했습니다")
        return out

    # ---- 화면 배치 ----
    def cover(self, im, item, push=1.0):
        ratio = min(im.width / self.w, im.height / self.h) / max(item.get("zoom", 1) * push, 1)
        w, h = min(self.w * ratio, im.width), min(self.h * ratio, im.height)
        x, y = (im.width - w) * item.get("x", .5), (im.height - h) * item.get("y", .5)
        return im.resize((self.w, self.h), Image.BICUBIC, box=(x, y, x + w, y + h), reducing_gap=2)

    def wide(self, im, item, push=1.0):
        """자르면 사람이 사라지는 가로 사진은 흐린 배경 위에 놓는다."""
        small = self.cover(im, {}).resize((90, 160)).filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * .6))
        out = small.resize((self.w, self.h), Image.BICUBIC)
        ratio = min(self.w / im.width, self.h / im.height) * item.get("scale", 1) * push
        top = im.resize((round(im.width * ratio), round(im.height * ratio)), Image.LANCZOS)
        out.paste(top, (round((self.w - top.width) * item.get("x", .5)), (self.h - top.height) // 2))
        return out

    def place(self, im, item, push=1.0):
        if "card" in item:
            return self.cover(im, {}, push)
        return (self.wide if item.get("fit") == "wide" else self.cover)(im, item, push)

    # ---- 글자 ----
    def font(self, kind, size):
        path, index = self.fonts[kind]
        return ImageFont.truetype(path, max(1, round(size * self.k)), index=index)

    def put(self, im, text, kind, size, y, fill, track=0, x=None, anchor="m", room=960):
        """테두리 없이 옅은 그림자만 깐 글자. 길면 room에 맞게 줄인다. fill이 색 두 개면 위아래로 물들인다."""
        if not text:
            return
        room, y, track = room * self.k, y * self.k, track * self.k
        font = self.font(kind, size)
        width = lambda: font.getlength(text) + track * (len(text) - 1)
        while width() > room and size > 12:
            size -= 2
            font = self.font(kind, size)
        x = im.width / 2 if x is None else x * self.k
        x -= {"l": 0, "m": width() / 2, "r": width()}[anchor]
        mask = Image.new("L", im.size, 0)
        draw = ImageDraw.Draw(mask)
        if track:
            for ch in text:
                draw.text((x, y), ch, font=font, fill=255, anchor="lm")
                x += font.getlength(ch) + track
        else:
            draw.text((x, y), text, font=font, fill=255, anchor="lm")
        box = mask.getbbox()
        if not box:
            return
        m = round(40 * self.k)
        area = (max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m), min(im.height, box[3] + m))
        shadow = mask.crop(area).filter(ImageFilter.GaussianBlur(9 * self.k)).point(lambda v: int(v * .75))
        im.paste((0, 0, 0), (area[0], area[1] + round(4 * self.k)), shadow)
        if isinstance(fill[0], (list, tuple)):
            rows = Image.new("RGB", (1, box[3] - box[1]))
            for i in range(rows.height):
                rows.putpixel((0, i), tuple(int(a + (b - a) * i / max(1, rows.height - 1)) for a, b in zip(*fill)))
            im.paste(rows.resize((box[2] - box[0], rows.height)), box[:2], mask.crop(box))
        else:
            im.paste(tuple(fill), (0, 0), mask)

    def shade(self, im, start, strength, top=False):
        """글자가 놓일 쪽을 부드럽게 어둡게 한다."""
        rows = Image.new("L", (1, im.height))
        for y in range(im.height):
            t = min(1, max(0, (y / self.k - start) / 420))
            rows.putpixel((0, y), int(255 * strength * t * t * (3 - 2 * t)))
        im.paste(tuple(self.style["shade"]), mask=(ImageOps.flip(rows) if top else rows).resize(im.size))

    def caption(self, im, item, show_result):
        gold, white = self.style["gold"], self.style["text"]
        if item["kind"] == "opening" and item.get("title"):
            self.shade(im, 760, .88)
            big, *rest = item["title"]
            self.put(im, big, "serif", 340, 1215, gold, track=4)
            self.put(im, " ".join(rest), "light", 92, 1430, white, track=44)
        elif item.get("name"):
            up = 900 if item.get("top") else 0
            self.shade(im, 1180 if up else 820, .82, top=bool(up))
            self.put(im, item.get("note", ""), "light", 46, 1168 - up, self.style["note"], track=2)
            self.put(im, item["name"], "sans", 92, 1262 - up, white)
            if show_result:
                self.put(im, item.get("result", ""), "serif", 150, 1412 - up, gold, track=6, room=900)
        return im

    def card(self, card):
        """사진 대신 글자로 채우는 화면. lines는 가운데 줄글, rows는 이름과 결과가 쌓이는 목록."""
        im = Image.new("RGB", (self.w, self.h), tuple(card.get("background", self.style["card"])))
        looks = {"label": ("light", 76, self.style["text"], 12), "name": ("sans", 104, self.style["text"], 0),
                 "huge": ("serif", 400, self.style["gold"], 0), "big": ("serif", 158, self.style["text"], 0),
                 "small": ("light", 56, self.style["note"], 2)}
        rows = card.get("rows", [])
        gaps = {"label": 130, "name": 170, "huge": 400, "big": 210, "small": 110}
        lines = card.get("lines", [])
        for look, _ in lines:
            if look not in looks:
                fail(f"카드 글자 모양은 {', '.join(looks)} 중에서 고릅니다: {look}")
        step = min(78, 900 / max(1, card.get("of", len(rows))))
        tall = sum(gaps[look] for look, _ in lines) + step * card.get("of", len(rows))
        y = (BASE[1] - tall) / 2
        for look, text in lines:
            kind, size, fill, track = looks[look]
            self.put(im, text, kind, size, y + gaps[look] / 2, fill, track=track)
            y += gaps[look]
        for name, result in rows:
            self.put(im, name, "sans", step * .62, y + step / 2, self.style["text"], x=100, anchor="l", room=640)
            self.put(im, result, "serif", step * .66, y + step / 2, self.style["gold"][1], x=BASE[0] - 100, anchor="r", room=230)
            y += step
        return im

    # ---- 그리기 ----
    def frames(self, start, end, item, only=None):
        count = end - start
        source = None
        if "card" in item:
            source = [self.card(item["card"])]
        elif item["src"].lower().endswith(VIDEO):
            source = self.clip(item, max(only) + 1 if only else count)
        else:
            source = [self.photo(item["src"])]
        moving = item["kind"] != "cuts"
        still = self.place(source[0], item) if not moving and len(source) == 1 else None
        pulses = [self.frame(c) for c in item.get("pulse_cells", [])]
        result = item.get("result_frame", 0)

        def draw(f):
            if still:
                return still
            picture = source[min(f, len(source) - 1)]
            if not moving:
                return self.place(picture, item)
            if item["kind"] == "opening":
                push = 1 + .06 * f / count + sum(.06 * .8 ** (f - p) for p in pulses if f >= p)
            else:  # 강조되는 박마다 살짝 커졌다가 돌아온다
                second = result and f >= result
                push = 1.03 + (.10 if second else .06) * .72 ** (f - result if second else f)
            return self.caption(self.place(picture, item, push), item, f >= result)

        return draw, only or range(count)

    def sheet(self, pool):
        cells = []
        for start, end, item in self.plan:
            only = [0, item["result_frame"]] if item.get("result_frame") else [0]
            draw, which = self.frames(start, end, item, only)
            cells += [(start + f, im.resize((162, 288))) for f, im in zip(which, pool.map(draw, which))]
        os.makedirs(os.path.join(self.folder, "out"), exist_ok=True)
        label = ImageFont.truetype(self.fonts["sans"][0], 17, index=self.fonts["sans"][1])
        for page in range(0, len(cells), 84):
            part = cells[page:page + 84]
            sheet = Image.new("RGB", (166 * 12, 312 * ((len(part) + 11) // 12)))
            draw = ImageDraw.Draw(sheet)
            for i, (frame, im) in enumerate(part):
                x, y = i % 12 * 166, i // 12 * 312
                sheet.paste(im, (x, y + 22))
                draw.text((x + 3, y), f"{page + i}  {frame / self.fps:.2f}s", font=label, fill=(255, 210, 20))
            path = os.path.join(self.folder, "out", f"sheet-{page // 84 + 1}.jpg")
            sheet.save(path, quality=88)
            print(path)

    def song_begin(self):
        """곡의 몇 초부터 쓸지. 영상을 만들기 전에 불러서 곡 문제를 먼저 알린다."""
        song = self.project["song"]
        if not os.path.exists(self.path(song["file"])):
            fail(f"곡 파일이 없습니다: {song['file']}")
        opening = self.concept["opening_cells"] * self.step
        begin = song["cycle_start"] - opening
        if begin < -0.001:
            fail(f"곡이 모자랍니다. 묶음 시작 전에 {opening:.2f}초가 필요합니다. 다음 묶음 시작을 쓰세요")
        return max(0, begin)

    def video(self, pool):
        out = os.path.join(self.folder, "out")
        os.makedirs(out, exist_ok=True)
        name = self.project.get("output", "shorts")
        song = self.project["song"]
        begin = self.song_begin() if song.get("file") else None
        # 끝까지 성공했을 때만 버전 번호를 붙인다. 도중에 멈추면 이전 버전만 남는다
        with tempfile.TemporaryDirectory(prefix=".making-", dir=out) as making:
            silent, full = os.path.join(making, "silent.mp4"), os.path.join(making, "full.mp4")
            self.encode(pool, silent)
            if begin is not None:
                self.add_song(silent, full, begin)
            version = f"{name}-v{latest_version(out, name) + 1}"
            for made, end in ((full, ""), (silent, "-silent")):
                if os.path.exists(made):
                    path = os.path.join(out, f"{version}{end}.mp4")
                    os.replace(made, path)
                    print(path)

    def encode(self, pool, silent):
        encoder = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.w}x{self.h}", "-r", str(self.fps), "-i", "-",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "fast", "-crf", "16",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", silent], stdin=subprocess.PIPE)
        for start, end, item in self.plan:
            draw, which = self.frames(start, end, item)
            for im in pool.map(draw, which):
                encoder.stdin.write(im.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            fail("영상을 저장하지 못했습니다")

    def add_song(self, silent, full, begin):
        seconds = self.plan[-1][1] / self.fps
        run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-ss", f"{begin:.4f}", "-i", self.path(self.project["song"]["file"]), "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-af", f"afade=t=in:d=0.03,afade=t=out:st={max(0, seconds - .8):.3f}:d=0.8,apad", "-c:a", "aac", "-b:a", "192k",
             "-t", f"{seconds:.3f}", "-movflags", "+faststart", full])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder")
    p.add_argument("--sheet", action="store_true")
    args = p.parse_args()
    maker = Maker(args.folder)
    with ThreadPoolExecutor(6) as pool:
        (maker.sheet if args.sheet else maker.video)(pool)
    print(f"컷 {len(maker.plan)}개, {maker.plan[-1][1] / maker.fps:.1f}초")


if __name__ == "__main__":
    main()
