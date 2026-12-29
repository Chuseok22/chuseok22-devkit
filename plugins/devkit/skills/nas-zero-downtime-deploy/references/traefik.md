# Traefik으로 전환하기

```text
사용자 → DSM 역방향 프록시(HTTPS, 늘 8079) → Traefik → 서비스 blue / green
다른 컨테이너 → http://traefik:8079 ─────────→ Traefik → 내부 서비스 blue / green
```

Traefik은 배포를 해 주지 않는다. Docker를 지켜보다가 **상태 확인을 통과한 컨테이너에만** 요청을 보낸다. 같은 라벨을 가진 두 색은 한 서비스로 묶인다.

## 1. Traefik 설치 (NAS에 한 번)

이미 `traefik` 컨테이너가 있으면 포트, 네트워크 이름, 버전만 확인하고 넘어간다. Docker 29부터는 v3.6.1 이상이어야 한다.

1. [../templates/traefik-compose.yml](../templates/traefik-compose.yml)의 `{…}`를 채운다. **비밀번호는 받지 않는다.** 사용자가 아래 명령으로 직접 만들어 넣는다. 다른 곳에서 쓰지 않는 긴 비밀번호를 권한다.
   ```bash
   openssl passwd -apr1 | sed 's/\$/$$/g'
   ```
   관리 화면이 필요 없으면 `--api.dashboard=true`와 `labels`를 지운다.
2. `sudo docker compose config`로 확인하고 `sudo docker compose up -d`로 켠다. 라벨이 없는 기존 컨테이너에는 영향이 없다.
3. 관리 화면을 밖에서 보려면 `compare_dsm_ports.py`를 실행한 뒤 DSM에 도메인을 등록한다. 로그인 없이 401이 오는지 본다.

알릴 것: `docker.sock`을 연결하면 `:ro`여도 Docker를 제어할 수 있어, Traefik이 뚫리면 NAS 전체가 위험하다.

## 2. 내부 서비스

도메인 없이 다른 컨테이너만 부르는 서비스(워커 등)는 DSM에 등록하지 않는다.

- 내부 서비스가 하나면 `ROUTER_HOST: "traefik"`으로 두고 `http://traefik:8079`로 부른다. 부르는 쪽도 `traefik-network`에 있어야 한다.
- 둘 이상이면 이름을 나눈다. Traefik의 compose에 네트워크 별칭을 더하고(`networks: traefik-network: aliases: [worker.internal]`), `ROUTER_HOST: "worker.internal"`, 주소는 `http://worker.internal:8079`로 둔다. 별칭을 더하면 Traefik이 다시 만들어져 뒤의 서비스가 잠깐 끊긴다.
- 주소가 시크릿에 있으면 사용자가 바꾼다. **부르는 쪽을 먼저 또는 함께 `traefik-network`로 옮긴다.**

## 3. 새 컨테이너를 기존 것 옆에 켜기

1. `PROJECT_NAME`에 `-blue`, `-green`을 붙인 이름이 기존 컨테이너와 겹치지 않는지 본다.
2. 배포를 실행한다. 새 컨테이너는 포트를 열지 않아 기존 것과 부딪히지 않고, 사용자는 아직 기존 컨테이너를 쓴다.
3. 주기 작업이 겹치면 안 되는 서비스는 기존 컨테이너를 먼저 내릴지 묻는다.
4. NAS에서 확인한다. 200이 아니면 다음으로 넘어가지 않는다.
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: {도메인}' http://127.0.0.1:8079{상태 확인 주소}
   ```

## 4. DSM 포트 바꾸기

1. `compare_dsm_ports.py`가 통과하는지 본다.
2. 사용자가 DSM에서 이 도메인의 대상을 `HTTP`, `localhost`, `8079`로 바꾼다. WebSocket용 사용자 지정 머리글은 지우지 않는다.
3. 실제 도메인, 로그인, WebSocket을 확인한다. 문제가 있으면 포트만 되돌린다.

## 5. 기존 컨테이너 지우기

1. 기존 컨테이너로 가는 연결이 없는지 본다: `sudo netstat -tn | grep ESTABLISHED | grep {컨테이너 IP}`.
2. 볼륨과 연결된 폴더를 보여 주고 승인을 받아 `docker stop`, `docker rm`한다. 데이터 폴더는 건드리지 않는다.
3. 기존 배포의 push를 끄고 새 배포의 push를 켠다.
4. 재배포하며 측정한다(SKILL.md 5단계).

## 알려 줄 한계

- **Traefik이 멈추면 뒤의 서비스가 모두 끊긴다.** 다른 서비스가 연결된 뒤에는 `docker compose down`을 실행하지 않는다. 업데이트는 이용이 적은 때에 한다.
- WebSocket은 배포할 때 한 번 끊긴다. 클라이언트가 다시 연결해야 한다.
- 라벨을 바꾸는 배포에서는 두 색의 라벨이 달라 끊길 수 있다.
- 컨테이너는 켜져 있는데 404면 상태 확인에 실패해 Traefik이 뺀 것이다. 모든 서비스가 502면 Traefik을 본다.
