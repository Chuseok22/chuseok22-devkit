#!/usr/bin/env python3
"""DSM이 기억하는 역방향 프록시 포트와 지금 nginx가 쓰는 포트를 비교한다. 읽기만 한다.

NAS에서 실행: sudo python3 compare_dsm_ports.py
다르면 DSM에서 역방향 프록시를 저장하는 순간 nginx 포트가 DSM의 값으로 돌아간다. 종료 코드 0은 모두 같음, 1은 다름.
"""
import json
import re
import sys

DSM = "/usr/syno/etc/www/ReverseProxy.json"
NGINX = "/etc/nginx/sites-enabled/server.ReverseProxy.conf"


def read_dsm(path):
    with open(path, encoding="utf-8") as file:
        rules = json.load(file).values()
    return {rule["frontend"]["fqdn"]: str(rule["backend"]["port"])
            for rule in rules if isinstance(rule, dict) and rule.get("frontend", {}).get("fqdn")}


def read_nginx(path):
    ports, names = {}, []
    with open(path, encoding="utf-8") as file:
        for line in file:
            if re.match(r"\s*server\s*(\{|$)", line):
                names = []
            elif found := re.match(r"\s*server_name\s+([^;]+);", line):
                names = found[1].split()
            elif found := re.match(r"\s*proxy_pass\s+https?://[^/;]+:(\d+)", line):
                ports.update({name: found[1] for name in names})
    return ports


def main():
    dsm, nginx = read_dsm(sys.argv[1] if sys.argv[1:] else DSM), read_nginx(sys.argv[2] if sys.argv[2:] else NGINX)
    different = 0
    for name in sorted(dsm.keys() | nginx.keys()):
        is_same = dsm.get(name) == nginx.get(name)
        different += not is_same
        print(f"{'같음' if is_same else '다름'}  {name}  DSM={dsm.get(name, '-')}  nginx={nginx.get(name, '-')}")
    if different:
        print(f"\n{different}개가 다르다. 저장하기 전에 DSM의 포트를 nginx의 포트로 먼저 맞춘다.")
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
