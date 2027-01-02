'use client'

import { useQuery } from '@apollo/client/react'
import { BreadcrumbStyleProvider } from 'contexts/BreadcrumbContext'
import { useIssueMutations } from 'hooks/useIssueMutations'
import Image from 'next/image'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useSession } from 'next-auth/react'
import { useEffect, useState } from 'react'
import {
  FaCodeBranch,
  FaChevronDown,
  FaChevronUp,
  FaLink,
  FaPlus,
  FaTags,
  FaXmark,
} from 'react-icons/fa6'
import { HiUserGroup } from 'react-icons/hi'
import { ErrorDisplay, handleAppError } from 'app/global-error'
import { GetManagementModuleIssueViewDocument } from 'types/__generated__/issueQueries.generated'
import type { ExtendedSession } from 'types/auth'
import { isForbiddenGraphQLError } from 'utils/helpers/handleGraphQLError'
import ActionButton from 'components/ActionButton'
import AnchorTitle from 'components/AnchorTitle'
import { LabelList } from 'components/LabelList'
import LoadingSpinner from 'components/LoadingSpinner'
import Markdown from 'components/MarkdownWrapper'
import MentorshipPullRequest from 'components/MentorshipPullRequest'
import SecondaryCard from 'components/SecondaryCard'

const decodeIssueId = (issueId: string | undefined) => {
  try {
    return decodeURIComponent(issueId ?? '')
  } catch {
    return ''
  }
}

