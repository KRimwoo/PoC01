// UC01 수용 기준 (docs/USE_CASES.md). mock 프로파일: datasets/public/mock-search-fixtures.yaml 이 검색 응답이다.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { type Page, expect, test } from '@playwright/test'

type Hit = { startSec: number; endSec: number; score: number }

/** 고정 검색 응답(fixture)을 점수 내림차순으로 읽는다. 단순 YAML이라 정규식으로 충분하다. */
function expectedHits(): Hit[] {
  const text = readFileSync(fileURLToPath(new URL('../../datasets/public/mock-search-fixtures.yaml', import.meta.url)), 'utf8')
  const blocks = text.split(/\n\s*- sourceRef:/).slice(1)
  const field = (block: string, name: string) => Number(new RegExp(`${name}:\\s*([0-9.]+)`).exec(block)?.[1])
  return blocks
    .map((b) => ({ startSec: field(b, 'startSec'), endSec: field(b, 'endSec'), score: field(b, 'score') }))
    .sort((a, b) => b.score - a.score)
}

function formatSeconds(value: number): string {
  const minutes = Math.floor(value / 60)
  return `${minutes}:${(value - minutes * 60).toFixed(1).padStart(4, '0')}`
}

async function search(page: Page, query: string, path = '/') {
  await page.goto(path)
  await page.getByRole('searchbox', { name: '검색어' }).fill(query)
  await page.getByRole('button', { name: '검색', exact: true }).click()
}

async function waitCompleted(page: Page) {
  await expect(page.getByTestId('search-status')).toHaveAttribute('data-kind', 'completed', { timeout: 30_000 })
}

async function resultGenerationId(page: Page): Promise<string> {
  const surfaceId = await page.locator('[data-surface-id^="result-"]').getAttribute('data-surface-id')
  expect(surfaceId).toBeTruthy()
  return surfaceId!.slice('result-'.length)
}

test('UC01-R1: 진행 상태 Surface가 결과 Surface보다 먼저 표시된다', async ({ page }) => {
  await page.addInitScript(() => {
    const order: string[] = []
    ;(window as unknown as { __surfaceOrder: string[] }).__surfaceOrder = order
    new MutationObserver(() => {
      for (const el of document.querySelectorAll('[data-surface-id]')) {
        const id = el.getAttribute('data-surface-id')!
        if (!order.includes(id)) order.push(id)
      }
    }).observe(document, { childList: true, subtree: true })
  })

  // 검색을 지연시켜 진행 상태가 실제로 화면에 머무는 구간을 만든다.
  await search(page, '활주로 착륙 접근', '/?search=slow:1500')
  await expect(page.getByRole('region', { name: '진행 상태' })).toBeVisible()
  await expect(page.locator('[data-surface-id^="result-"]')).toHaveCount(0)
  await waitCompleted(page)

  const order = await page.evaluate(() => (window as unknown as { __surfaceOrder: string[] }).__surfaceOrder)
  expect(order).toHaveLength(2)
  expect(order[0]).toMatch(/^progress-/)
  expect(order[1]).toMatch(/^result-/)
})

test('UC01-R2: 결과마다 순위·시간 구간·점수가 검색 응답값대로 표시된다', async ({ page }) => {
  await search(page, '헬기 착륙 장면')
  await waitCompleted(page)

  const hits = expectedHits()
  const items = page.getByTestId('video-result')
  await expect(items).toHaveCount(hits.length)
  for (const [index, hit] of hits.entries()) {
    const item = items.nth(index)
    await expect(item.locator('[data-field="rank"]')).toHaveText(`${index + 1}위`)
    await expect(item.locator('[data-field="range"]')).toHaveText(`${formatSeconds(hit.startSec)}–${formatSeconds(hit.endSec)}`)
    await expect(item.locator('[data-field="score"]')).toHaveText(`점수 ${hit.score.toFixed(2)}`)
  }
  await expect(page.getByTestId('search-status')).toHaveText(`완료: 결과 ${hits.length}건`)
})

test('UC01-R3: 결과를 선택하면 해당 구간 시작 시각부터 재생된다', async ({ page }) => {
  await search(page, '헬기 착륙 장면')
  await waitCompleted(page)
  const hits = expectedHits()

  for (const index of [1, 2]) {
    await page.getByTestId('video-result').nth(index).click()
    const player = page.getByTestId('video-player')
    await expect(player).toHaveAttribute('data-start-sec', String(hits[index]!.startSec))
    // 허용오차 0.5s (USE_CASES UC01-R3). 재생 중이면 시간이 흐르므로 탐색 직후 값을 본다.
    const position = await player.evaluate(
      (video: HTMLVideoElement, start: number) =>
        new Promise<number>((resolve, reject) => {
          const check = () => {
            if (video.readyState >= HTMLMediaElement.HAVE_METADATA && Math.abs(video.currentTime - start) <= 0.5) {
              resolve(video.currentTime)
              return true
            }
            return false
          }
          if (check()) return
          const timer = setTimeout(() => reject(new Error(`currentTime=${video.currentTime}, error=${video.error?.code}`)), 15_000)
          video.addEventListener('seeked', () => check() && clearTimeout(timer))
          video.addEventListener('loadedmetadata', () => check() && clearTimeout(timer))
        }),
      hits[index]!.startSec,
    )
    expect(Math.abs(position - hits[index]!.startSec)).toBeLessThanOrEqual(0.5)
  }
})

test('UC01-R4: 재생 참조는 이 Generation에서 발급된 matchRef뿐이며 파일 경로는 브라우저에 없다', async ({ page }) => {
  await search(page, '헬기 착륙 장면')
  await waitCompleted(page)
  const generationId = await resultGenerationId(page)

  const debug = (await (await page.request.get(`/api/debug/generations/${generationId}`)).json()) as {
    events: { type: string; data: Record<string, unknown> }[]
  }
  const issued = new Set(JSON.stringify(debug.events).match(/mr_[0-9a-f]{32}/g) ?? [])
  expect(issued.size).toBe(expectedHits().length)

  const src = await page.getByTestId('video-player').getAttribute('src')
  expect(src).toMatch(/^\/api\/media\/mr_[0-9a-f]{32}$/)
  expect(issued.has(src!.slice('/api/media/'.length))).toBe(true)

  const media = await page.request.get(src!, { headers: { Range: 'bytes=0-1023' } })
  expect(media.status()).toBe(206)
  expect(media.headers()['content-type']).toBe('video/webm')

  const html = await page.content()
  expect(html).not.toContain('.webm')
  expect(html).not.toContain('public/')
  expect((await page.request.get('/api/media/mr_ffffffffffffffffffffffffffffffff')).status()).toBe(404)
})

test('UC01-R8: 검색어 수정 Action으로 새 검색이 실행된다', async ({ page }) => {
  await search(page, '활주로 착륙 접근')
  await waitCompleted(page)
  const first = await resultGenerationId(page)

  const field = page.getByLabel('검색어 수정')
  await expect(field).toHaveValue('활주로 착륙 접근')
  await field.fill('헬기 착륙 장면')
  await page.getByRole('button', { name: '다시 검색' }).click()

  await expect(page.locator(`[data-surface-id="result-${first}"]`)).toHaveCount(0, { timeout: 30_000 })
  await waitCompleted(page)
  const second = await resultGenerationId(page)
  expect(second).not.toBe(first)

  const debug = (await (await page.request.get(`/api/debug/generations/${second}`)).json()) as { intent: { query: string } }
  expect(debug.intent.query).toBe('헬기 착륙 장면')
  await expect(page.getByLabel('검색어 수정')).toHaveValue('헬기 착륙 장면')
})
