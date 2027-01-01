import { readFileSync, existsSync } from 'node:fs'
import { describe, it, expect } from 'vitest'

const read = (path) => JSON.parse(readFileSync(path, 'utf8'))

describe('manifests', () => {
  const claudeMarket = read('.claude-plugin/marketplace.json')
  const claudePlugin = read('plugins/devkit/.claude-plugin/plugin.json')
  const codexMarket = read('.agents/plugins/marketplace.json')
  const codexPlugin = read('plugins/devkit/.codex-plugin/plugin.json')

  it('이름과 버전이 같다', () => {
    expect([claudeMarket.name, codexMarket.name]).toEqual(['chuseok22', 'chuseok22'])
    expect([claudePlugin.name, codexPlugin.name, claudeMarket.plugins[0].name, codexMarket.plugins[0].name])
      .toEqual(['devkit', 'devkit', 'devkit', 'devkit'])
    expect([claudePlugin.version, codexPlugin.version, read('package.json').version])
      .toEqual(['0.6.0', '0.6.0', '0.6.0'])
  })

  it('Codex 항목에 필수 필드가 있다', () => {
    const [entry] = codexMarket.plugins
    expect(entry.source).toEqual({ source: 'local', path: './plugins/devkit' })
    expect(claudeMarket.plugins[0].source).toBe('./plugins/devkit')
    expect(entry.policy).toEqual({ installation: 'AVAILABLE', authentication: 'ON_INSTALL' })
    expect(entry.category).toBe('Productivity')
  })

  it('skill 경로가 있다', () => {
    expect(codexPlugin.skills).toBe('./skills/')
    expect(existsSync('plugins/devkit/skills/presentation-design/SKILL.md')).toBe(true)
    expect(existsSync('plugins/devkit/skills/naver-receipt-review/SKILL.md')).toBe(true)
    expect(existsSync('plugins/devkit/skills/project-setup/SKILL.md')).toBe(true)
    expect(existsSync('plugins/devkit/skills/nas-zero-downtime-deploy/SKILL.md')).toBe(true)
    expect(existsSync('plugins/devkit/skills/shorts-maker/SKILL.md')).toBe(true)
  })
})
