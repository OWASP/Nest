'use client'

import { useLazyQuery } from '@apollo/client/react'
import { useDjangoSession } from 'hooks/useDjangoSession'
import { useLogout } from 'hooks/useLogout'
import Image from 'next/image'
import Link from 'next/link'
import { signIn } from 'next-auth/react'
import { useEffect, useId, useRef, useState } from 'react'
import { FaGithub } from 'react-icons/fa'
import { handleAppError } from 'app/global-error'
import { GetMyCertificateDocument } from 'types/__generated__/certificateQueries.generated'
import { cn } from 'utils/utility'

export default function UserMenu({
  isGitHubAuthEnabled,
  variant = 'header',
}: {
  readonly isGitHubAuthEnabled: boolean
  readonly variant?: 'header' | 'drawer'
}) {
  const { isSyncing, session, status } = useDjangoSession()
  const { logout, isLoggingOut } = useLogout()
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)
  const dropdownId = useId()
  const isProjectLeader = session?.user?.isLeader
  const isChapterLeader = session?.user?.isChapterLeader
  const isAdmin = session?.user?.isAdmin
  const isMentor = session?.user?.isMentor
  const isMentee = session?.user?.isMentee
  const isOwaspStaff = session?.user?.isOwaspStaff
  const canAccessMentorship = isProjectLeader || isAdmin || isMentor || isMentee
  const isDrawer = variant === 'drawer'

  // Refresh on every open so certificates issued or revoked during the session show up.
  const [getMyCertificate, { data: certificateData }] = useLazyQuery(GetMyCertificateDocument, {
    fetchPolicy: 'cache-and-network',
  })
  const hasCertificate =
    !!certificateData?.myCertificates && certificateData.myCertificates.length > 0

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  if (!isGitHubAuthEnabled) return null

  if (isSyncing) {
    if (isDrawer) {
      return (
        <div
          aria-hidden="true"
          className="flex h-10 w-full items-center gap-3 rounded-md bg-[#87a1bc] px-3 dark:bg-slate-900"
        >
          <div className="h-8 w-8 shrink-0 animate-pulse rounded-full bg-gray-300 dark:bg-slate-700" />
          <div className="flex min-w-0 flex-1 flex-col items-start gap-1.5">
            <div className="h-3.5 w-24 animate-pulse rounded-md bg-gray-300 dark:bg-slate-700" />
            <div className="h-3 w-16 animate-pulse rounded-md bg-gray-300 dark:bg-slate-700" />
          </div>
          <div className="h-4 w-4 shrink-0 animate-pulse rounded-sm bg-gray-300 dark:bg-slate-700" />
        </div>
      )
    }
    return (
      <div className="flex h-10 items-center gap-3 rounded-md bg-[#87a1bc] px-2 dark:bg-slate-900">
        <div className="flex h-8 w-8 items-center justify-center">
          <div className="h-8 w-8 animate-pulse rounded-full bg-gray-300 dark:bg-slate-700" />
        </div>
        <div className="hidden flex-col items-start gap-1.5 xl:flex">
          <div className="h-3.5 w-24 animate-pulse rounded-md bg-gray-300 dark:bg-slate-700" />
          <div className="h-3 w-16 animate-pulse rounded-md bg-gray-300 dark:bg-slate-700" />
        </div>
      </div>
    )
  }

  if (status === 'unauthenticated') {
    return (
      <button
        type="button"
        onClick={() => signIn('github', { callbackUrl: '/', prompt: 'login' })}
        className={cn(
          'group relative flex h-10 cursor-pointer items-center justify-center gap-2 rounded-md bg-[#87a1bc] p-4 text-sm font-medium text-black hover:ring-1 hover:ring-[#b0c7de] dark:bg-slate-900 dark:text-white dark:hover:bg-slate-900/90 dark:hover:ring-[#46576b]',
          isDrawer ? 'w-full' : 'px-2 2xl:px-4'
        )}
      >
        <FaGithub className="h-4 w-4" aria-hidden="true" />
        Sign In
      </button>
    )
  }

  const handleLogout = async () => {
    setIsOpen(false)
    try {
      await logout()
    } catch (error) {
      handleAppError(error)
    }
  }

  const userMenuItemClasses =
    'block w-full cursor-pointer px-4 py-2 text-left text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-700 dark:hover:text-white'

  return (
    <div
      ref={dropdownRef}
      className={cn('relative flex items-center', isDrawer ? 'w-full' : 'justify-center')}
    >
      <button
        type="button"
        onClick={() => {
          if (!isOpen && status === 'authenticated') {
            getMyCertificate()
          }
          setIsOpen((prev) => !prev)
        }}
        aria-expanded={isOpen}
        aria-haspopup="true"
        aria-controls={dropdownId}
        aria-label="User menu"
        className={cn(
          'flex cursor-pointer items-center focus:outline-hidden focus-visible:ring-2 focus-visible:ring-white',
          isDrawer
            ? 'h-10 w-full gap-3 rounded-md bg-[#87a1bc] px-3 text-left hover:ring-1 hover:ring-[#b0c7de] dark:bg-slate-900 dark:hover:ring-[#46576b]'
            : 'h-10 w-auto gap-1 rounded-md bg-[#87a1bc] px-2 sm:gap-2 dark:bg-slate-900'
        )}

        disabled={isLoggingOut}
      >
        <div className="h-8 w-8 shrink-0 overflow-hidden rounded-full">
          <Image
            src={session?.user?.image ?? '/default-avatar.png'}
            alt="User avatar"
            width={40}
            height={40}
            className="h-full w-full object-cover"
          />
        </div>
        <div
          className={cn(
            'flex-col items-start leading-tight',
            isDrawer ? 'flex min-w-0 flex-1' : 'hidden xl:flex'
          )}
        >
          <span
            className={cn(
              'truncate text-sm font-semibold text-slate-800 dark:text-slate-200',
              isDrawer ? 'w-full' : 'max-w-32'
            )}
          >
            {session?.user?.name}
          </span>
          <span className="w-full truncate text-xs text-slate-800 dark:text-slate-400">
            @{session?.user?.login ?? session?.user?.email?.split('@')[0]}
          </span>
        </div>
        <svg
          aria-hidden="true"
          focusable="false"
          className={cn(
            'h-4 w-4 shrink-0 text-slate-500 transition-transform dark:text-slate-400',
            isDrawer ? 'block' : 'hidden md:block',
            isOpen && 'rotate-180'
          )}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <div
          id={dropdownId}
          className={cn(
            'absolute z-20 overflow-hidden rounded-md bg-white shadow-lg dark:bg-slate-800',
            isDrawer ? 'bottom-full left-0 mb-2 w-full' : 'top-full right-0 mt-2 w-48'
          )}
        >
          {canAccessMentorship && (
            <Link
              href="/my/mentorship"
              className={userMenuItemClasses}
              onClick={() => setIsOpen(false)}
            >
              My Mentorship
            </Link>
          )}

          {isOwaspStaff && (
            <Link
              href="/projects/dashboard"
              className={userMenuItemClasses}
              onClick={() => setIsOpen(false)}
            >
              Project Health Dashboard
            </Link>
          )}

          {hasCertificate && (
            <Link
              href="/my/certificates"
              className={userMenuItemClasses}
              onClick={() => setIsOpen(false)}
            >
              My Certificates
            </Link>
          )}

          {(isProjectLeader || isChapterLeader) && (
            <Link
              href="/my/certificates/issue"
              className={userMenuItemClasses}
              onClick={() => setIsOpen(false)}
            >
              Issue Certificates
            </Link>
          )}

          <Link href="/settings" className={userMenuItemClasses} onClick={() => setIsOpen(false)}>
            Settings
          </Link>

          <button
            type="button"
            onClick={handleLogout}
            disabled={isLoggingOut}
            className={userMenuItemClasses}
          >
            {isLoggingOut ? 'Signing out...' : 'Sign out'}
          </button>
        </div>
      )}
    </div>
  )
}
