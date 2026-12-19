'use client'

import { useQuery } from '@apollo/client/react'
import { Button } from '@heroui/button'
import { Select, SelectItem } from '@heroui/select'
import Image from 'next/image'
import { useParams } from 'next/navigation'
import { useMemo, useEffect, useState } from 'react'
import { ErrorDisplay, handleAppError } from 'app/global-error'
import { MenteeIssueDeadlineCategory, MenteeIssueStatus } from 'types/__generated__/graphql'
import { GetModuleMenteeDetailsDocument } from 'types/__generated__/menteeQueries.generated'
import { DEADLINE_ALL, DEADLINE_OPTIONS } from 'utils/deadlineUtils'
import IssuesTable, { type IssueRow } from 'components/IssuesTable'
import { LabelList } from 'components/LabelList'
import LoadingSpinner from 'components/LoadingSpinner'
import Pagination from 'components/Pagination'
import SecondaryCard from 'components/SecondaryCard'

const ITEMS_PER_PAGE = 20
const STATUS_FILTERS: Partial<Record<string, MenteeIssueStatus>> = {
  open: MenteeIssueStatus.Open,
  closed: MenteeIssueStatus.Closed,
}
const DEADLINE_FILTERS: Partial<Record<string, MenteeIssueDeadlineCategory>> = {
  overdue: MenteeIssueDeadlineCategory.Overdue,
  'due-soon': MenteeIssueDeadlineCategory.DueSoon,
  upcoming: MenteeIssueDeadlineCategory.Upcoming,
  'no-deadline': MenteeIssueDeadlineCategory.NoDeadline,
}

type MenteeProfileKeys = {
  programKey: string
  moduleKey: string
  menteeKey: string
}

