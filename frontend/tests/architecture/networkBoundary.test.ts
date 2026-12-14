// @vitest-environment node
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

// CLAUDE.md §2-1: 네트워크 호출은 Harness API 클라이언트(src/api/)에서만 한다.
const SRC = fileURLToPath(new URL('../../src', import.meta.url))
const ALLOWED_DIR = `api${sep}`
const NETWORK_PATTERN = /\b(fetch|EventSource|XMLHttpRequest|WebSocket)\s*\(|new\s+(EventSource|XMLHttpRequest|WebSocket)\b/

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name: string): string[] => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return sourceFiles(path)
    return /\.(ts|tsx)$/.test(name) && !/\.test\.(ts|tsx)$/.test(name) ? [path] : []
  })
}

describe('network boundary', () => {
  it('only src/api/ performs network calls', () => {
    const violations = sourceFiles(SRC)
      .filter((path) => !relative(SRC, path).startsWith(ALLOWED_DIR))
      .filter((path) => NETWORK_PATTERN.test(readFileSync(path, 'utf-8')))
      .map((path) => relative(SRC, path))
    expect(violations).toEqual([])
  })
})
