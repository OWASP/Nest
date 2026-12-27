
export const DEADLINE_ALL = 'all'

export const DEADLINE_OPTIONS = [
  { key: 'all', label: 'All' },
  { key: 'overdue', label: 'Overdue' },
  { key: 'due-soon', label: 'Due Soon' },
  { key: 'upcoming', label: 'Upcoming' },
  { key: 'no-deadline', label: 'No Deadline' },
]

export const getDeadlineCategory = (deadline?: string | null): string => {
  if (!deadline) return 'no-deadline'

  const now = new Date()

  const deadlineDate = /^\d{4}-\d{2}-\d{2}$/.test(deadline)
    ? (() => {
        const [year, month, day] = deadline.split('-').map(Number)
        return new Date(year, month - 1, day)
      })()
    : new Date(deadline)

  if (isNaN(deadlineDate.getTime())) return 'upcoming'

  const todayStart = Date.UTC(
    now.getFullYear(),
    now.getMonth(),
    now.getDate()
  )

  const deadlineStart = Date.UTC(
    deadlineDate.getFullYear(),
    deadlineDate.getMonth(),
    deadlineDate.getDate()
  )

  const diffDays = Math.floor(
    (deadlineStart - todayStart) / 86400000
  )

  if (diffDays < 0) return 'overdue'
  if (diffDays <= 7) return 'due-soon'

  return 'upcoming'
}
