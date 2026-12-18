import type { MediaSources } from '../../api/harnessClient'
import type { FlightPoint } from './FlightTrace'
import { z } from 'zod'

export const SelectionSchema = z.object({ matchRef: z.string(), startSec: z.number().nonnegative(), endSec: z.number().nonnegative() })

/** 재생 후보 (Harness GET /api/media/{matchRef}/sources). */
export type MediaSourceList = { visualEvidence?: MediaSources['visualEvidence']; gyro?: { rotation: number; jitter: number } | null | undefined; flight?: FlightPoint[] | null | undefined; durationSec: number; sources: { url: string; type: string }[] }

export type VideoCatalogOptions = {
  /** matchRef → 재생 후보. 네트워크 계층(src/api)이 주입하고 응답 검증도 그쪽에서 한다. */
  loadMedia: (matchRef: string) => Promise<MediaSourceList>
}

