// 실제 모델 프로파일(local-ai, gpu) 수용 기준. 검색 품질(순위)은 검증하지 않는다: 모델에 따라 달라지는 값이며
// 별도 질의 세트로 평가한다(BENCHMARK). 여기서는 실제 Provider로 끝까지 동작하는지만 본다.
import { type Page, expect, test } from '@playwright/test'

test.setTimeout(300_000)

async function search(page: Page, query: string, path = '/') {
  await page.goto(path)
  await page.getByRole('searchbox', { name: '검색어' }).fill(query)
  await page.getByRole('button', { name: '검색', exact: true }).click()
}

test('실제 Provider로 실행 중이며 mock 안내가 없다', async ({ page }) => {
  const info = (await (await page.request.get('/api/info')).json()) as {
    profile: string
    sentrysearchService: { provider: string }
    a2uiService: { llm: { provider: string } }
  }
  expect(info.profile).not.toBe('mock')
  expect(info.sentrysearchService.provider).toBe('sentrysearch')
  expect(info.a2uiService.llm.provider).not.toBe('mock')

  await page.goto('/')
  await expect(page.getByTestId('profile-badge')).toHaveText(info.profile)
  await expect(page.getByTestId('mock-notice')).toHaveCount(0)
})

test('자연어 검색 → 실제 검색 결과 → 선택한 구간 재생', async ({ page }) => {
  await search(page, '발사대에 물을 뿌리는 장면')
  await expect(page.getByTestId('search-status')).toHaveAttribute('data-kind', 'completed', { timeout: 240_000 })

  const items = page.getByTestId('video-result')
  const count = await items.count()
  expect(count).toBeGreaterThan(0)
  // 결과 내용은 기록만 한다(테스트 출력). 순위 판정은 하지 않는다.
  for (let i = 0; i < count; i++) {
    console.log(`result ${i + 1}: ${(await items.nth(i).innerText()).replace(/\s+/g, ' ')}`)
  }

  await items.first().click()
  const player = page.getByTestId('video-player')
  const start = Number(await player.getAttribute('data-start-sec'))
  const state = await player.evaluate(
    (video: HTMLVideoElement, startSec: number) =>
      new Promise<{ position: number; width: number }>((resolve, reject) => {
        const check = () => {
          if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.videoWidth > 0 && Math.abs(video.currentTime - startSec) <= 0.5) {
            resolve({ position: video.currentTime, width: video.videoWidth })
            return true
          }
          return false
        }
        if (check()) return
        const timer = setTimeout(() => reject(new Error(`currentTime=${video.currentTime}, error=${video.error?.code}`)), 30_000)
        for (const name of ['seeked', 'loadeddata', 'timeupdate']) video.addEventListener(name, () => check() && clearTimeout(timer))
      }),
    start,
  )
  expect(state.width).toBeGreaterThan(0)
  expect(Math.abs(state.position - start)).toBeLessThanOrEqual(0.5)
})

test('mock 시나리오 요청은 실제 프로파일에서 거부된다', async ({ page }) => {
  await search(page, '아무 장면', '/?search=empty')
  await expect(page.getByTestId('search-status')).toHaveAttribute('data-kind', 'failed', { timeout: 30_000 })
  await expect(page.locator('[data-surface-id]')).toHaveCount(0)
})
