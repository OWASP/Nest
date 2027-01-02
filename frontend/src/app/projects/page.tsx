'use client'
import { useSearchPage } from 'hooks/useSearchPage'
import { useRouter } from 'next/navigation'
import { FaRightToBracket } from 'react-icons/fa6'
import type { Project } from 'types/project'
import { level } from 'utils/data'
import { RECENT_SEARCH_STORAGE_KEYS } from 'utils/searchConstants'
import { sortOptionsProject } from 'utils/sortingOptions'
import { getFilteredIcons } from 'utils/utility'
import Card from 'components/Card'
import SearchPageLayout from 'components/SearchPageLayout'
import SortBy from 'components/SortBy'
import SubscribeButton from 'components/SubscribeButton'

const ProjectsPage = () => {
  const {
    items: projects,
    isLoaded,
    currentPage,
    totalPages,
    searchQuery,
    sortBy,
    order,
    handleSearch,
    handlePageChange,
    handleSortChange,
    handleOrderChange,
  } = useSearchPage<Project>({
    indexName: 'projects',
    pageTitle: 'OWASP Projects',
    defaultSortBy: 'default',
    defaultOrder: 'desc',
  })

  const router = useRouter()
  const renderProjectCard = (project: Project) => {
    const params: string[] = [
      'forksCount',
      'starsCount',
      'contributorsCount',
      'openIssuesCount',
      'openPullRequestsCount',
      'updatedAt',
    ]
    const filteredIcons = getFilteredIcons(project, params)
    const handleButtonClick = () => {
      router.push(`/projects/${project.key}`)
    }

    const submitButton = {
      label: 'View Details',
      icon: <FaRightToBracket className="h-4 w-4" />,
      onclick: handleButtonClick,
    }

    return (
      <Card
        button={submitButton}
        cardKey={project.key ?? ''}
        extraAction={
          project.objectID ? (
            <SubscribeButton
              entityType="project"
              entityId={String(project.objectID)}
              entityName={project.name}
            />
          ) : undefined
        }
        icons={filteredIcons}
        key={project.key ?? project.name}
        level={level[`${project.level as keyof typeof level}`]}
        summary={project.summary ?? ''}
        title={project.name}
        topContributors={project.topContributors}
        url={`/projects/${project.key}`}
      />
    )
  }

  return (
    <SearchPageLayout
      currentPage={currentPage}
      storageKey={RECENT_SEARCH_STORAGE_KEYS.projects}
      empty="No projects found"
      indexName="projects"
      isLoaded={isLoaded}
      onPageChange={handlePageChange}
      onSearch={handleSearch}
      searchPlaceholder="Search for projects..."
      searchQuery={searchQuery}
      sortChildren={
        <SortBy
          onOrderChange={handleOrderChange}
          onSortChange={handleSortChange}
          selectedOrder={order}
          selectedSortOption={sortBy}
          sortOptions={sortOptionsProject}
        />
      }
      totalPages={totalPages}
    >
      {projects?.filter((project) => project.isActive).map(renderProjectCard)}
    </SearchPageLayout>
  )
}

export default ProjectsPage
