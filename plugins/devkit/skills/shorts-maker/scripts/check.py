#!/usr/bin/env python3
"""가장 최근 버전의 컷이 정한 칸에 있는지, 강조되는 박에 소리가 맞는지 잰다.

사용: python3 check.py 작업폴더
어긋난 곳이 있으면 1로 끝난다. 표준 라이브러리와 ffmpeg만 쓴다."""
import argparse
import os
import sys

from common import RATE, fail, latest_version, load_concept, load_project, read_cuts, read_sound


def attack(samples, at):
    """at 앞뒤 60ms 안에서 소리가 가장 갑자기 커지는 시각."""
    def energy(i):
        return sum(abs(samples[j] - samples[j - 1]) for j in range(max(1, i), min(len(samples), i + 160)))
    spots = range(max(0, int((at - .06) * RATE)), int((at + .06) * RATE), 40)
    return max(spots, key=lambda i: energy(i + 80) - energy(i - 160)) / RATE + .005


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder")
    args = p.parse_args()
    project = load_project(args.folder)
    concept = load_concept(project["concept"], args.folder)
    step, fps, name = project["song"]["step"], project.get("fps", 60), project.get("output", "shorts")
    out = os.path.join(args.folder, "out")
    version = latest_version(out, name)
    if not version:
        fail("먼저 render.py로 영상을 만드세요")
    silent, full = (os.path.join(out, f"{name}-v{version}{end}.mp4") for end in ("-silent", ""))
    print(f"검사한 버전: {name}-v{version}")
    seen = read_cuts(silent, 0.004)
    quiet, accents = [], []
    at = concept["opening_cells"]
    for number, cycle in enumerate(project["cycles"], 1):
        for slot in concept["cycle"]:
            items = cycle[slot["slot"]]
            lengths = [i.get("cells", 1) for i in items] if isinstance(items, list) else [slot["cells"]]
            begin = at
            for cells in lengths:
                time = round(at * step * fps) / fps
                if not any(abs(t - time) < 1.01 / fps for t in seen):
                    quiet.append(f"{number}번째 묶음 {slot['slot']} {time:.2f}초")
                at += cells
            if slot["kind"] != "cuts":
                accents.append((number, begin))
                if "result_at" in slot:
                    accents.append((number, begin + slot["result_at"]))
    print(f"컷: 정한 자리 중 변화가 보이지 않은 곳 {len(quiet)}개")
    for line in quiet:
        print("  -", line)
    late = []
    if not project["song"].get("file"):
        print("소리: 곡이 없어 재지 않았습니다")
    elif not os.path.exists(full):
        fail(f"음악이 들어간 영상이 없습니다: {full}. render.py를 다시 실행하세요")
    elif not accents:
        print("소리: 강조되는 박이 없어 재지 않았습니다")
    else:
        samples = read_sound(full)
        gaps = [(n, c * step, (attack(samples, c * step) - round(c * step * fps) / fps) * 1000) for n, c in accents]
        late = [g for g in gaps if abs(g[2]) > 40]
        print(f"소리: 강조되는 박 {len(gaps)}곳, 가장 큰 차이 {max(abs(g[2]) for g in gaps):.0f}ms")
        for n, t, gap in late:
            print(f"  - {n}번째 묶음 {t:.2f}초: {gap:+.0f}ms")
    sys.exit(1 if quiet or late else 0)


if __name__ == "__main__":
    main()