const ModuleIssueDetailsPage = () => {
  const params = useParams<{ programKey: string; moduleKey: string; issueId: string }>()
  const { data: session } = useSession() as { data: ExtendedSession | null }
  const [hasMorePRs, setHasMorePRs] = useState(true)
  const [visibleCount, setVisibleCount] = useState(4)
  const [isFetchingMore, setIsFetchingMore] = useState(false)
  const limit = 4
  const { programKey, moduleKey } = params
  const issueId = decodeIssueId(params.issueId)
  const currentUserLogin = session?.user?.login

  // A single role-aware query serves admins, mentors, and mentees. The backend
  // scopes issue data by role and reports `userRole`, so the client renders one
  // view and only toggles management controls off for mentees.
  const { data, loading, error, fetchMore } = useQuery(GetManagementModuleIssueViewDocument, {
    variables: {
      programKey,
      moduleKey,
      issueId,
      limit,
      offset: 0,
    },
    skip: !issueId || !programKey || !moduleKey,
    fetchPolicy: 'cache-and-network',
  })

  const {
    assignIssue,
    unassignIssue,
    setTaskDeadlineMutation,
    clearTaskDeadlineMutation,
    assigning,
    unassigning,
    settingDeadline,
    clearingDeadline,
    isEditingDeadline,
    setIsEditingDeadline,
    deadlineInput,
    setDeadlineInput,
  } = useIssueMutations({ programKey, moduleKey, issueId })

  useEffect(() => {
    if (error && !isForbiddenGraphQLError(error)) {
      handleAppError(error)
    }
  }, [error])

  useEffect(() => {
    const prCount = data?.managementModule?.issueById?.pullRequests?.length
    if (prCount == null) return
    if (prCount <= limit) {
      setHasMorePRs(prCount >= limit)
    }
  }, [data, limit])

  const formatDeadline = (deadline: string | null, isOpen: boolean) => {
    if (!deadline) return { text: 'No deadline set', color: 'text-gray-600 dark:text-gray-300' }

    const now = new Date()

    const todayUTC = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())

    const deadlineDate = new Date(deadline)

    const displayDate = deadlineDate.toLocaleDateString()
    if (!isOpen) {
      return { text: displayDate, color: 'text-gray-600 dark:text-gray-300' }
    }

    const deadlineUTC = Date.UTC(
      deadlineDate.getUTCFullYear(),
      deadlineDate.getUTCMonth(),
      deadlineDate.getUTCDate()
    )

    const daysLeft = Math.ceil((deadlineUTC - todayUTC) / (1000 * 60 * 60 * 24))
    const isOverdue = daysLeft < 0

    let statusText: string
    if (isOverdue) {
      statusText = '(overdue)'
    } else if (daysLeft === 0) {
      statusText = '(today)'
    } else {
      statusText = `(${daysLeft} days left)`
    }

    let color: string
    if (isOverdue) {
      color = 'text-[#DA3633]'
    } else if (daysLeft <= 3) {
      color = 'text-[#F59E0B]'
    } else {
      color = 'text-gray-600 dark:text-gray-300'
    }

    return {
      text: `${displayDate} ${statusText}`,
      color,
    }
  }

  const mentorshipModule = data?.managementModule
  const isMentee = mentorshipModule?.userRole === 'mentee'
  const isEnrolledMentee = Boolean(mentorshipModule?.isMentee ?? isMentee)
  const isMentor = Boolean(mentorshipModule?.isMentor ?? mentorshipModule?.userRole === 'mentor')
  const issue = mentorshipModule?.issueById
  const taskDeadline = (mentorshipModule?.taskDeadline as string | undefined) ?? null
  const moduleStartedAt = mentorshipModule?.startedAt
  const moduleEndedAt = mentorshipModule?.endedAt
  const menteeCanManageDeadlines = mentorshipModule?.menteeCanManageDeadlines

  const getButtonClassName = (disabled: boolean) =>
    `inline-flex items-center justify-center rounded-md border p-1.5 text-sm ${
      disabled
        ? 'cursor-not-allowed border-gray-300 text-gray-400 dark:border-gray-600'
        : 'border-gray-300 hover:bg-gray-100 dark:border-gray-600 dark:hover:bg-gray-800'
    }`

  if (loading && !mentorshipModule) return <LoadingSpinner />

  if (error && isForbiddenGraphQLError(error)) {
    return (
      <ErrorDisplay
        statusCode={403}
        title="Access Denied"
        message="You do not have permission to view this issue."
      />
    )
  }

  if (error) {
    return <ErrorDisplay statusCode={500} title="Error Loading Issue" message={error.message} />
  }

  if (!issue) {
    return (
      <ErrorDisplay
        statusCode={404}
        title="Issue Not Found"
        message="This issue was not found or is not assigned to you."
      />
    )
  }

  const assignees = issue.assignees || []
  const labels = issue.labels || []
  const isAssignee = assignees.some((a) => a.login === currentUserLogin)
  // Mentors can set a deadline on any assigned issue; a mentee can only do
  // so when the module allows it and the issue is assigned only to them.
  // On shared issues the deadline stays visible but read-only for mentees.
  const canEditDeadline = isMentor
    ? assignees.length > 0
    : Boolean(isEnrolledMentee && menteeCanManageDeadlines && isAssignee && assignees.length === 1)
  const isSharedDeadlineLocked = Boolean(
    !isMentor && isEnrolledMentee && menteeCanManageDeadlines && isAssignee && assignees.length > 1
  )

  let issueStatusClass: string
  let issueStatusLabel: string
  if (issue.state === 'open') {
    issueStatusClass = 'bg-[#238636] text-white'
    issueStatusLabel = 'Open'
  } else if (issue.isMerged) {
    issueStatusClass = 'bg-[#8657E5] text-white'
    issueStatusLabel = 'Merged'
  } else {
    issueStatusClass = 'bg-[#DA3633] text-white'
    issueStatusLabel = 'Closed'
  }

  const getAssignButtonTitle = (assigningUser: boolean) => {
    let title: string
    if (!issueId) {
      title = 'Loading issue…'
    } else if (assigningUser) {
      title = 'Assigning…'
    } else {
      title = 'Assign to this user'
    }
    return title
  }

  return (
    <BreadcrumbStyleProvider className="bg-white dark:bg-[#212529]">
      <div className="min-h-screen bg-white p-8 text-gray-700 dark:bg-[#212529] dark:text-gray-300">
        <div className="mx-auto max-w-5xl">
          <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 flex-1">
              <h1 className="text-2xl font-bold sm:text-3xl">
                <span className="break-words">{issue.title}</span>
              </h1>
              <div className="mt-1 flex items-center gap-2 text-sm text-gray-500">
                <span>
                  {issue.organizationName}/{issue.repositoryName} • #{issue.number}
                </span>
                <span
                  className={`inline-flex items-center rounded-lg px-2 py-0.5 text-xs font-medium ${issueStatusClass}`}
                >
                  {issueStatusLabel}
                </span>
              </div>
            </div>
            <ActionButton url={issue.url}>
              <FaLink className="mr-2 inline-block" /> View on GitHub
            </ActionButton>
          </div>

          <SecondaryCard title={<AnchorTitle title="Description" />}>
            <div className="prose dark:prose-invert line-clamp-[15] max-w-none">
              <Markdown content={issue.body || 'No description.'} />
            </div>
          </SecondaryCard>

          <SecondaryCard title={<AnchorTitle title="Task Timeline" />}>
            <div className="space-y-4 text-sm text-gray-700 dark:text-gray-300">
              <div>
                <span className="font-medium">Assigned:</span>{' '}
                <span>
                  {mentorshipModule?.taskAssignedAt
                    ? new Date(mentorshipModule.taskAssignedAt).toLocaleDateString()
                    : 'Not assigned'}
                </span>
              </div>

              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center">
                  <span className="font-medium">Deadline: </span>
                  {isEditingDeadline && canEditDeadline ? (
                    <div className="inline-flex items-center gap-2">
                      <input
                        type="date"
                        value={deadlineInput}
                        onChange={async (e) => {
                          const newValue = e.target.value
                          setDeadlineInput(newValue)

                          if (!settingDeadline && !clearingDeadline && issueId) {
                            if (newValue) {
                              const [year, month, day] = newValue.split('-').map(Number)
                              const utcEndOfDay = new Date(
                                Date.UTC(year, month - 1, day, 23, 59, 59, 999)
                              )
                              const iso = utcEndOfDay.toISOString()

                              await setTaskDeadlineMutation({
                                variables: {
                                  programKey,
                                  moduleKey,
                                  issueId,
                                  deadlineAt: iso,
                                },
                              })
                            } else if (isMentor) {
                              // Clearing a deadline is a mentor-only action.
                              await clearTaskDeadlineMutation({
                                variables: {
                                  programKey,
                                  moduleKey,
                                  issueId,
                                },
                              })
                            }
                          }
                        }}
                        min={
                          moduleStartedAt
                            ? new Date(moduleStartedAt).toISOString().slice(0, 10)
                            : undefined
                        }
                        max={
                          moduleEndedAt
                            ? new Date(moduleEndedAt).toISOString().slice(0, 10)
                            : undefined
                        }
                        className="h-8 rounded border border-gray-300 px-2 dark:border-gray-600"
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      disabled={!canEditDeadline}
                      onClick={() => {
                        setDeadlineInput(
                          taskDeadline ? new Date(taskDeadline).toISOString().slice(0, 10) : ''
                        )
                        setIsEditingDeadline(true)
                      }}
                      className={`inline-flex items-center gap-2 rounded px-2 py-1 text-left transition-colors ${
                        canEditDeadline
                          ? 'cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-800'
                          : 'cursor-not-allowed font-medium'
                      }`}
                    >
                      {(() => {
                        const { text, color } = formatDeadline(taskDeadline, issue.state === 'open')
                        return <span className={`font-normal ${color}`}>{text}</span>
                      })()}
                    </button>
                  )}
                </div>
                {isSharedDeadlineLocked && (
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    This issue has multiple assignees, so only a mentor can change its deadline.
                  </p>
                )}
              </div>
            </div>
          </SecondaryCard>

          <div className="mb-8 rounded-lg bg-gray-100 p-6 shadow-md dark:bg-gray-800">
            <h2 className="mb-4 text-2xl font-semibold">
              <div className="flex items-center">
                <div className="flex flex-row items-center gap-2">
                  <FaTags className="mr-2 h-5 w-5" />
                </div>
                <span>Labels</span>
              </div>
            </h2>
            <LabelList entityKey={`issue-${issueId}`} labels={labels} maxVisible={5} />
          </div>

          {assignees.length > 0 && (
            <div className="mb-8 rounded-lg bg-gray-100 p-6 shadow-md dark:bg-gray-800">
              <h2 className="mb-4 text-2xl font-semibold">
                <div className="flex items-center">
                  <div className="flex flex-row items-center gap-2">
                    <HiUserGroup className="mr-2 h-5 w-5" />
                  </div>
                  <span>Assignees</span>
                </div>
              </h2>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                {assignees.map((a) => (
                  <div
                    key={a.id}
                    className="flex items-center justify-between gap-2 rounded-lg bg-gray-200 p-3 dark:bg-gray-700"
                  >
                    <Link
                      href={
                        isMentee
                          ? `https://github.com/${a.login}`
                          : `/my/mentorship/programs/${programKey}/modules/${moduleKey}/mentees/${a.login}`
                      }
                      target={isMentee ? '_blank' : undefined}
                      className="inline-flex items-center gap-2 text-blue-600 hover:underline dark:text-blue-400"
                    >
                      {a.avatarUrl ? (
                        <Image
                          src={a.avatarUrl}
                          alt=""
                          width={32}
                          height={32}
                          className="rounded-full"
                        />
                      ) : (
                        <div className="h-8 w-8 rounded-full bg-gray-400" aria-hidden="true" />
                      )}
                      <span className="text-sm font-medium">{a.login || a.name}</span>
                    </Link>
                    {isMentor && (
                      <button
                        type="button"
                        aria-label={`Unassign @${a.login}`}
                        disabled={!issueId || unassigning}
                        onClick={async () => {
                          await unassignIssue({
                            variables: {
                              programKey,
                              moduleKey,
                              issueId,
                              userLogin: a.login,
                            },
                          })
                        }}
                        className={getButtonClassName(!issueId || unassigning)}
                        title={unassigning ? 'Unassigning…' : `Unassign @${a.login}`}
                      >
                        <FaXmark />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {!isMentee && (
            <SecondaryCard icon={FaCodeBranch} title="Pull Requests">
              <div className="grid grid-cols-1 gap-3">
                {(issue.pullRequests || []).slice(0, visibleCount).map((pr) => (
                  <MentorshipPullRequest key={pr.id} pr={pr} />
                ))}

                {(hasMorePRs ||
                  (issue.pullRequests || []).length > visibleCount ||
                  (visibleCount > limit && (issue.pullRequests || []).length > limit)) && (
                  <div className="mt-4 flex justify-start gap-4">
                    {(hasMorePRs || (issue.pullRequests || []).length > visibleCount) && (
                      <button
                        disabled={isFetchingMore}
                        onClick={() => {
                          if (isFetchingMore) return
                          const currentLength = issue.pullRequests?.length || 0
                          if (hasMorePRs && currentLength < visibleCount + limit) {
                            setIsFetchingMore(true)
                            fetchMore({
                              variables: {
                                programKey,
                                moduleKey,
                                issueId,
                                offset: currentLength,
                                limit,
                              },
                              updateQuery: (prevResult, { fetchMoreResult }) => {
                                if (!fetchMoreResult) return prevResult
                                const newPRs =
                                  fetchMoreResult.managementModule?.issueById?.pullRequests || []
                                if (newPRs.length < limit) setHasMorePRs(false)
                                if (newPRs.length === 0) return prevResult
                                return {
                                  ...prevResult,
                                  managementModule: {
                                    ...prevResult.managementModule!,
                                    issueById: {
                                      ...prevResult.managementModule!.issueById!,
                                      pullRequests: [
                                        ...(prevResult.managementModule?.issueById?.pullRequests ||
                                          []),
                                        ...newPRs,
                                      ],
                                    },
                                  },
                                }
                              },
                            })
                              .catch((err) => handleAppError(err))
                              .finally(() => setIsFetchingMore(false))
                          }
                          setVisibleCount((prev) => prev + limit)
                        }}
                        type="button"
                        className={`flex items-center bg-transparent px-2 py-1 text-blue-400 hover:underline focus-visible:rounded focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500 ${isFetchingMore ? 'cursor-not-allowed opacity-50' : ''}`}
                      >
                        {isFetchingMore ? 'Loading...' : 'Show more'}{' '}
                        <FaChevronDown aria-hidden="true" className="ml-2 text-sm" />
                      </button>
                    )}

                    {visibleCount > limit && (issue.pullRequests || []).length > limit && (
                      <button
                        disabled={isFetchingMore}
                        onClick={() => setVisibleCount(limit)}
                        type="button"
                        className={`flex items-center bg-transparent px-2 py-1 text-blue-400 hover:underline focus-visible:rounded focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500 ${isFetchingMore ? 'cursor-not-allowed opacity-50' : ''}`}
                      >
                        Show less <FaChevronUp aria-hidden="true" className="ml-2 text-sm" />
                      </button>
                    )}
                  </div>
                )}

                {(!issue.pullRequests || issue.pullRequests.length === 0) && (
                  <span className="text-sm text-gray-400">No linked pull requests.</span>
                )}
              </div>
            </SecondaryCard>
          )}

          {isMentor && (
            <div className="rounded-lg bg-gray-100 p-6 shadow-md dark:bg-gray-800">
              <h2 className="mb-4 text-2xl font-semibold">
                <div className="flex items-center">
                  <div className="flex flex-row items-center gap-2">
                    <HiUserGroup className="mr-2 h-5 w-5" />
                  </div>
                  <span>Interested Users</span>
                </div>
              </h2>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                {(mentorshipModule?.interestedUsers || []).map((u) => (
                  <div
                    key={u.id}
                    className="flex items-center justify-between gap-2 rounded-lg bg-gray-200 p-3 dark:bg-gray-700"
                  >
                    <div className="inline-flex items-center gap-2">
                      {u.avatarUrl ? (
                        <Image
                          src={u.avatarUrl}
                          alt=""
                          width={32}
                          height={32}
                          className="rounded-full"
                        />
                      ) : (
                        <div className="h-8 w-8 rounded-full bg-gray-400" aria-hidden="true" />
                      )}
                      <span className="text-sm font-medium">@{u.login}</span>
                    </div>
                    <button
                      type="button"
                      disabled={!issueId || assigning}
                      onClick={async () => {
                        if (!issueId || assigning) return
                        await assignIssue({
                          variables: {
                            programKey,
                            moduleKey,
                            issueId,
                            userLogin: u.login,
                          },
                        })
                      }}
                      className={`${getButtonClassName(!issueId || assigning)} px-3 py-1`}
                      title={getAssignButtonTitle(assigning)}
                    >
                      <FaPlus className="text-gray-500" />
                      <span>Assign</span>
                    </button>
                  </div>
                ))}
                {(mentorshipModule?.interestedUsers || []).length === 0 && (
                  <span className="text-sm text-gray-400">No interested users yet.</span>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </BreadcrumbStyleProvider>
  )
}

export default ModuleIssueDetailsPage
