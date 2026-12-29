import { createServer } from 'node:http'
import { spawn } from 'node:child_process'
import { expect, it } from 'vitest'

const measure = (...args) => new Promise((resolve) => {
  const child = spawn('python3', ['plugins/devkit/skills/nas-zero-downtime-deploy/scripts/measure.py', ...args])
  let output = ''
  child.stdout.on('data', (data) => { output += data })
  child.on('close', (status) => resolve({ status, output }))
})

it('기대한 응답은 세고, 도중에 난 오류는 실패로 센다', async () => {
  let isBroken = false
  const hosts = new Set()
  const paths = new Set()
  const server = createServer((request, response) => {
    hosts.add(request.headers.host)
    paths.add(request.url)
    request.resume().on('end', () => { response.statusCode = isBroken ? 502 : request.method === 'POST' ? 400 : 200; response.end() })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const url = `http://127.0.0.1:${server.address().port}/x?page=200`
  try {
    const good = await measure('--seconds', '1', '--host', 'app.example.com', '--get', url, '--post', `400:${url}`)
    expect(good.status, good.output).toBe(0)
    expect(good.output).toMatch(/합계: 보냄 [1-9]\d*, 실패 0/)
    expect([...hosts]).toEqual(['app.example.com'])
    expect([...paths]).toEqual(['/x?page=200'])
    expect((await measure('--seconds', '0', '--get', url)).status).not.toBe(0)

    setTimeout(() => { isBroken = true }, 600)
    const bad = await measure('--seconds', '1.5', '--get', url)
    expect(bad.status).toBe(1)
    expect(bad.output).toMatch(/실패 \d\d:\d\d:\d\d GET .* 502/)
  } finally {
    server.close()
  }
}, 15000)
