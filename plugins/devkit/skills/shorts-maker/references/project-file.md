# shorts.json

작업 폴더에 둔다. 파일 경로는 모두 작업 폴더 기준 상대 경로다. 아래는 모양만 보여 주려고 **줄인 예**라서 그대로는 실행되지 않는다. `fast1`은 합이 12칸, `fast2`는 8칸이 되도록 채운다.

```json
{
  "concept": "beat-recap",
  "output": "recap",
  "song": { "file": "work/song.mp3", "step": 0.11194, "cycle_start": 5.6418 },
  "opening": { "src": "assets/stage.jpg", "title": ["2026", "RECAP"], "pulse_cells": [2, 6, 10, 14] },
  "cycles": [
    {
      "fast1": [{ "src": "assets/a01.jpg" }, { "src": "assets/talk.mov", "at": 12.5, "speed": 3 }],
      "mid": { "src": "assets/team.jpg", "name": "대회 이름", "result": "본선 진출", "note": "출품작" },
      "fast2": [{ "src": "assets/b01.jpg", "y": 0.3 }],
      "hero": { "src": "assets/award.jpg", "name": "대회 이름", "result": "대상", "note": "출품작" }
    }
  ],
  "ending": { "card": { "lines": [["label", "NEXT"], ["huge", "2027"]] }, "seconds": 2.5 }
}
```

칸이 모자라거나 넘으면 `render.py`가 몇 번째 묶음인지 알려 주고 멈춘다.

## 전체

| 키 | 뜻 |
|---|---|
| `concept` | 컨셉 이름 |
| `output` | 결과 파일 이름. 기본 `shorts`. 뒤에 `-v1`, `-v2`처럼 번호가 붙는다 |
| `song.step` | `beat.py`의 `step` |
| `song.cycle_start` | `cycle_starts` 중 첫 묶음으로 쓸 시각. 앞에 오프닝 길이(`step` × 18)만큼 소리가 남아 있어야 한다 |
| `song.file` | 없으면 무음 영상만 만든다 |
| `style` | 컨셉의 색과 글꼴 일부를 바꿀 때만 |
| `allow_repeat` | 같은 소재를 두 번 쓰는 것을 허용 |
| `size`, `fps` | 기본 `[1080, 1920]`, `60` |

## 소재 하나

| 키 | 뜻 |
|---|---|
| `src` | 사진 또는 영상 |
| `x`, `y` | 0~1. 잘릴 때 어느 쪽을 남길지. 기본 가운데 `0.5` |
| `zoom` | 1보다 크면 확대 |
| `fit` | `"wide"`면 자르지 않고 흐린 배경 위에 놓는다. `scale`로 키운다(1.3 정도) |
| `cells` | 빠른 구간에서 머무는 칸. 기본 1 |
| `at`, `speed`, `rotate` | 영상만. 시작 시각(초), 배속, 시계 방향 회전(90·180·270) |

짧은 컷에서는 영상이 정지 사진처럼 보인다. 사람이 움직이는 장면은 `speed`를 3 정도로 둔다.

## 강조 화면

`name`(크게), `result`(금색), `note`(이름 위에 작게), `top`(글자를 위쪽에).

## 카드

사진 대신 글자로 채운다. `src` 자리에 `card`를 쓴다.

- `lines`: `[모양, 글]` 목록. 모양은 `label`, `name`, `huge`, `big`, `small`
- `rows`: `[이름, 결과]` 목록. 칸마다 한 줄씩 늘리려면 `of`에 마지막 줄 수를 적어 위치를 고정한다
- `background`: `[빨강, 초록, 파랑]`
