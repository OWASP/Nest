import { useMutation } from '@apollo/client/react'
import { signOut } from 'next-auth/react'
import { useState } from 'react'
import { LogoutDjangoDocument } from 'types/__generated__/authQueries.generated'

// Handles logout:
// 1) calls Django logout mutation (invalidates session cookie),
// 2) signs the user out of NextAuth (clears JWT & redirects),
// 3) clears Apollo cache so no user data lingers in memory.

export const LOGOUT_ERROR_STORAGE_KEY = 'logout_error_message'

export const useLogout = () => {
  const [logoutUser, { loading, client }] = useMutation(LogoutDjangoDocument)
  const [isLoggingOut, setIsLoggingOut] = useState(false)

  const handleLogout = async () => {
    setIsLoggingOut(true)
    try {
      await logoutUser() // Removes Django session cookie
      await signOut({ callbackUrl: '/' }) // Removes NextAuth session (JWT)
      await client.clearStore() // Removes Apollo cache
    } catch (error) {
      const logoutError = new Error(
        'Logout failed: ' + (error instanceof Error ? error.message : String(error)),
        { cause: error }
      )
      let persisted = false
      try {
        sessionStorage.setItem(LOGOUT_ERROR_STORAGE_KEY, logoutError.message)
        persisted = true
      } catch {
        // Ignore sessionStorage errors (e.g. restricted storage environments)
      }
      try {
        await signOut({ callbackUrl: '/' })
      } catch (signOutError) {
        if (persisted) {
          try {
            sessionStorage.removeItem(LOGOUT_ERROR_STORAGE_KEY)
          } catch {
            // Ignore sessionStorage errors
          }
        }
        throw signOutError
      }
      if (!persisted) {
        throw logoutError
      }
    } finally {
      setIsLoggingOut(false)
    }
  }

  return { logout: handleLogout, isLoggingOut: loading || isLoggingOut }
}
