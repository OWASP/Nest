'use client'

import { useQuery } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { useDjangoSession } from 'hooks/useDjangoSession'
import { debounce } from 'lodash'
import { useRouter, useSearchParams } from 'next/navigation'
import React, { useEffect, useMemo, useState } from 'react'
import { FaPlus } from 'react-icons/fa6'

import { GetMyProgramsDocument } from 'types/__generated__/programsQueries.generated'

import type { Program } from 'types/mentorship'
import { RECENT_SEARCH_STORAGE_KEYS } from 'utils/searchConstants'
import AccessDeniedDisplay from 'components/AccessDeniedDisplay'
import ActionButton from 'components/ActionButton'
import LoadingSpinner from 'components/LoadingSpinner'
import ProgramCard from 'components/ProgramCard'
import SearchPageLayout from 'components/SearchPageLayout'

const MyMentorshipPage: React.FC = () => {
  const router = useRouter()
  const searchParams = useSearchParams()

  const { isSyncing, session } = useDjangoSession()

  const userName = session?.user?.login
  // Only project leaders create programs; everyone else just browses their list.
  const isProjectLeader = session?.user?.isLeader
  const isAdmin = session?.user?.isAdmin
  const isMentor = session?.user?.isMentor
  const isMentee = session?.user?.isMentee
  const hasNoProgramRole =
    isProjectLeader === false && !isAdmin && isMentor === false && isMentee === false

  const initialQuery = searchParams.get('q') || ''
  const initialPage = Number.parseInt(searchParams.get('page') || '1', 10)

  const [searchQuery, setSearchQuery] = useState(initialQuery)
  const [debouncedQuery, setDebouncedQuery] = useState(initialQuery)
  const [page, setPage] = useState(initialPage)
  const [programs, setPrograms] = useState<Program[]>([])
  const [totalPages, setTotalPages] = useState(1)

  const debounceSearch = useMemo(() => debounce((q) => setDebouncedQuery(q), 400), [])
  const recentSearchStorageKey = userName
    ? `${RECENT_SEARCH_STORAGE_KEYS.myPrograms}:${userName}`
    : undefined

  useEffect(() => {
    debounceSearch(searchQuery)
    return () => debounceSearch.cancel()
  }, [debounceSearch, searchQuery])

  useEffect(() => {
    const params = new URLSearchParams()
    if (searchQuery) params.set('q', searchQuery)
    if (page > 1) params.set('page', String(page))
    const nextUrl = params.toString() ? `?${params}` : globalThis.location.pathname
    if (globalThis.location.search !== `?${params}`) {
      router.push(nextUrl, { scroll: false })
    }
  }, [searchQuery, page, router])

  // One query returns every program the user is associated with (admin, mentor, or
  // mentee), each carrying its own `userRole`. Wait for the backend session sync,
  // otherwise a first-login request would be unauthenticated and return nothing.
  const {
    data: programData,
    loading: loadingPrograms,
    error,
  } = useQuery(GetMyProgramsDocument, {
    variables: { search: debouncedQuery, page, limit: 24 },
    fetchPolicy: 'cache-and-network',
    errorPolicy: 'all',
    skip: isSyncing || hasNoProgramRole,
  })

  useEffect(() => {
    if (programData?.myPrograms) {
      setPrograms(programData.myPrograms.programs)
      setTotalPages(programData.myPrograms.totalPages || 1)
    }
  }, [programData])

  useEffect(() => {
    if (error) {
      addToast({
        title: 'GraphQL Error',
        description: 'Failed to fetch your programs',
        color: 'danger',
        timeout: 3000,
        variant: 'solid',
      })
    }
  }, [error])

  const handleCreate = () => router.push('/my/mentorship/programs/create')

  if (isSyncing || !userName) {
    return <LoadingSpinner />
  }

  if (hasNoProgramRole) {
    return (
      <AccessDeniedDisplay message="Only project leaders, program admins, mentors, or mentees can access this page." />
    )
  }

  return (
    <div className="container mx-auto px-4 py-8 dark:bg-[#212529]">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-gray-600 dark:text-white">My Mentorship</h1>
          <p className="text-gray-600 dark:text-gray-400">Programs you're part of</p>
        </div>
        {isProjectLeader && (
          <ActionButton onClick={handleCreate}>
            <FaPlus className="mr-2" />
            {'Create Program'}
          </ActionButton>
        )}
      </div>

      <SearchPageLayout
        isLoaded={!loadingPrograms}
        totalPages={totalPages}
        currentPage={page}
        storageKey={recentSearchStorageKey}
        onPageChange={(p) => {
          setPage(p)
          globalThis.scrollTo({ top: 0, behavior: 'smooth' })
        }}
        onSearch={(q) => {
          setSearchQuery(q)
          setPage(1)
        }}
        searchQuery={searchQuery}
        searchPlaceholder="Search your programs"
        indexName="my-programs"
        validateQuery={false}
      >
        <div className="mt-16 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3">
          {programs.length === 0 ? (
            <div className="col-span-full flex min-h-[40vh] flex-col items-center justify-center py-12 text-gray-500 dark:text-gray-400">
              <p className="text-lg font-semibold">No programs found</p>
            </div>
          ) : (
            programs.map((p) => (
              <ProgramCard
                accessLevel={p?.userRole === 'admin' ? 'admin' : 'user'}
                isAdmin={p?.userRole === 'admin'}
                key={p.id}
                href={`/my/mentorship/programs/${p.key}`}
                program={p}
              />
            ))
          )}
        </div>
      </SearchPageLayout>
    </div>
  )
}

export default MyMentorshipPage
