import { useRouter } from 'next/navigation'
import type React from 'react'
import { useEffect, useRef, useState } from 'react'
import { FaExclamationCircle } from 'react-icons/fa'
import { FaCodeFork, FaStar } from 'react-icons/fa6'
import { HiUserGroup } from 'react-icons/hi'
import type { RepositoryCardListProps, RepositoryCardProps } from 'types/project'
import InfoItem from 'components/InfoItem'
import PaginationButtons from 'components/PaginationButtons'
import StatusBadge from 'components/StatusBadge'
import { TruncatedText } from 'components/TruncatedText'

// Each click reveals this many more repositories, the way the pull request lists page.
const REPOSITORIES_PER_PAGE = 8

const RepositoryCard: React.FC<RepositoryCardListProps> = ({
  maxInitialDisplay = 4,
  repositories,
}) => {
  const [visibleCount, setVisibleCount] = useState(maxInitialDisplay)
  const paginationRef = useRef<HTMLDivElement>(null)
  const hasPaged = useRef(false)

  // A different list is a different card, so it starts again at the first four.
  const repositorySignature = (repositories ?? [])
    .map((repository) => `${repository.organization?.login ?? ''}/${repository.key ?? ''}`)
    .join('|')

  useEffect(() => {
    setVisibleCount(maxInitialDisplay)
  }, [repositorySignature, maxInitialDisplay])

  // A button that has nothing left to do unmounts, which drops focus to the document.
  // Put it back on whichever button is still there.
  useEffect(() => {
    if (!hasPaged.current) return
    if (document.activeElement === null || document.activeElement === document.body) {
      paginationRef.current?.querySelector('button')?.focus()
    }
  }, [visibleCount])

  if (!repositories) return null

  const displayedRepositories = repositories.slice(0, visibleCount)

  const showMore = () => {
    hasPaged.current = true
    setVisibleCount((count) => count + REPOSITORIES_PER_PAGE)
  }

  const showLess = () => {
    hasPaged.current = true
    setVisibleCount(maxInitialDisplay)
  }

  return (
    <div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
        {displayedRepositories.map((repository) => {
          return (
            <RepositoryItem
              key={`${repository.organization?.login ?? 'unknown'}-${repository.key}`}
              details={repository}
            />
          )
        })}
      </div>
      <div ref={paginationRef}>
        <PaginationButtons
          isLoading={false}
          onShowLess={showLess}
          onShowMore={showMore}
          showLess={visibleCount > maxInitialDisplay}
          showMore={visibleCount < repositories.length}
        />
      </div>
    </div>
  )
}

const RepositoryItem = ({ details }: { details: RepositoryCardProps }) => {
  const router = useRouter()
  const handleClick = () => {
    router.push(`/organizations/${details.organization?.login}/repositories/${details.key}`)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      handleClick()
    }
  }

  return (
    <div className="flex h-46 w-full flex-col gap-3 rounded-lg border-1 border-gray-200 p-4 shadow-xs ease-in-out hover:shadow-md dark:border-gray-700 dark:bg-gray-800">
      <div className="flex items-start justify-between gap-2">
        <button
          type="button"
          onClick={handleClick}
          onKeyDown={handleKeyDown}
          className="min-w-0 flex-1 cursor-pointer text-start font-semibold text-blue-400 hover:underline focus:rounded focus:outline-2 focus:outline-offset-2 focus:outline-blue-500"
        >
          <TruncatedText text={details?.name} />
        </button>
        {details.isArchived && (
          <div className="flex-shrink-0">
            <StatusBadge status="archived" size="sm" showIcon={false} />
          </div>
        )}
      </div>

      <div className="flex flex-col gap-2 text-sm">
        <InfoItem icon={FaStar} pluralizedName="Stars" unit="Star" value={details.starsCount} />
        <InfoItem icon={FaCodeFork} pluralizedName="Forks" unit="Fork" value={details.forksCount} />
        <InfoItem
          icon={HiUserGroup}
          pluralizedName="Contributors"
          unit="Contributor"
          value={details.contributorsCount}
        />
        <InfoItem
          icon={FaExclamationCircle}
          pluralizedName="Issues"
          unit="Issue"
          value={details.openIssuesCount}
        />
      </div>
    </div>
  )
}

export default RepositoryCard
