import { chmodSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { spawn, spawnSync } from 'node:child_process'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'

const SKILL = 'plugins/devkit/skills/nas-zero-downtime-deploy'
const VALUES = {
  PROJECT_NAME: 'app', IMAGE: 'me/app:main', LEGACY_CONTAINER: 'old-app', ROUTER_HOST: 'app.example.com', SERVICE_DOMAIN: 'app.example.com',
  CONTAINER_INTERNAL_PORT: '8080', BLUE_PORT: '8091', GREEN_PORT: '8092', HEALTHCHECK_PATH: '/health', STOP_TIMEOUT_SECONDS: '70', SSH_PORT: '22',
}
const nginxConf = (port) => `server {
    server_name other.example.com;
    proxy_pass http://localhost:3000;
}
server {
    server_name app.example.com;
    proxy_pass http://localhost:${port};
}
`
let root
beforeAll(() => {
  root = mkdtempSync(join(tmpdir(), 'nas-deploy-'))
  mkdirSync(join(root, 'bin'))
  for (const name of ['docker', 'curl', 'sleep', 'nginx', 'systemctl', 'timeout', 'flock']) {
    copyFileSync('tests/nas-zero-downtime-deploy/fake-server.mjs', join(root, 'bin', name))
    chmodSync(join(root, 'bin', name), 0o755)
  }
  writeFileSync(join(root, 'bin/package.json'), '{"type":"module"}')
  writeFileSync(join(root, 'bin/sudo'), '#!/bin/bash\nshift; cat >/dev/null; exec "$@"\n', { mode: 0o755 })
})
afterAll(() => rmSync(root, { recursive: true, force: true }))

// 템플릿의 값을 채우고 SSH로 보내는 스크립트만 꺼낸다
function scriptOf(template, dir) {
  const filled = readFileSync(`${SKILL}/templates/${template}`, 'utf8').replace(/\{([A-Z_]+)\}/g, (_, key) => VALUES[key])
  const env = Object.fromEntries([...filled.matchAll(/^ {2}([A-Z_]+): "([^"]*)"/gm)].map((m) => [m[1], m[2]]))
  return filled.split('          script: |\n')[1].replace(/^ {12}/gm, '')
    .replace(/\$\{\{ env\.(\w+) \}\}/g, (_, key) => ({ ...env, NGINX_CONF: join(dir, 'nginx.conf'), NGINX_BACKUP_DIR: join(dir, 'backups') })[key])
}

// 상황마다 폴더를 따로 써서 동시에 돌린다. containers: { blue: '' | 'drained' | 'off' | 'starting' }
async function deploy(template, containers, { port, names = {}, ...fake } = {}) {
  const running = Object.fromEntries(Object.entries(containers).map(([color, mode]) => [names[color] ?? `app-${color}`,
    { running: mode !== 'off', drained: mode === 'drained', startedAt: mode === 'starting' ? 0 : -999, ready: mode === 'starting' ? 3 : 0, port: color === 'green' ? '8092' : '8091' }]))
  const dir = mkdtempSync(join(root, 'case-'))
  const statePath = join(dir, 'state.json')
  writeFileSync(statePath, JSON.stringify({ time: 0, gap: 0, isTracked: Object.values(containers).includes(''), port, containers: running }))
  if (port) writeFileSync(join(dir, 'nginx.conf'), nginxConf(port))
  const child = spawn('bash', ['-c', scriptOf(template, dir)], {
    env: { ...process.env, PATH: `${join(root, 'bin')}:${process.env.PATH}`, STATE: statePath, NGINX_CONF: join(dir, 'nginx.conf'), SERVER_PASSWORD: 'x', ...fake },
  })
  let log = ''
  for (const stream of [child.stdout, child.stderr]) stream.on('data', (data) => { log += data })
  const status = await new Promise((resolve) => child.on('close', resolve))
  const state = JSON.parse(readFileSync(statePath, 'utf8'))
  return {
    isOk: status === 0, gap: state.gap, isCut: Boolean(state.isCut), reads: state.reads, runArgs: state.runArgs, log,
    containers: Object.fromEntries(Object.entries(state.containers).map(([n, c]) => [n.replace('app-', ''), c.drained ? 'drained' : c.running ? 'on' : 'off'])),
    ...(port && { conf: readFileSync(join(dir, 'nginx.conf'), 'utf8') }),
  }
}

describe.concurrent('Traefik 배포', () => {
  const run = (containers, options) => deploy('deploy-traefik.yml', containers, options)
  it.each([
    ['첫 배포', {}, {}, true, { blue: 'on' }],
    ['blue에서 green으로', { blue: '' }, {}, true, { green: 'on' }],
    ['켜지는 데 70초', { green: '' }, { READY: '70' }, true, { blue: 'on' }],
    ['새 버전이 켜지지 않음', { blue: '' }, { NEVER_READY: '1' }, false, { blue: 'on' }],
    ['Traefik이 새 버전으로 보내지 못함', { blue: '' }, { ROUTE_DOWN: '1' }, false, { blue: 'on' }],
    ['지난 배포가 끊겨 두 색이 모두 켜짐', { blue: '', green: '' }, {}, true, { green: 'on' }],
    ['이전 컨테이너가 빠진 채 남음', { blue: 'drained', green: '' }, { READY: '20' }, true, { blue: 'on' }],
    ['이전 컨테이너가 꺼지지 않음', { blue: '' }, { STUCK: 'app-blue' }, true, { blue: 'drained', green: 'on' }],
    ['켜지던 이전 컨테이너가 배포하는 사이 정상이 됨', { green: 'starting' }, {}, true, { blue: 'on' }],
  ])('%s', { timeout: 30000 }, async (_, containers, fake, isOk, expected) => {
    const result = await run(containers, fake)
    expect(result.isOk, result.log).toBe(isOk)
    expect(result.containers).toEqual(expected)
    expect(result.gap).toBe(0)
    expect(result.isCut).toBe(false)
  })

  it.each([['상태', 'INSPECT_FAILS'], ['목록', 'LIST_FAILS']])('컨테이너 %s 조회가 실패하면 아무것도 지우지 않고 멈춘다', async (_, failure) => {
    const result = await run({ blue: '' }, { [failure]: '1' })
    expect(result.isOk).toBe(false)
    expect(result.containers).toEqual({ blue: 'on' })
  })

  it.each([['curl'], ['wget'], ['bash']])('상태 확인은 %s만 있어도 200일 때만 통과한다', async (tool) => {
    const found = (name) => spawnSync('/bin/bash', ['-c', `command -v ${name}`], { encoding: 'utf8' }).stdout.trim()
    if (!found(tool)) return
    let status = 200
    const server = createServer((_, response) => { response.statusCode = status; if (status === 302) response.setHeader('location', '/login'); response.end('ok') })
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
    const bin = mkdtempSync(join(root, 'tools-'))
    for (const name of [tool, 'grep', 'head']) symlinkSync(found(name), join(bin, name))
    const { runArgs } = await run({})
    const command = runArgs[runArgs.indexOf('--health-cmd') + 1].replaceAll('8080', String(server.address().port)).replaceAll('/tmp/drain', join(bin, 'drain'))
    const check = () => new Promise((resolve) => spawn('/bin/sh', ['-c', command], { env: { PATH: bin }, stdio: 'ignore' }).on('close', resolve))
    try {
      expect(await check()).toBe(0)
      for (status of [503, 404, 302]) expect(await check(), String(status)).not.toBe(0)
      status = 200
      writeFileSync(join(bin, 'drain'), '')
      expect(await check()).not.toBe(0)
    } finally { server.close() }
  })

  it('포트를 열지 않고 두 색의 라벨이 같다', async () => {
    const labels = (r) => r.runArgs.filter((_, i, all) => all[i - 1] === '--label')
    const [blue, green] = await Promise.all([run({}), run({ blue: '' })])
    expect(labels(blue)).toEqual(labels(green))
    expect(labels(blue)).toContain('traefik.http.routers.app.rule=Host(`app.example.com`)')
    expect(blue.runArgs).not.toContain('-p')
  })
})

describe.concurrent('DSM nginx 배포', () => {
  const run = (containers, options) => deploy('deploy-dsm-nginx.yml', containers, options)
  it.each([
    ['기존 컨테이너에서 처음 전환', { blue: '' }, { port: '8091', names: { blue: 'old-app' } }, true, { green: 'on' }, '8092'],
    ['green에서 blue로, 켜지는 데 70초', { green: '' }, { port: '8092', READY: '70' }, true, { blue: 'on' }, '8091'],
    ['새 버전이 켜지지 않음', { blue: '' }, { port: '8091', NEVER_READY: '1' }, false, { blue: 'on' }, '8091'],
    ['전환한 뒤 도메인이 답하지 않음', { blue: '' }, { port: '8091', ROUTE_DOWN: '1' }, false, { blue: 'on' }, '8091'],
    ['nginx 설정에 이미 오류가 있음', { blue: '' }, { port: '8091', BAD_NGINX: '1' }, false, { blue: 'on' }, '8091'],
    ['이전 컨테이너가 꺼지지 않음', { blue: '' }, { port: '8091', STUCK: 'app-blue' }, true, { blue: 'on', green: 'on' }, '8092'],
    ['전환하는 순간 배포가 끊김', { blue: '' }, { port: '8091', KILLED_WHILE_SWITCHING: '1' }, false, { blue: 'on' }, '8091'],
    ['두 색이 모두 켜짐', { blue: '', green: '' }, { port: '8091' }, true, { green: 'on' }, '8092'],
  ])('%s', { timeout: 30000 }, async (_, containers, options, isOk, expected, port) => {
    const result = await run(containers, options)
    expect(result.isOk, result.log).toBe(isOk)
    expect(result.containers).toEqual(expected)
    expect(result.conf).toBe(nginxConf(port)) // 다른 도메인은 그대로다
    expect(result.gap).toBe(0)
  })

  it('DSM이 포트를 되돌린 상태는 이미지를 받지 못해도 먼저 복구한다', async () => {
    const result = await run({ green: '' }, { port: '8091', PULL_FAILS: '1' })
    expect(result.isOk).toBe(false)
    expect(result.containers).toEqual({ green: 'on' })
    expect(result.conf).toBe(nginxConf('8092'))
  })

  it('포트를 NAS 안에서만 연다', async () => {
    expect((await run({ blue: '' }, { port: '8091' })).runArgs).toContain('127.0.0.1:8092:8080')
  })
})

// 조회를 자리마다 한 번씩 실패시켜, 요청을 받을 컨테이너가 없거나 연결된 채 꺼지는 순간이 있는지 본다.
// 배포를 한꺼번에 많이 돌리므로 다른 테스트의 시간을 뺏지 않게 따로 돌린다
describe('조회가 어느 순간에 실패해도 끊기지 않는다', () => {
  it.each([
    ['Traefik', 'blue', 'deploy-traefik.yml', {}],
    ['Traefik', 'green', 'deploy-traefik.yml', {}],
    ['DSM nginx', 'blue', 'deploy-dsm-nginx.yml', { port: '8091' }],
    ['DSM nginx', 'green', 'deploy-dsm-nginx.yml', { port: '8092' }],
  ])('%s, %s가 서비스 중', { timeout: 60000 }, async (_, color, template, options) => {
    const { reads } = await deploy(template, { [color]: '' }, options)
    const results = await Promise.all(Array.from({ length: reads }, (_, i) => deploy(template, { [color]: '' }, { ...options, READ_FAILS_AT: String(i + 1) })))
    const broken = results.flatMap((r, i) => (r.gap || r.isCut || !Object.values(r.containers).includes('on') ? [i + 1] : []))
    expect(broken, '끊긴 조회의 순서').toEqual([])
  })
})

describe('compare_dsm_ports.py', () => {
  const compare = (dsmPort, nginxPort) => {
    writeFileSync(join(root, 'dsm.json'), JSON.stringify({ version: 2, a: { frontend: { fqdn: 'other.example.com' }, backend: { port: 3000 } }, b: { frontend: { fqdn: 'app.example.com' }, backend: { port: dsmPort } } }))
    writeFileSync(join(root, 'compare.conf'), nginxConf(nginxPort))
    return spawnSync('python3', [`${SKILL}/scripts/compare_dsm_ports.py`, join(root, 'dsm.json'), join(root, 'compare.conf')], { encoding: 'utf8' })
  }
  it('같으면 0, 다르면 1로 끝나고 다른 도메인을 알려 준다', () => {
    expect(compare(8092, '8092').status).toBe(0)
    const different = compare(8091, '8092')
    expect(different.status).toBe(1)
    expect(different.stdout).toContain('다름  app.example.com  DSM=8091  nginx=8092')
  })
})
