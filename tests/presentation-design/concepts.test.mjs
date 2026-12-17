// tests/presentation-design/concepts.test.mjs
import { readdirSync, readFileSync } from 'node:fs'
import { describe, it, expect } from 'vitest'

const dir = 'plugins/devkit/skills/presentation-design/concepts'
const files = readdirSync(dir).filter((f) => f.endsWith('.html') && f !== 'gallery.html')
const html = (f) => readFileSync(`${dir}/${f}`, 'utf8')
const between = (text, name) => text.split(`<!-- ${name}:start -->`)[1]?.split(`<!-- ${name}:end -->`)[0]

const SAMPLE = [
  '모임 도우미', '일정 조율 서비스 소개',
  '문제 정의', '흩어진 답장', '여러 대화방에 남는 가능 날짜', '늦은 확정', '마지막 한 명을 기다리는 시간', '잊힌 약속', '당일에야 확인하는 장소',
  '도입 효과', '3일 → 1일', '일정 확정까지', '12명', '평균 참여 인원', '40%', '줄어든 재공지', '출처: 예시 값 (2000)',
]
const VARS = ['--bg', '--surface', '--ink', '--muted', '--accent', '--accent-2', '--line', '--font-title', '--font-body']

describe.each(files)('%s', (file) => {
  it('샘플 3쪽을 갖는다', () => {
    const slides = between(html(file), 'slides')
    expect([...slides.matchAll(/<section class="slide" data-kind="(\w+)"/g)].map((m) => m[1]))
      .toEqual(['cover', 'content', 'numbers'])
    // 단위를 작은 글씨로 나누는 마크업을 허용하도록 태그와 공백을 모두 지우고 비교한다
    const squash = (value) => value.replace(/<[^>]+>/g, '').replace(/\s+/g, '')
    for (const phrase of SAMPLE) expect(squash(slides)).toContain(squash(phrase))
  })

  it('테마 변수를 모두 정의한다', () => {
    const theme = html(file).match(/<style id="theme">([\s\S]*?)<\/style>/)[1]
    for (const name of VARS) expect(theme).toMatch(new RegExp(`${name}\\s*:`))
  })

  it('외부 자원은 글꼴 링크 하나뿐이다', () => {
    const urls = html(file).match(/https?:\/\/[^"')\s]+/g) ?? []
    expect(urls).toHaveLength(1)
    expect(urls[0]).toContain('pretendard')
    expect(html(file)).not.toMatch(/<img|<video/)
  })
})

describe('뷰어', () => {
  it('모든 컨셉에서 같다', () => {
    const blocks = files.map((f) => between(html(f), 'viewer'))
    expect(blocks[0]).toBeTruthy()
    expect(new Set(blocks).size).toBe(1)
  })
})

describe('갤러리', () => {
  const gallery = html('gallery.html')
  const listed = [...gallery.matchAll(/<section class="concept" data-file="([^"]+)"/g)].map((m) => m[1])

  it('컨셉 파일과 목록이 일치한다', () => {
    expect([...listed].sort()).toEqual([...files].sort())
  })

  it('번호가 1부터 이어지고 컨셉마다 3쪽을 보여 준다', () => {
    const numbers = [...gallery.matchAll(/<h2>(\d+)\./g)].map((m) => Number(m[1]))
    expect(numbers).toEqual(listed.map((_, i) => i + 1))
    for (const file of listed) for (const page of [1, 2, 3]) expect(gallery).toContain(`src="${file}#${page}"`)
  })
})

describe('컨셉 개수', () => {
  it('5개 이상 8개 이하다', () => {
    expect(files.length).toBeGreaterThanOrEqual(5)
    expect(files.length).toBeLessThanOrEqual(8)
  })
})

describe.each(files)('%s 색 대비', (file) => {
  const root = html(file).match(/:root \{([\s\S]*?)\}/)[1]
  const color = (name) => root.match(new RegExp(`--${name}: (#[0-9a-fA-F]{6})`))[1]
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }

  it('보조 글씨(--muted)가 바탕(--bg)과 4.5:1 이상이다', () => {
    const [light, dark] = [luminance(color('muted')), luminance(color('bg'))].sort((a, b) => b - a)
    expect((light + 0.05) / (dark + 0.05)).toBeGreaterThanOrEqual(4.5)
  })
})
