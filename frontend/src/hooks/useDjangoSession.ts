import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { useSession, signOut } from 'next-auth/react'
import { useEffect, useRef, useState } from 'react'
import { SyncDjangoSessionDocument } from 'types/__generated__/authQueries.generated'
import { ExtendedSession } from 'types/auth'

const SYNC_STATUS_KEY = 'django_session_synced'

export const useDjangoSession: () => {
  isSyncing: boolean
  session?: ExtendedSession
  status: string
} = () => {
  const { data: session, status, update } = useSession()
  const [syncSession, { loading }] = useMutation(SyncDjangoSessionDocument)
  const [isSyncing, setIsSyncing] = useState(false)
  const isMountedRef = useRef(true)
  const activeTokenRef = useRef<string | null>(null)
  const syncingTokenRef = useRef<string | null>(null)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  useEffect(() => {
    const accessToken = (session as ExtendedSession)?.accessToken ?? null
    activeTokenRef.current = status === 'authenticated' ? accessToken : null

    if (status === 'unauthenticated') {
      sessionStorage.removeItem(SYNC_STATUS_KEY)
      return
    }

    if (
      status !== 'authenticated' ||
      !accessToken ||
      sessionStorage.getItem(SYNC_STATUS_KEY) ||
      syncingTokenRef.current === accessToken
    ) {
      return
    }

    syncingTokenRef.current = accessToken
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

        if (activeTokenRef.current !== token) {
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
          if (activeTokenRef.current === token) {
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
        if (activeTokenRef.current !== token) {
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
        if (syncingTokenRef.current === token) {
          syncingTokenRef.current = null
          if (isMountedRef.current) {
            setIsSyncing(false)
          }
        }
      }
    }

    void performSync(accessToken)
  }, [status, session, syncSession, update])

  return {
    isSyncing: loading || isSyncing || status === 'loading',
    session: session as ExtendedSession,
    status: status,
  }
}
