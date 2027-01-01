"""shorts-maker 스크립트가 함께 쓰는 것: 컨셉 읽기, 컷이 놓일 칸 계산, 소리 읽기."""
import array
import json
import os
import re
import subprocess
import sys

CONCEPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "concepts")
RATE = 16000


def fail(message):
    sys.exit(f"오류: {message}")


def load_concept(name, project_dir="."):
    """작업 폴더의 concepts/를 먼저 보고, 없으면 skill에 든 컨셉을 쓴다."""
    for folder in (os.path.join(project_dir, "concepts"), CONCEPTS):
        path = os.path.join(folder, f"{name}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    fail(f"컨셉을 찾을 수 없습니다: {name}")


def load_project(folder):
    path = os.path.join(folder, "shorts.json")
    if not os.path.exists(path):
        fail(f"{path}이 없습니다")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def latest_version(out, name):
    """out 폴더에 있는 가장 최근 버전 번호. 없으면 0."""
    if not os.path.isdir(out):
        return 0
    found = (re.fullmatch(re.escape(name) + r"-v(\d+)-silent\.mp4", f) for f in os.listdir(out))
    return max((int(m.group(1)) for m in found if m), default=0)


def cycle_cells(concept):
    return sum(slot["cells"] for slot in concept["cycle"])


def cut_cells(concept):
    """한 묶음에서 화면이 바뀌어야 하는 칸. 빠른 구간은 칸마다, 나머지는 시작과 결과가 뜰 때다."""
    cells, at = set(), 0
    for slot in concept["cycle"]:
        if slot["kind"] == "cuts":
            cells.update(range(at, at + slot["cells"]))
        else:
            cells.add(at)
            if "result_at" in slot:
                cells.add(at + slot["result_at"])
        at += slot["cells"]
    return cells


def run(args):
    done = subprocess.run(args, capture_output=True)
    if done.returncode:
        fail(f"{args[0]} 실행 실패\n{done.stderr.decode(errors='replace')[-800:]}")
    return done.stdout


def read_sound(path):
    samples = array.array("h", run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]))
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        fail(f"소리가 없습니다: {path}")
    return samples


def read_cuts(path, threshold=0.1):
    """장면이 바뀐 시각(초)."""
    out = run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale=180:-2,select='gt(scene,{threshold})',metadata=print:file=-",
               "-an", "-f", "null", "-"]).decode()
    return [float(line.split("pts_time:")[1].split()[0]) for line in out.splitlines() if "pts_time:" in line]
