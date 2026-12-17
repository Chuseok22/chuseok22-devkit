// tests/presentation-design/documents.test.mjs
import { readdirSync, readFileSync, existsSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { describe, it, expect } from 'vitest'

const root = 'plugins/devkit/skills/presentation-design'
const all = readdirSync(root, { recursive: true }).map((f) => join(root, f))
const skill = readFileSync(`${root}/SKILL.md`, 'utf8')

describe('문서', () => {
  it('frontmatter', () => {
    const [, front] = skill.split('---')
    expect(front).toMatch(/name: presentation-design/)
    const description = front.match(/description: (.+)/)[1]
    expect(description).toMatch(/발표/)
    expect(description).toMatch(/deck/i)
    expect(description.length).toBeLessThanOrEqual(1024)
  })

  it('description이 사용자가 실제로 쓰는 말을 담는다', () => {
    const description = skill.split('---')[1].match(/description: (.+)/)[1]
    for (const phrase of ['발표 자료', 'PPT', 'pitch deck', 'slides']) expect(description).toContain(phrase)
  })

  it('필요한 문서로 연결한다', () => {
    for (const link of ['references/kickoff.md', 'references/rules.md', 'references/checklist.md', 'concepts/gallery.html'])
      expect(skill).toContain(link)
  })

  it.each(all.filter((file) => file.endsWith('.md')))('%s: 상대 링크 대상이 있다', (file) => {
    for (const [, target] of readFileSync(file, 'utf8').matchAll(/\]\((?!https?:)([^)#]+)/g))
      expect(existsSync(join(dirname(file), target))).toBe(true)
  })
})
