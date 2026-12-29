#!/usr/bin/env node
// 가짜 NAS. docker, curl, sleep, nginx, systemctl, timeout, flock 이름으로 불린다. sleep이 시계를 돌리고,
// 그동안 요청을 받을 컨테이너가 없던 시간(gap)을 센다.
import { readFileSync, writeFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { basename } from 'node:path'

const { STATE, NGINX_CONF, READY = '5', NEVER_READY, STUCK, ROUTE_DOWN, BAD_NGINX, PULL_FAILS, INSPECT_FAILS, LIST_FAILS, READ_FAILS_AT, KILLED_WHILE_SWITCHING } = process.env
const state = JSON.parse(readFileSync(STATE, 'utf8'))
const command = basename(process.argv[1])
const args = process.argv.slice(2)
const text = args.join(' ')
const done = (code = 0, output = '') => {
  writeFileSync(STATE, JSON.stringify(state))
  if (output) process.stdout.write(output)
  process.exit(code)
}
const isReady = (c) => c.running && !c.never && state.time - c.startedAt >= c.ready
const healthOf = (c) => (!c.running || c.drained ? 'unhealthy' : isReady(c) ? 'healthy' : 'starting')
const isServed = () => Object.values(state.containers)
  .some((c) => (state.port ? isReady(c) && c.port === state.port : healthOf(c) === 'healthy'))
const portOf = (conf) => conf.match(/server_name app\.example\.com;[\s\S]*?proxy_pass http:\/\/localhost:(\d+);/)[1]

if (command === 'sleep') {
  for (let i = 0; i < Number(args[0]); i++) {
    state.time++
    if (state.isTracked && !isServed()) state.gap++
  }
  done()
}
// 자식이 저장한 상태를 덮어쓰지 않게 여기서는 저장하지 않는다
if (command === 'timeout') process.exit(spawnSync(args[1], args.slice(2), { stdio: 'inherit' }).status)
if (command === 'flock') done()
if (command === 'nginx') done(BAD_NGINX ? 1 : 0)
if (command === 'systemctl') {
  state.port = portOf(readFileSync(NGINX_CONF, 'utf8'))
  if (KILLED_WHILE_SWITCHING && !state.isKilled) {
    // nginx는 새 포트를 받아들였는데 전환하던 셸이 죽는다
    state.isKilled = true
    writeFileSync(STATE, JSON.stringify(state))
    const parent = spawnSync('ps', ['-o', 'ppid=', '-p', String(process.ppid)], { encoding: 'utf8' }).stdout.trim()
    process.kill(Number(parent), 'SIGTERM')
    process.exit(0)
  }
  done()
}
if (command === 'curl') {
  const direct = text.match(/localhost:(\d+)/)
  const isAnswered = direct
    ? Object.values(state.containers).some((c) => isReady(c) && c.port === direct[1])
    : isServed() && !ROUTE_DOWN
  done(isAnswered ? 0 : 7, isAnswered ? '200' : '000')
}

const name = args.at(-1)
const container = state.containers[name]
// 컨테이너 목록과 상태를 묻는 횟수를 세고, 정한 순서의 조회만 실패시킨다
if (args[0] === 'ps' || (args[0] === 'inspect' && !text.includes('.Image'))) {
  state.reads = (state.reads ?? 0) + 1
  if (state.reads === Number(READ_FAILS_AT)) done(1)
}
switch (args[0]) {
  case 'pull': done(PULL_FAILS ? 1 : 0)
  case 'ps': if (LIST_FAILS && text.includes('-a')) done(1); done(0, ['traefik', ...Object.keys(state.containers).filter((n) => text.includes('-a') || state.containers[n].running)].join('\n') + '\n')
  case 'inspect': if (INSPECT_FAILS) done(1); container ? done(0, `${text.includes('.Image') ? 'sha256:old' : healthOf(container)}\n`) : done(1, '\n')
  case 'rename': state.containers[args[2]] = state.containers[args[1]]; delete state.containers[args[1]]; done()
  case 'start': Object.assign(container, { running: true, startedAt: state.time - 999 }); done()
  case 'stop': if (STUCK === name) done(1); if (!state.port && healthOf(container) === 'healthy') state.isCut = true; container.running = false; done()
  case 'rm': if (container?.running && args[1] !== '-f') done(1); container ? delete state.containers[name] : done(1); done()
  case 'exec': if (!state.containers[args[1]]?.running) done(1); state.containers[args[1]].drained = args[2] === 'touch'; done()
  case 'run': {
    const created = args[args.indexOf('--name') + 1]
    if (state.containers[created]) done(125)
    state.containers[created] = { running: true, startedAt: state.time, ready: Number(READY), never: Boolean(NEVER_READY), port: text.match(/-p 127\.0\.0\.1:(\d+):/)?.[1] }
    state.runArgs = args
    done()
  }
  default: done()
}
