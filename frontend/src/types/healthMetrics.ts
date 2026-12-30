export type LineChartSeries = {
  name: string
  data: number[]
}

export type HealthMetricsProps = {
  ageDays?: number
  ageDaysRequirement?: number
  id: string
  createdAt?: string
  contributorsCount?: number
  forksCount?: number
  isFundingRequirementsCompliant?: boolean
  isLeaderRequirementsCompliant?: boolean
  lastCommitDays?: number
  lastCommitDaysRequirement?: number
  lastPullRequestDays?: number
  lastPullRequestDaysRequirement?: number
  lastReleaseDays?: number
  lastReleaseDaysRequirement?: number
  openIssuesCount?: number
  openPullRequestsCount?: number
  owaspPageLastUpdateDays?: number
  owaspPageLastUpdateDaysRequirement?: number
  projectName?: string
  projectKey?: string
  recentReleasesCount?: number
  score?: number | null
  starsCount?: number
  totalIssuesCount?: number
  totalReleasesCount?: number
  unassignedIssuesCount?: number
  unansweredIssuesCount?: number
}

export type HealthMetricsFilter = {
  level?: string
  score?: {
    gt?: number
    gte?: number
    lt?: number
    lte?: number
  }
}
