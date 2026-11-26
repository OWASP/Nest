'use client'
import { useSearchPage } from 'hooks/useSearchPage'
import { useRouter } from 'next/navigation'
import { FaRightToBracket } from 'react-icons/fa6'
import type { Committee } from 'types/committee'
import { RECENT_SEARCH_STORAGE_KEYS } from 'utils/searchConstants'
import { getFilteredIcons, handleSocialUrls } from 'utils/utility'
import Card from 'components/Card'
import SearchPageLayout from 'components/SearchPageLayout'
import SubscribeButton from 'components/SubscribeButton'

const CommitteesPage = () => {
  const {
    items: committees,
    isLoaded,
    currentPage,
    totalPages,
    searchQuery,
    handleSearch,
    handlePageChange,
  } = useSearchPage<Committee>({
    indexName: 'committees',
    pageTitle: 'OWASP Committees',
  })
  const router = useRouter()
  const renderCommitteeCard = (committee: Committee) => {
    const params: string[] = ['updatedAt']
    const filteredIcons = getFilteredIcons(committee, params)
    const formattedUrls = handleSocialUrls(committee.relatedUrls)
    const handleButtonClick = () => {
      router.push(`/committees/${committee.key}`)
    }

    const submitButton = {
      label: 'View Details',
      icon: <FaRightToBracket className="h-4 w-4" />,
      onclick: handleButtonClick,
    }

    return (
      <Card
        button={submitButton}
        cardKey={committee.key}
        extraAction={
          committee.objectID ? (
            <SubscribeButton
              entityType="committee"
              entityId={String(committee.objectID)}
              entityName={committee.name}
            />
          ) : undefined
        }
        icons={filteredIcons}
        key={committee.key}
        social={formattedUrls}
        summary={committee.summary ?? ''}
        title={committee.name}
        tooltipLabel={`Learn more about ${committee.name}`}
        topContributors={committee.topContributors}
        url={`/committees/${committee.key}`}
      />
    )
  }

  return (
    <SearchPageLayout
      currentPage={currentPage}
      storageKey={RECENT_SEARCH_STORAGE_KEYS.committees}
      empty="No committees found"
      indexName="committees"
      isLoaded={isLoaded}
      onPageChange={handlePageChange}
      onSearch={handleSearch}
      searchPlaceholder="Search for committees..."
      searchQuery={searchQuery}
      totalPages={totalPages}
    >
      {committees?.map(renderCommitteeCard)}
    </SearchPageLayout>
  )
}

export default CommitteesPage
