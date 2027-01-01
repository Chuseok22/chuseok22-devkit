#!/usr/bin/env python3
"""곡의 한 칸 길이와 묶음이 시작하는 시각을 찾는다. 참고 쇼츠를 주면 그 영상의 컷 위치도 함께 쓴다.

사용: python3 beat.py 곡또는영상 [--concept beat-recap] [--folder 작업폴더] [--from 초] [--to 초]
표준 라이브러리와 ffmpeg만 쓴다."""
import argparse
import json
import math

from common import RATE, cut_cells, cycle_cells, load_concept, read_cuts, read_sound, run

HOP = 40  # 2.5ms


def onsets(samples):
    """소리가 갑자기 커지는 정도. 높은 음에 민감하도록 이웃 샘플의 차이를 쓴다."""
    energy = []
    for i in range(1, len(samples) - HOP, HOP):
        energy.append(sum(abs(samples[j] - samples[j - 1]) for j in range(i, i + HOP)) / HOP)
    return [max(0, e - sum(energy[max(0, i - 4):i]) / 4) if i >= 4 else 0 for i, e in enumerate(energy)]


def strength(points, step):
    c = sum(v * math.cos(2 * math.pi * t / step) for t, v in points)
    s = sum(v * math.sin(2 * math.pi * t / step) for t, v in points)
    return math.hypot(c, s), (math.atan2(s, c) / (2 * math.pi) * step) % step


def find_step(points, low, high):
    """거칠게 훑은 뒤 가장 센 곳 주변을 잘게 본다."""
    width = 0.0004
    best = max((low + i * width for i in range(int((high - low) / width) + 1)), key=lambda x: strength(points, x)[0])
    for width in (0.00004, 0.000005):
        best = max((best + i * width for i in range(-12, 13)), key=lambda x: strength(points, x)[0])
    return best, strength(points, best)[1]


def find_start(cells, concept):
    """묶음이 몇 번째 칸에서 시작하는지. 컷이 있어야 할 칸은 세고 쉬는 칸은 약한 자리를 고른다."""
    length, wanted = cycle_cells(concept), cut_cells(concept)
    rests = length - len(wanted)
    gain, loss = 1 / len(wanted), 1 / rests if rests else 0  # 쉬는 칸이 없으면 시작을 가릴 수 없어 sure가 false가 된다

    def score(offset):
        return sum(v * (gain if (n - offset) % length in wanted else -loss) for n, v in cells.items())

    ranked = sorted(range(length), key=score, reverse=True)
    top, second = score(ranked[0]), score(ranked[1])
    return ranked[0], (top - second) / (abs(top) or 1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source")
    p.add_argument("--concept", default="beat-recap")
    p.add_argument("--folder", default=".", help="작업 폴더. 그 안의 concepts/를 먼저 찾는다")
    p.add_argument("--from", dest="start", type=float, default=0, help="분석을 시작할 시각(초). 앞의 말소리를 건너뛸 때 쓴다")
    p.add_argument("--to", dest="end", type=float)
    p.add_argument("--min-step", type=float, default=0.09)
    p.add_argument("--max-step", type=float, default=0.16)
    args = p.parse_args()

    concept = load_concept(args.concept, args.folder)
    samples = read_sound(args.source)
    end = args.end or len(samples) / RATE
    points = [(i * HOP / RATE, v) for i, v in enumerate(onsets(samples)) if v and args.start <= i * HOP / RATE < end]
    step, phase = find_step(points, args.min_step, args.max_step)

    has_video = bool(run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=index", "-of", "csv=p=0", args.source]).strip())
    cuts = [t for t in read_cuts(args.source) if args.start <= t < end] if has_video else []
    cells = {}
    if len(cuts) >= 2 * len(cut_cells(concept)):
        based_on = "컷"
        for t in cuts:
            cells[round((t - phase) / step)] = 1
    else:
        based_on = "소리"
        for t, v in points:
            n = round((t - phase) / step)
            if abs(t - phase - n * step) < 0.025:
                cells[n] = max(cells.get(n, 0), v)
    offset, margin = find_start(cells, concept)
    length = cycle_cells(concept)
    first = math.ceil((args.start - phase) / step - 0.5)
    starts = [round(phase + n * step, 4) for n in range(first, int((end - phase) / step) + 1) if (n - offset) % length == 0]
    print(json.dumps({
        "step": round(step, 5), "bpm": round(60 / step / 4, 1), "cycle_seconds": round(step * length, 3),
        "cycle_starts": starts, "based_on": based_on, "margin": round(margin, 3), "sure": margin > 0.08,
        "seconds": round(len(samples) / RATE, 2),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
