import { execFileSync, spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'

const skill = 'plugins/devkit/skills/shorts-maker'
const has = (command, flag) => spawnSync(command, [flag]).status === 0
const canRender = has('ffmpeg', '-version') && has('uv', '--version') && has('python3', '--version')
const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1' }
const plain = (script, ...args) => spawnSync('python3', [`${skill}/scripts/${script}`, ...args], { encoding: 'utf8', env })
const pillow = (script, ...args) =>
  spawnSync('uv', ['run', '--no-project', '--with', 'pillow', 'python', `${skill}/scripts/${script}`, ...args], { encoding: 'utf8', env })

describe('컨셉', () => {
  for (const file of readdirSync(`${skill}/concepts`)) {
    it(`${file}의 자리가 엔진이 아는 모양이다`, () => {
      const concept = JSON.parse(readFileSync(`${skill}/concepts/${file}`, 'utf8'))
      expect(`${concept.name}.json`).toBe(file)
      expect(new Set(concept.cycle.map((slot) => slot.slot)).size).toBe(concept.cycle.length)
      for (const slot of concept.cycle) {
        expect(['cuts', 'title']).toContain(slot.kind)
        if ('result_at' in slot) expect(slot.result_at).toBeLessThan(slot.cells)
      }
    })
  }
})

it('SKILL.md가 가리키는 파일이 있다', () => {
  const text = readFileSync(`${skill}/SKILL.md`, 'utf8')
  const links = [...text.matchAll(/\]\((references\/[^)]+)\)/g), ...text.matchAll(/\{skill\}\/(scripts\/\w+\.py)/g)].map((m) => m[1])
  expect(links.length).toBeGreaterThan(5)
  for (const link of links) expect(existsSync(`${skill}/${link}`), link).toBe(true)
})

