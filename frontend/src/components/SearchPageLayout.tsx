import { Skeleton } from '@heroui/skeleton'
import React, { useCallback, useEffect, useState } from 'react'
import Pagination from 'components/Pagination'
import SearchBar from 'components/Search'
import SkeletonBase from 'components/SkeletonsBase'
import { isValidSearchQuery } from 'utils/helpers/searchHelpers'
interface SearchPageLayoutProps {
  isLoaded: boolean
  totalPages: number
  currentPage: number
  searchQuery: string
  storageKey?: string

  onSearch: (query: string) => void

  onPageChange: (page: number) => void
  searchPlaceholder: string
  empty?: string
  indexName: string
  loadingImageUrl?: string
  children?: React.ReactNode
  filterChildren?: React.ReactNode
  sortChildren?: React.ReactNode
  inlineSort?: boolean
  validateQuery?: boolean
}

const SearchPageLayout = ({
  isLoaded,
  totalPages,
  currentPage,
  searchQuery,
  storageKey,
  onSearch,
  onPageChange,
  searchPlaceholder,
  empty,
  indexName,
  loadingImageUrl = '/img/spinner_light.png',
  filterChildren,
  sortChildren,
  inlineSort = false,
  validateQuery = true,
  children,
}: SearchPageLayoutProps) => {
  const [isFirstLoad, setIsFirstLoad] = useState<boolean>(true)
  const [isSearchQueryInvalid, setIsSearchQueryInvalid] = useState(false)
  const handleSearch = useCallback(
    (query: string) => {
      setIsSearchQueryInvalid(false)
      onSearch(query)
    },
    [onSearch]
  )

  useEffect(() => {
    if (isLoaded && isFirstLoad) {
      setIsFirstLoad(false)
    }
  }, [isLoaded, isFirstLoad])

  let searchBarClassName = ''
  if (inlineSort && filterChildren) {
    // Square corners only on md+ (unified bar); keep rounded-lg on small screens
    searchBarClassName = 'md:rounded-none'
  } else if (inlineSort) {
    searchBarClassName = 'md:rounded-r-none'
  }

  const trimmed = searchQuery.trim()
  const isUrlQueryInvalid =
    validateQuery && Boolean(trimmed) && !isValidSearchQuery(searchQuery.normalize('NFC'))
  const showInvalidState = isSearchQueryInvalid || isUrlQueryInvalid

  return (
    <div className="text-text flex min-h-screen w-full flex-col items-center justify-normal p-5">
      <div
        className={`flex w-full flex-col md:flex-row ${
          inlineSort ? 'md:items-start' : 'md:items-center'
        } md:justify-center ${inlineSort ? 'md:gap-0' : 'md:gap-2'}`}
      >
        {filterChildren &&
          (isFirstLoad ? (
            <Skeleton
              className={`hidden h-12 w-60 shrink-0 md:block ${inlineSort ? 'rounded-l-lg rounded-r-none md:mt-4' : 'rounded-lg'}`}
              aria-hidden="true"
            />
          ) : (
            <div
              className={`hidden shrink-0 md:block md:w-fit ${inlineSort ? 'md:mt-4 [&>div]:rounded-r-none md:[&>div]:border-r-0' : ''}`}
            >
              {filterChildren}
            </div>
          ))}
        <div className="flex w-full justify-center md:w-[28rem] md:shrink-0">
          <SearchBar
            storageKey={storageKey}
            validateQuery={validateQuery}
            isLoaded={!isFirstLoad}
            onSearch={handleSearch}
            onInvalidQueryChange={setIsSearchQueryInvalid}
            placeholder={searchPlaceholder}
            initialValue={searchQuery}
            className={searchBarClassName}
          />
        </div>
        {inlineSort &&
          sortChildren &&
          (isFirstLoad ? (
            <div className="hidden shrink-0 md:mt-4 md:flex md:w-fit md:items-center">
              <Skeleton className="h-12 w-48 rounded-none" aria-hidden="true" />
            </div>
          ) : (
            <div className="hidden shrink-0 md:mt-4 md:flex md:w-fit [&>div>div:first-child]:rounded-l-none">
              {sortChildren}
            </div>
          ))}
      </div>

      {/* Mobile layout — max-w-md matches SearchBar so stacked controls align with search */}
      {(filterChildren || (inlineSort && sortChildren)) && (
        <div
          className={`mx-auto my-4 flex w-full max-w-md items-stretch md:hidden ${
            inlineSort ? 'gap-0' : 'justify-between gap-4'
          }`}
        >
          {filterChildren &&
            (isFirstLoad ? (
              <Skeleton
                className={`h-12 min-w-0 flex-1 ${inlineSort ? 'rounded-l-lg rounded-r-none' : 'max-w-40 rounded-lg'}`}
                aria-hidden="true"
              />
            ) : (
              <div
                className={`min-w-0 ${inlineSort && sortChildren ? 'flex-1' : 'max-w-40'} ${inlineSort ? '[&>div]:rounded-r-none' : ''}`}
              >
                {filterChildren}
              </div>
            ))}
          {inlineSort &&
            sortChildren &&
            (isFirstLoad ? (
              <Skeleton className="h-12 min-w-0 flex-1 rounded-none" aria-hidden="true" />
            ) : (
              <div className="min-w-0 flex-1 [&>div>div:first-child]:rounded-l-none">
                {sortChildren}
              </div>
            ))}
        </div>
      )}
      {isLoaded ? (
        <>
          <div>
            {!inlineSort && sortChildren && totalPages !== 0 && (
              // SearchBar has no vertical padding below md, so the sort row adds its own gap
              <div className="mt-4 flex justify-end md:mt-0" data-testid="sort-below">
                {sortChildren}
              </div>
            )}
            {!showInvalidState && totalPages === 0 && (
              <div className="text m-4 text-xl dark:text-white">{empty}</div>
            )}
            {!showInvalidState && children}
          </div>
          {!showInvalidState && totalPages > 1 && (
            <Pagination
              currentPage={currentPage}
              totalPages={totalPages}
              onPageChange={onPageChange}
              isLoaded={isLoaded}
            />
          )}
        </>
      ) : (
        <>
          {!inlineSort && sortChildren && (
            // Placeholder for the sort row: full width on mobile, left-aligned with the cards on md+
            <div
              className="mt-4 flex w-full md:mt-0 md:max-w-6xl"
              data-testid="sort-below-skeleton"
            >
              <Skeleton className="h-12 w-full rounded-lg md:w-36" aria-hidden="true" />
            </div>
          )}
          <SkeletonBase indexName={indexName} loadingImageUrl={loadingImageUrl} />
        </>
      )}
    </div>
  )
}

export default SearchPageLayout
