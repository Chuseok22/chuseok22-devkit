#!/usr/bin/env python3
"""배포하는 동안 요청을 계속 보내 실패한 수를 센다. 기대한 응답 코드가 아니거나 연결하지 못하면 실패다.

python3 measure.py --seconds 240 --get https://example.com/ --post 400:https://example.com/login
주소 앞의 코드는 기대하는 응답이다(기본 200). NAS 안에서 Traefik에 바로 물을 때는 --host로 도메인을 준다.
종료 코드 0은 실패 0건, 1은 실패 있음.
"""
import argparse
import http.client
import re
import sys
import threading
import time
from urllib.parse import urlsplit

BODY = b'{"check":""}'
SLOW_SECONDS = 12
TIMEOUT_SECONDS = 30


def parse_target(text):
    found = re.fullmatch(r"(?:(\d{3}):)?(https?://.+)", text)
    if not found:
        raise argparse.ArgumentTypeError(f"주소가 아니다: {text}")
    return found[2], int(found[1] or 200)


def parse_seconds(text):
    seconds = float(text)
    if not 0 < seconds < float("inf"):
        raise argparse.ArgumentTypeError("0보다 큰 수여야 한다")
    return seconds


def send(method, url, host, hold):
    parts = urlsplit(url)
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = kind(parts.hostname, parts.port, timeout=TIMEOUT_SECONDS)
    deadline = time.time() + hold + TIMEOUT_SECONDS
    try:
        connection.putrequest(method, (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), skip_host=True)
        connection.putheader("Host", host or parts.netloc)
        if method == "POST":
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(BODY)))
        connection.endheaders()
        if method == "POST":
            # 천천히 보내는 요청은 배포 전에 시작해 전환 도중에 끝난다
            connection.send(BODY[:5])
            time.sleep(hold)
            connection.send(BODY[5:])
        response = connection.getresponse()
        # 소켓 제한 시간은 조각마다 새로 세므로, 끝나지 않는 응답은 전체 시간으로 끊는다
        while response.read1(65536):
            if time.time() > deadline:
                raise TimeoutError
        return response.status
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=parse_seconds, default=240)
    parser.add_argument("--host", default="", help="Host 헤더. http://127.0.0.1:8079로 바로 물을 때 쓴다")
    for name in ("--get", "--post", "--slow-post"):
        parser.add_argument(name, type=parse_target, action="append", default=[], metavar="[코드:]URL")
    args = parser.parse_args()
    plans = [("GET", target, .25, 0) for target in args.get] + [("POST", target, .5, 0) for target in args.post] \
        + [("POST", target, 1, SLOW_SECONDS) for target in args.slow_post]
    if not plans:
        parser.error("--get, --post, --slow-post 중 하나는 있어야 한다")

    end, lock, results, failures = time.time() + args.seconds, threading.Lock(), {}, []

    def once(label, method, url, expected, hold):
        started = time.time()
        try:
            status = send(method, url, args.host, hold)
        except Exception as error:  # 어떤 오류든 사용자에게는 실패한 요청이다
            status = type(error).__name__
        with lock:
            total, failed, slowest = results.get(label, (0, 0, 0))
            is_failed = status != expected
            results[label] = (total + 1, failed + is_failed, max(slowest, time.time() - started - hold))
            if is_failed:
                failures.append((time.strftime("%H:%M:%S", time.localtime(started)), label, status))

    def repeat(method, target, every, hold):
        url, expected = target
        label, threads = f"{method}{' (느림)' if hold else ''} {url}", []
        while time.time() < end:
            thread = threading.Thread(target=once, args=(label, method, url, expected, hold))
            thread.start()
            threads.append(thread)
            time.sleep(every)
        for thread in threads:
            thread.join()

    print("시작", time.strftime("%H:%M:%S"), flush=True)
    loops = [threading.Thread(target=repeat, args=plan) for plan in plans]
    for loop in loops:
        loop.start()
    for loop in loops:
        loop.join()
    print("끝  ", time.strftime("%H:%M:%S"))
    for label, (total, failed, slowest) in results.items():
        print(f"{label}: 보냄 {total}, 실패 {failed}, 가장 느린 응답 {slowest:.2f}초")
    for failure in sorted(failures)[:30]:
        print("실패", *failure)
    print(f"합계: 보냄 {sum(r[0] for r in results.values())}, 실패 {len(failures)}")
    return 1 if failures or not results else 0


if __name__ == "__main__":
    sys.exit(main())