describe.skipIf(!canRender)('박자와 렌더링', () => {
  const STEP = 0.12
  const START = 0.5
  const CUTS = [...Array(13).keys(), ...Array.from({ length: 9 }, (_, i) => 16 + i), 28]
  let dir
  let project
  const save = () => writeFileSync(join(dir, 'shorts.json'), JSON.stringify(project))

  beforeAll(() => {
    dir = mkdtempSync(join(tmpdir(), 'shorts-'))
    mkdirSync(join(dir, 'assets'))
    // 묶음 3개 동안 컷이 있는 칸에서만 짧게 울리는 소리
    const rate = 16000
    const sound = Buffer.alloc(rate * 14 * 2)
    for (let cycle = 0; cycle < 3; cycle++) {
      for (const cell of CUTS) {
        const from = Math.round((START + (cycle * 32 + cell) * STEP) * rate)
        for (let i = 0; i < 400; i++) sound.writeInt16LE(Math.round((i % 4 < 2 ? 9000 : -9000) * (1 - i / 400)), (from + i) * 2)
      }
    }
    writeFileSync(join(dir, 'song.raw'), sound)
    execFileSync('ffmpeg', ['-v', 'error', '-f', 's16le', '-ar', '16000', '-ac', '1', '-i', join(dir, 'song.raw'), join(dir, 'song.wav')])
    for (let i = 0; i < 24; i++) {
      const color = `0x${[i * 10, (i * 97) % 256, (i * 53 + (i % 2) * 120) % 256].map((v) => v.toString(16).padStart(2, '0')).join('')}`
      execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', `color=${color}:s=300x400`, '-frames:v', '1', join(dir, 'assets', `${i}.png`)])
    }
    execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=320x240:r=30:d=2', '-pix_fmt', 'yuv420p', join(dir, 'assets', 'clip.mp4')])
    const photo = (i) => ({ src: `assets/${i}.png` })
    project = {
      concept: 'beat-recap', size: [270, 480], fps: 30,
      song: { file: 'song.wav', step: STEP, cycle_start: START + 32 * STEP },
      opening: { ...photo(0), title: ['2026', 'RECAP'] },
      cycles: [{
        fast1: [...Array.from({ length: 11 }, (_, i) => photo(i + 1)), { src: 'assets/clip.mp4', at: 0.5, speed: 2, rotate: 90 }],
        mid: { ...photo(13), name: '대회', result: '입상' },
        fast2: Array.from({ length: 8 }, (_, i) => photo(i + 14)),
        hero: { ...photo(22), fit: 'wide', name: '대회', result: '대상', note: '출품작' },
      }],
      ending: { card: { lines: [['label', 'NEXT'], ['huge', '2027']], rows: [['대회', '대상']] }, seconds: 0.5 },
    }
    save()
  }, 60000)
  afterAll(() => rmSync(dir, { recursive: true, force: true }))

  it('칸 길이와 묶음 시작을 찾는다', () => {
    const run = plain('beat.py', join(dir, 'song.wav'))
    expect(run.status, run.stderr).toBe(0)
    const beat = JSON.parse(run.stdout)
    expect(beat.step).toBeCloseTo(STEP, 3)
    expect(beat.sure).toBe(true)
    for (let cycle = 0; cycle < 3; cycle++) {
      expect(Math.min(...beat.cycle_starts.map((t) => Math.abs(t - START - cycle * 32 * STEP)))).toBeLessThan(0.02)
    }
  }, 30000)

  it('만든 영상의 컷과 소리가 맞고, 어긋나면 알려 준다', () => {
    const render = pillow('render.py', dir)
    expect(render.status, render.stderr).toBe(0)
    const good = plain('check.py', dir)
    expect(good.status, good.stdout + good.stderr).toBe(0)
    expect(good.stdout).toMatch(/보이지 않은 곳 0개/)

    project.song.step = STEP * 1.02
    save()
    const bad = plain('check.py', dir)
    project.song.step = STEP
    save()
    expect(bad.status, bad.stdout).toBe(1)
  }, 90000)

  it('모든 컷을 한 장에 모은다', () => {
    const run = pillow('render.py', dir, '--sheet')
    expect(run.status, run.stderr).toBe(0)
    expect(existsSync(join(dir, 'out/sheet-1.jpg'))).toBe(true)
  }, 60000)

  it('칸 수가 틀리거나 소재를 두 번 쓰면 멈춘다', () => {
    const [last] = project.cycles[0].fast2.splice(-1)
    save()
    expect(pillow('render.py', dir).stderr).toMatch(/1번째 묶음 fast2은 8칸이어야 하는데 7칸/)
    project.cycles[0].fast2.push(project.cycles[0].fast2[0])
    save()
    expect(pillow('render.py', dir).stderr).toMatch(/같은 소재를 두 번/)
    project.cycles[0].fast2.splice(-1, 1, last)
    save()
  }, 60000)

  it('소재를 훑어 목록과 미리보기를 만든다', () => {
    const run = pillow('scan.py', join(dir, 'assets'), join(dir, 'work'))
    expect(run.status, run.stderr).toBe(0)
    expect(JSON.parse(readFileSync(join(dir, 'work/materials.json'), 'utf8'))).toHaveLength(25)
  }, 60000)

  it('곡을 지정했는데 음악 포함 영상이 없으면 검사가 실패한다', () => {
    const full = join(dir, 'out/shorts-v1.mp4')
    expect(existsSync(full)).toBe(true)
    renameSync(full, `${full}.bak`)
    const run = plain('check.py', dir)
    renameSync(`${full}.bak`, full)
    expect(run.status, run.stdout).toBe(1)
    expect(run.stderr).toMatch(/음악이 들어간 영상이 없습니다/)
  }, 30000)

  it('만들 때마다 새 번호로 남기고, 도중에 실패하면 이전 버전만 그대로 둔다', () => {
    const copy = mkdtempSync(join(tmpdir(), 'shorts-stale-'))
    cpSync(dir, copy, { recursive: true })
    const write = (song) => writeFileSync(join(copy, 'shorts.json'), JSON.stringify({ ...project, song: { ...project.song, ...song } }))
    const videos = () => readdirSync(join(copy, 'out')).filter((f) => !f.startsWith('sheet')).sort()
    const first = readFileSync(join(copy, 'out/shorts-v1.mp4'))
    expect(videos()).toEqual(['shorts-v1-silent.mp4', 'shorts-v1.mp4'])
    write({ cycle_start: 0.1 })
    expect(pillow('render.py', copy).stderr).toMatch(/곡이 모자랍니다/)

    writeFileSync(join(copy, 'broken.wav'), 'x')
    write({ file: 'broken.wav' })
    expect(pillow('render.py', copy).status).not.toBe(0)
    expect(videos()).toEqual(['shorts-v1-silent.mp4', 'shorts-v1.mp4'])

    write({})
    expect(pillow('render.py', copy).status).toBe(0)
    expect(videos()).toEqual(['shorts-v1-silent.mp4', 'shorts-v1.mp4', 'shorts-v2-silent.mp4', 'shorts-v2.mp4'])
    expect(readFileSync(join(copy, 'out/shorts-v1.mp4')).equals(first)).toBe(true)
    expect(plain('check.py', copy).stdout).toMatch(/검사한 버전: shorts-v2/)
    rmSync(copy, { recursive: true, force: true })
  }, 90000)

  it('강조 화면이 영상이면 미리보기도 결과가 뜨는 시점의 장면을 보여 준다', () => {
    const code = `
import sys
sys.path.insert(0, ${JSON.stringify(`${skill}/scripts`)})
from render import Maker
maker = Maker(sys.argv[1])
item = {"src": "assets/clip.mp4", "kind": "title", "result_frame": 14}
draw, which = maker.frames(0, 29, item, [0, 14])
item_all = maker.frames(0, 29, item)[0]
assert draw(14).tobytes() == item_all(14).tobytes()
`
    const run = spawnSync('uv', ['run', '--no-project', '--with', 'pillow', 'python', '-c', code, dir], { encoding: 'utf8', env })
    expect(run.status, run.stderr).toBe(0)
  }, 60000)

  it('쉬는 칸이나 강조가 없는 새 컨셉도 작업 폴더에서 읽고 검사한다', () => {
    const copy = mkdtempSync(join(tmpdir(), 'shorts-concept-'))
    cpSync(dir, copy, { recursive: true })
    mkdirSync(join(copy, 'concepts'))
    const concept = JSON.parse(readFileSync(`${skill}/concepts/beat-recap.json`, 'utf8'))
    writeFileSync(join(copy, 'concepts/all-cuts.json'), JSON.stringify({ ...concept, name: 'all-cuts', cycle: [{ slot: 'fast', cells: 8, kind: 'cuts' }] }))
    const beat = plain('beat.py', join(copy, 'song.wav'), '--concept', 'all-cuts', '--folder', copy)
    expect(beat.status, beat.stderr).toBe(0)
    expect(JSON.parse(beat.stdout).sure).toBe(false)
    writeFileSync(join(copy, 'shorts.json'), JSON.stringify({ ...project, concept: 'all-cuts', cycles: [{ fast: project.cycles[0].fast2 }] }))
    expect(pillow('render.py', copy).status).toBe(0)
    const check = plain('check.py', copy)
    expect(check.status, check.stdout + check.stderr).toBe(0)
    expect(check.stdout).toMatch(/강조되는 박이 없어/)
    rmSync(copy, { recursive: true, force: true })
  }, 90000)

  it.skipIf(!existsSync('/usr/bin/sips'))('하위 폴더에 이름이 같은 HEIC가 있어도 섞이지 않는다', () => {
    const source = join(dir, 'heic')
    for (const [folder, i] of [['a', 3], ['b', 20]]) {
      mkdirSync(join(source, folder), { recursive: true })
      execFileSync('sips', ['-s', 'format', 'heic', join(dir, 'assets', `${i}.png`), '--out', join(source, folder, 'IMG_1.HEIC')])
    }
    const run = pillow('scan.py', source, join(dir, 'heic-work'))
    expect(run.status, run.stderr).toBe(0)
    const [a, b] = JSON.parse(readFileSync(join(dir, 'heic-work/materials.json'), 'utf8')).map((m) => m.use)
    expect(a).not.toBe(b)
    expect(readFileSync(a).equals(readFileSync(b))).toBe(false)
  }, 60000)
})
