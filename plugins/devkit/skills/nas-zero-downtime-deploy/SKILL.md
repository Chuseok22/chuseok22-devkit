---
name: nas-zero-downtime-deploy
description: "시놀로지 NAS(DSM)에 Docker로 배포하는 서비스를 GitHub Actions에서 끊김 없이 배포하도록 바꿀 때 사용한다. Traefik과 DSM nginx 중 하나로 블루그린 배포를 넣고, 전환하고, 배포 중 실패한 요청 수를 잰다. Spring Boot, Next.js, React, Python을 지원한다. 예: '무중단 배포로 바꿔줘', 'Traefik으로 배포해줘', '배포할 때마다 서버가 끊겨', 'NAS에 Traefik 설치해줘'. Use when the user wants zero-downtime (blue-green) deploys to a Synology NAS with Traefik or the DSM reverse proxy. Kubernetes와 서버리스 배포에는 쓰지 않는다."
---

# NAS 무중단 배포

새 컨테이너를 켜고, 정상인 것을 확인하고, 요청을 새 컨테이너로 돌린 뒤 이전 컨테이너를 끈다. 사용자의 언어로 대화한다.

**NAS를 바꾸는 일(설치, DSM 저장, 컨테이너 중지와 삭제)과 운영 배포는 단계마다 무엇을 할지 보여 주고 승인을 받는다.** 조회는 묻지 않는다. 접속할 수 없으면 사용자에게 명령을 주고 결과를 받는다.

## 1. 살펴보기

| 확인할 것 | 방법 |
|---|---|
| 서비스 | 웹, 서버, 워커가 각각 몇 개인가. 서로 어떤 주소로 부르는가 |
| 지금 배포 | `.github/workflows/`의 배포 파일. 무엇이 push로 실행되는가 |
| projectops | `version.yml`에 `metadata.template.source: "projectops"`가 있는가 |
| NAS | `docker version`, `docker ps -a`, `docker network ls`, 메모리 |
| Traefik | `traefik` 컨테이너가 있는가, 8079 포트가 비었는가 |

**함께 쓰는 서비스는 모두 바꾸도록 권한다.** 서버만 무중단이면 웹과 워커를 배포할 때 여전히 끊기고, 그 오류가 서버 로그에 찍혀 원인을 찾기 어렵다.

앱도 본다.
- 준비가 끝났을 때만 200을 주는 주소가 있어야 한다. 없으면 만들자고 제안한다.
- 배포하는 동안 두 버전이 함께 돌고 같은 DB를 쓴다. 동시에 돌면 안 되는 예약 작업, 메모리에만 두는 값, 이전 버전이 쓰는 컬럼을 지우는 변경이 있으면 알린다.

## 2. 방식 고르기

추천과 까닭을 말하고 사용자가 고르게 한다. 이미 정했으면 묻지 않는다.

| | Traefik | DSM nginx |
|---|---|---|
| 추천할 때 | 서비스가 둘 이상이거나 늘어날 때 | 서비스가 하나이고 컨테이너를 늘리고 싶지 않을 때 |
| 배포할 때 DSM 설정 | 고치지 않음 | 매번 포트 한 줄을 고침 |
| DSM이 설정을 다시 만들면 | 영향 없음 | 502가 날 수 있음 |
| 위험 | Traefik이 멈추면 뒤의 서비스가 모두 끊김. Docker 권한이 큼 | 설정 파일 하나에 NAS의 모든 도메인이 있음 |

## 3. 배포 파일 넣기

**projectops를 쓰는 저장소**는 projectops의 템플릿을 쓴다. devkit의 템플릿을 함께 넣지 않는다.
1. 버전이 4.219.0 이상이어야 한다. 낮으면 업데이트를 먼저 제안한다.
2. `npx projectops --mode workflows --force --deploy-style traefik`(또는 `nginx`, Spring만)를 실행한다. 실행 전에 바뀔 파일을 알리고, 실행 뒤 `git diff`를 보여 준다.
3. 직접 고친 배포 파일은 그대로 남는다. 두 번 배포된다는 경고가 나오면 이전 배포의 push를 끈다.

