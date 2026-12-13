'use client'
import { ApolloProvider } from '@apollo/client/react'
import { HeroUIProvider, ToastProvider } from '@heroui/react'
import { useDjangoSession } from 'hooks/useDjangoSession'
import { LOGOUT_ERROR_STORAGE_KEY } from 'hooks/useLogout'
import { SessionProvider } from 'next-auth/react'
import { ThemeProvider as NextThemesProvider } from 'next-themes'
import React, { Suspense, useEffect } from 'react'
import { handleAppError } from 'app/global-error'
import apolloClient from 'utils/helpers/apolloClient'

// <AppInitializer> is a component that initializes the Django session.
// It ensures the session is synced with Django when the app starts.
// AppInitializer is mounted once. Its job is to call useDjangoSession(),
// which syncs the GitHub access token (stored in the NextAuth session) with the Django session.

function AppInitializer() {
  useDjangoSession()

  useEffect(() => {
    try {
      const pendingLogoutError = sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)
      if (pendingLogoutError) {
        sessionStorage.removeItem(LOGOUT_ERROR_STORAGE_KEY)
        handleAppError(new Error(pendingLogoutError))
      }
    } catch {
      // Ignore sessionStorage errors (e.g. restricted storage environments)
    }
  }, [])

  return null
}

export function Providers({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  if (!apolloClient) {
    return (
      <div className="flex min-h-screen items-center justify-center text-red-500">
        Configuration Error: GraphQL Client failed to initialize
      </div>
    )
  }

  return (
    <Suspense>
      <SessionProvider>
        <HeroUIProvider>
          <NextThemesProvider attribute="class" defaultTheme="dark">
            <ToastProvider />
            <ApolloProvider client={apolloClient}>
              <AppInitializer />
              {children}
            </ApolloProvider>
          </NextThemesProvider>
        </HeroUIProvider>
      </SessionProvider>
    </Suspense>
  )
}
