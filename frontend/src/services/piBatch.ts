import type { ClassificationResult } from '../types/api'
import { api } from './api'

export type PiBatchResult = { photoId: string } & (
  { result: ClassificationResult; error?: never } | { error: string; result?: never }
)

// Keep each image in its own bounded HTTP request. Successful results survive
// leaving this page because the existing classifier caches them in SQLite.
export async function processPiBatch(
  photoIds: readonly string[],
  onResult: (result: PiBatchResult) => void,
  shouldStop: () => boolean,
): Promise<void> {
  for (const photoId of new Set(photoIds)) {
    if (shouldStop()) break
    let outcome: PiBatchResult
    try {
      outcome = { photoId, result: await api.classifyPhoto(photoId) }
    } catch (cause) {
      outcome = { photoId, error: cause instanceof Error ? cause.message : 'Classification failed. Retry or add food manually.' }
    }
    onResult(outcome)
  }
}
