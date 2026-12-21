import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { useSession, signOut } from 'next-auth/react'
import { useEffect, useRef, useState } from 'react'
import { SyncDjangoSessionDocument } from 'types/__generated__/authQueries.generated'
import { ExtendedSession } from 'types/auth'

const SYNC_STATUS_KEY = 'django_session_synced'

let activeToken: string | null = null
let inFlightSync: Promise<void> | null = null
let syncedToken: string | null = null

export const useDjangoSession: () => {
  isSyncing: boolean
  session?: ExtendedSession
  status: string
} = () => {
  const { data: session, status, update } = useSession()
  const [syncSession, { loading }] = useMutation(SyncDjangoSessionDocument)
  const [isSyncing, setIsSyncing] = useState(false)
  const [syncCycle, setSyncCycle] = useState(0)
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  useEffect(() => {
    const accessToken = (session as ExtendedSession)?.accessToken ?? null

    if (status === 'unauthenticated') {
      activeToken = null
      syncedToken = null
      sessionStorage.removeItem(SYNC_STATUS_KEY)
      return
    }

    if (status !== 'authenticated' || !accessToken) {
      return
    }

    activeToken = accessToken

    const isAlreadySynced =
      Boolean(sessionStorage.getItem(SYNC_STATUS_KEY)) &&
      (syncedToken === null || syncedToken === accessToken)

    if (isAlreadySynced) {
      return
    }

    if (inFlightSync !== null) {
      setIsSyncing(true)
      const pendingSync = inFlightSync
      void pendingSync.finally(() => {
        if (!isMountedRef.current) {
          return
        }
        const needsFollowUp =
          Boolean(activeToken) &&
          (!sessionStorage.getItem(SYNC_STATUS_KEY) ||
            (syncedToken !== null && syncedToken !== activeToken))
        if (needsFollowUp && inFlightSync === null) {
          setSyncCycle((cycle) => cycle + 1)
        } else {
          setIsSyncing(false)
        }
      })
      return
    }

    setIsSyncing(true)

    const performSync = async (token: string) => {
      try {
        // The backend response contains a backend session cookie if successful.
        // The cookie name is set in SESSION_COOKIE_NAME of backend/src/settings/base.py.
        const response = await syncSession({
          variables: {
            accessToken: token,
          },
        })

        if (activeToken !== token) {
          return
        }

        const githubAuth = response?.data?.githubAuth
        if (githubAuth?.ok) {
          await update({
            user: {
              ...session.user,
              isOwaspStaff: githubAuth.user?.isOwaspStaff,
            },
          })
          if (activeToken === token) {
            syncedToken = token
            sessionStorage.setItem(SYNC_STATUS_KEY, 'true')
          }
        } else {
          addToast({
            color: 'danger',
            description: githubAuth?.message,
            shouldShowTimeoutProgress: true,
            timeout: 4000,
            title: 'Authentication Failed',
            variant: 'bordered',
          })
          try {
            await signOut() // Invalidate Next.js session if not ok.
          } catch {
            // Prevent unhandled promise rejection if signOut fails; failure toast is already shown.
          }
        }
      } catch {
        if (activeToken !== token) {
          return
        }
        addToast({
          color: 'danger',
          description: 'Failed to sign in with GitHub',
          shouldShowTimeoutProgress: true,
          timeout: 4000,
          title: 'Authentication Failed',
          variant: 'bordered',
        })
      } finally {
        if (inFlightSync === syncPromise) {
          inFlightSync = null
        }
        if (isMountedRef.current) {
          if (activeToken && activeToken !== token) {
            setSyncCycle((cycle) => cycle + 1)
          } else {
            setIsSyncing(false)
          }
        }
      }
    }

    const syncPromise = performSync(accessToken)
    inFlightSync = syncPromise
  }, [status, session, syncSession, update, syncCycle])

  return {
    isSyncing: loading || isSyncing || status === 'loading',
    session: session as ExtendedSession,
    status: status,
  }
}