**그 밖의 저장소**는 이 skill의 템플릿을 쓴다.
1. 고른 방식의 템플릿 **하나만** 넣는다: [deploy-traefik.yml](templates/deploy-traefik.yml) 또는 [deploy-dsm-nginx.yml](templates/deploy-dsm-nginx.yml).
2. 기존 배포가 있으면 빌드와 시크릿 처리는 두고, 배포 job과 `env`만 옮긴다. 없으면 [build.yml](templates/build.yml)의 job을 더한다. 배포 job의 `needs`에는 **실제 빌드 job의 이름**을 넣는다(`build.yml`을 더했으면 `build`).
3. `{…}` 자리를 채운다. 모르는 값은 추측하지 않고 묻는다. 남은 `{…}`가 없는지 확인한다. 저장소가 공개이고 도메인을 드러내지 않으려면 도메인 자리에 `${{ vars.SERVICE_DOMAIN }}`을 넣고 값은 저장소 변수에 둔다.
4. **기존 `docker run`의 환경 변수, 볼륨, 네트워크를 모두 옮긴다.** 하나라도 빠지면 새 컨테이너가 다르게 동작한다.
5. 설정 파일을 이미지에 넣고 있고 이미지가 공개면 알리고, 서버에 둔 파일을 `-v`로 연결하게 바꾼다.
6. push 조건은 기존 배포의 것을 옮기고 기존 배포의 push는 끈다. 둘 다 켜지면 두 번 배포된다. **Traefik은 전환이 끝날 때까지 새 배포를 수동 실행으로 둔다.**
7. `actionlint`로 확인한다.

| | Spring Boot | Next.js | 정적 React | FastAPI |
|---|---|---|---|---|
| `CONTAINER_INTERNAL_PORT` | 8080 | 3000 | 이미지에 따름 (nginx면 80) | 8000 |
| `HEALTHCHECK_PATH` | `/actuator/health` | `/` | `/` | `/health` |
| `STOP_TIMEOUT_SECONDS` | 70 | 30 | 10 | 가장 긴 요청보다 길게 |
| `docker run`에 더할 것 | `-e SERVER_SHUTDOWN=graceful -e SPRING_LIFECYCLE_TIMEOUT_PER_SHUTDOWN_PHASE=60s` | | | |

Traefik 방식은 이미지에 `curl`, `wget`, `bash` 중 하나가 있어야 한다. `node:*-alpine`에는 `wget`이, `python:*-slim`에는 `bash`가 있다. 3초마다 상태를 물으므로, 앱이 접속 로그를 남기면 상태 확인 주소는 로그에서 빼도록 제안한다.

## 4. 전환하기

고른 방식의 문서를 읽고 따른다: [references/traefik.md](references/traefik.md), [references/dsm-nginx.md](references/dsm-nginx.md).

**DSM 역방향 프록시를 저장하기 전에 항상** [scripts/compare_dsm_ports.py](scripts/compare_dsm_ports.py)를 NAS에서 `sudo python3`로 실행한다. DSM은 하나만 저장해도 설정 파일 전체를 자기가 기억하는 값으로 다시 만든다. 배포가 바꿔 둔 포트가 다르면, 관계없는 도메인을 저장했을 뿐인데 서비스가 끊긴다.

## 5. 재기

전환이 끝나면 한 번 더 배포하면서 [scripts/measure.py](scripts/measure.py)로 요청을 계속 보낸다. 첫 배포는 이전 색이 없어 의미가 없다. 새 컨테이너가 켜지고 이전 것이 꺼질 때까지를 모두 담는다.

```bash
python3 measure.py --seconds 240 --get https://api.example.com/health --get https://www.example.com/ \
  --post 400:https://api.example.com/login --slow-post 400:https://api.example.com/login
```

- 주소 앞의 `400:`은 기대하는 응답 코드다. 없으면 200이다. 데이터를 바꾸지 않도록 빈 값을 보내 거절되는 주소를 고른다.
- **보낸 수와 실패한 수를 그대로 보고한다.** 재지 않았으면 무중단이라고 말하지 않는다.
- 실패가 있으면 시각을 배포 로그와 맞춰 어느 단계인지 찾는다.

## 지킬 것

- NAS 주소, 계정, 비밀번호 해시를 저장소와 이슈에 남기지 않는다. 도메인은 사용자가 드러내도 된다고 한 경우에만 남긴다.
- `docker ... prune`을 쓰지 않는다. 다른 프로젝트의 이미지까지 지운다.
- 템플릿의 상태 확인, 연결에서 빼기, 되돌리기, 잠금은 지우거나 느슨하게 하지 않는다.
- 끝나면 바뀐 컨테이너 이름을 알린다. 로그 조회나 모니터링에서 예전 이름을 쓰는 곳을 고쳐야 한다.
- 운영에서 배포가 실패했을 때의 복구는 리허설로만 확인했다고 알린다.
