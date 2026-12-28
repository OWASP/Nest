import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { useSession, signOut } from 'next-auth/react'
import { useEffect, useRef, useState } from 'react'
import { SyncDjangoSessionDocument } from 'types/__generated__/authQueries.generated'
import { ExtendedSession } from 'types/auth'

const SYNC_STATUS_KEY = 'django_session_synced'

let activeToken: string | null = null
let inFlightSync: Promise<void> | null = null
let inFlightToken: string | null = null
let syncedToken: string | null = null

const isTokenSynced = (token: string): boolean =>
  Boolean(sessionStorage.getItem(SYNC_STATUS_KEY)) &&
  (syncedToken === null || syncedToken === token)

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

    if (isTokenSynced(accessToken)) {
      return
    }

    if (inFlightSync !== null) {
      setIsSyncing(true)
      const pendingSync = inFlightSync
      const pendingToken = inFlightToken
      void pendingSync.finally(() => {
        if (!isMountedRef.current) {
          return
        }
        const shouldFollowUp =
          activeToken !== null &&
          activeToken !== pendingToken &&
          !isTokenSynced(activeToken) &&
          inFlightSync === null
        if (shouldFollowUp) {
          setSyncCycle((cycle) => cycle + 1)
        } else if (inFlightSync === null) {
          setIsSyncing(false)
        }
      })
      return
    }

    setIsSyncing(true)

    const performSync = async (token: string) => {
      try {
        if (activeToken !== token) {
          return
        }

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
          const updatedSession = await update({
            user: {
              ...session.user,
              isOwaspStaff: githubAuth.user?.isOwaspStaff,
            },
          })
          if (updatedSession && activeToken === token) {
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
          inFlightToken = null
        }
        if (isMountedRef.current) {
          const shouldFollowUp =
            activeToken !== null && activeToken !== token && !isTokenSynced(activeToken)
          if (shouldFollowUp) {
            setSyncCycle((cycle) => cycle + 1)
          } else {
            setIsSyncing(false)
          }
        }
      }
    }

    syncedToken = null
    sessionStorage.removeItem(SYNC_STATUS_KEY)
    inFlightToken = accessToken
    const syncPromise = Promise.resolve().then(() => performSync(accessToken))
    inFlightSync = syncPromise
  }, [status, session, syncSession, update, syncCycle])

  return {
    isSyncing: loading || isSyncing || status === 'loading',
    session: session as ExtendedSession,
    status: status,
  }
}
