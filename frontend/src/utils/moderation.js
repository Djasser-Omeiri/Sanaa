// Client requests are checked by staff before workers can see them.
// Requests saved before moderation existed have no moderation_status: they count as approved.
export const moderationOf = (request) => request.moderation_status ?? 'approved'

// Where a request is in its life: "pending" or "rejected" (staff review), then the job status
// ("open", "worker_confirmed", "completed").
export function stageOf(request) {
  const moderation = moderationOf(request)
  return moderation === 'approved' ? request.status : moderation
}

// The owner can change a request while staff have not approved it yet, or after a rejection.
export const canEditRequest = (request) => ['pending', 'rejected'].includes(moderationOf(request))