const MenteeProfile = ({ programKey, moduleKey, menteeKey }: MenteeProfileKeys) => {
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [selectedDeadline, setSelectedDeadline] = useState<string>(DEADLINE_ALL)
  const [currentPage, setCurrentPage] = useState(1)

  const {
    data,
    error,
    loading: isLoading,
    previousData,
    refetch,
  } = useQuery(GetModuleMenteeDetailsDocument, {
    variables: {
      programKey,
      moduleKey,
      menteeKey,
      limit: ITEMS_PER_PAGE,
      offset: (currentPage - 1) * ITEMS_PER_PAGE,
      status: STATUS_FILTERS[statusFilter] ?? null,
      deadlineCategory: DEADLINE_FILTERS[selectedDeadline] ?? null,
    },
    skip: !programKey || !moduleKey || !menteeKey,
    notifyOnNetworkStatusChange: true,
    fetchPolicy: 'cache-and-network',
  })

  useEffect(() => {
    if (error) {
      handleAppError(error)
    }
  }, [error])

  const fallbackData = isLoading || error ? previousData : undefined
  const menteeDetails = data ? data.getMenteeDetails : fallbackData?.getMenteeDetails
  const issuePage = data?.getMenteeModuleIssuesPage
  const counts = issuePage ?? fallbackData?.getMenteeModuleIssuesPage
  const totalPages = Math.ceil((counts?.matchingCount ?? 0) / ITEMS_PER_PAGE)
  const lastPage = Math.max(1, totalPages)

  if (!isLoading && !error && issuePage && currentPage > lastPage) {
    setCurrentPage(lastPage)
  }

  const menteeIssues: IssueRow[] = useMemo(() => {
    return (issuePage?.items ?? []).map(({ issue, taskDeadline }) => ({
      objectID: issue.id,
      number: issue.number,
      title: issue.title,
      state: issue.state,
      isMerged: issue.isMerged,
      labels: issue.labels || [],
      assignees: issue.assignees || [],
      deadline: taskDeadline ?? null,
      url: issue.url,
    }))
  }, [issuePage])

  if (isLoading && !menteeDetails) return <LoadingSpinner />

  if (error && !menteeDetails) {
    return (
      <ErrorDisplay
        statusCode={500}
        title="Error loading mentee"
        message="An error occurred while loading the mentee data."
      />
    )
  }

  if (!menteeDetails) {
    return (
      <ErrorDisplay
        statusCode={404}
        title="Mentee Not Found"
        message="Sorry, the mentee you're looking for doesn't exist or is not enrolled in this module."
      />
    )
  }

  const statusFilterOptions = [
    { key: 'all', label: 'All' },
    { key: 'open', label: 'Open', count: counts?.openCount ?? 0 },
    { key: 'closed', label: 'Closed', count: counts?.closedCount ?? 0 },
  ]

  const handleIssueClick = (issueId: string) => {
    const issue = menteeIssues.find((i) => i.objectID === issueId)
    if (issue?.url) {
      window.open(issue.url, '_blank', 'noopener,noreferrer')
    }
  }

  return (
    <div className="min-h-screen p-8 text-gray-600 dark:bg-[#212529] dark:text-gray-300">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Header */}
        <SecondaryCard>
          <div className="flex items-center space-x-6">
            <Image
              width={80}
              height={80}
              src={menteeDetails.avatarUrl}
              alt={`${menteeDetails.name || menteeDetails.login} avatar`}
              className="h-20 w-20 rounded-full"
            />
            <div className="ml-8">
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                {menteeDetails.name || menteeDetails.login}
              </h1>
              <p className="text-lg text-gray-600 dark:text-gray-400">@{menteeDetails.login}</p>
              {menteeDetails.bio && (
                <p className="mt-2 text-gray-700 dark:text-gray-300">{menteeDetails.bio}</p>
              )}
            </div>
          </div>
        </SecondaryCard>

        {/* Mentee Information */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <SecondaryCard title="Completed Levels">
            <p className="text-gray-500 italic dark:text-gray-400">
              No completed levels data available yet
            </p>
          </SecondaryCard>

          <SecondaryCard title="Penalties">
            <p className="text-gray-500 italic dark:text-gray-400">
              No penalties data available yet
            </p>
          </SecondaryCard>
        </div>

        {/* Domains and Skills */}
        {((menteeDetails.domains ?? []).length > 0 || (menteeDetails.tags ?? []).length > 0) && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {menteeDetails.domains && menteeDetails.domains.length > 0 && (
              <SecondaryCard title="Domains">
                <LabelList
                  entityKey={`${menteeDetails.login}-domains`}
                  labels={menteeDetails.domains}
                  maxVisible={5}
                />
              </SecondaryCard>
            )}

            {menteeDetails.tags && menteeDetails.tags.length > 0 && (
              <SecondaryCard title="Skills & Technologies">
                <LabelList
                  entityKey={`${menteeDetails.login}-tags`}
                  labels={menteeDetails.tags}
                  maxVisible={5}
                />
              </SecondaryCard>
            )}
          </div>
        )}

        {/* Issues */}
        <SecondaryCard>
          <div className="w-full">
            <div className="flex justify-between">
              <h1 className="text-3xl font-bold">Assigned Issues</h1>
              <div className="mb-4 flex justify-end gap-3">
                <div className="inline-flex h-12 items-center rounded-lg bg-gray-200 dark:bg-[#323232]">
                  <Select
                    size="md"
                    aria-label="Filter by deadline"
                    selectedKeys={new Set([selectedDeadline])}
                    onSelectionChange={(keys) => {
                      const [key] = Array.from(keys as Set<string>)
                      if (key) {
                        setSelectedDeadline(key)
                        setCurrentPage(1)
                      }
                    }}
                    classNames={{
                      trigger: 'bg-gray-200 dark:bg-[#323232] pl-4 text-nowrap w-36',
                      popoverContent: 'text-md min-w-36 dark:bg-[#323232] rounded-none p-0',
                    }}
                  >
                    {DEADLINE_OPTIONS.map((option) => (
                      <SelectItem
                        key={option.key}
                        classNames={{
                          base: 'text-sm hover:bg-[#D1DBE6] dark:hover:bg-[#454545] rounded-none px-3 py-0.5',
                        }}
                      >
                        {option.label}
                      </SelectItem>
                    ))}
                  </Select>
                </div>
                <div className="inline-flex h-12 items-center rounded-lg bg-gray-200 dark:bg-[#323232]">
                  <Select
                    size="md"
                    aria-label="Filter by status"
                    selectedKeys={new Set([statusFilter])}
                    onSelectionChange={(keys) => {
                      const [key] = Array.from(keys as Set<string>)
                      if (key) {
                        setStatusFilter(key)
                        setCurrentPage(1)
                      }
                    }}
                    classNames={{
                      trigger: 'bg-gray-200 dark:bg-[#323232] pl-4 text-nowrap w-32',
                      popoverContent: 'text-md min-w-32 dark:bg-[#323232] rounded-none p-0',
                    }}
                  >
                    {statusFilterOptions.map((option) => (
                      <SelectItem
                        key={option.key}
                        classNames={{
                          base: 'text-sm hover:bg-[#D1DBE6] dark:hover:bg-[#454545] rounded-none px-3 py-0.5',
                        }}
                      >
                        {option.key === 'all' ? option.label : `${option.label} (${option.count})`}
                      </SelectItem>
                    ))}
                  </Select>
                </div>
              </div>
            </div>

            {error ? (
              <div className="flex flex-wrap items-center gap-3">
                <p role="alert">Could not load assigned issues.</p>
                <Button
                  onPress={() => {
                    // Apollo reports retry failures through the query's error state.
                    void refetch().catch(() => undefined)
                  }}
                >
                  Retry
                </Button>
              </div>
            ) : (
              <IssuesTable
                issues={menteeIssues}
                showAssignee={false}
                showDeadline={true}
                onIssueClick={handleIssueClick}
                emptyMessage={
                  isLoading ? 'Loading issues...' : 'No issues found for the selected filter.'
                }
              />
            )}

            {/* Pagination Controls */}
            <Pagination
              currentPage={currentPage}
              totalPages={totalPages}
              onPageChange={setCurrentPage}
              isLoaded={!isLoading}
            />
          </div>
        </SecondaryCard>
      </div>
    </div>
  )
}

const MenteeProfilePage = () => {
  const params = useParams<MenteeProfileKeys>()
  const { programKey, moduleKey, menteeKey } = params

  return <MenteeProfile key={JSON.stringify([programKey, moduleKey, menteeKey])} {...params} />
}

export default MenteeProfilePage
