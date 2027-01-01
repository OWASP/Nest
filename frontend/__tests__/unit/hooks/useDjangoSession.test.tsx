import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { act, renderHook, waitFor } from '@testing-library/react'
import { useDjangoSession } from 'hooks/useDjangoSession'
import { signOut, useSession } from 'next-auth/react'
import React from 'react'

jest.mock('@apollo/client/react', () => ({
  useMutation: jest.fn(),
}))

jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

jest.mock('next-auth/react', () => ({
  signOut: jest.fn(),
  useSession: jest.fn(),
}))

const SYNC_STATUS_KEY = 'django_session_synced'

const createDeferred = <T,>() => {
  let resolve!: (value: T | PromiseLike<T>) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('useDjangoSession', () => {
  const mockUseMutation = useMutation as jest.Mock
  const mockUseSession = useSession as jest.Mock
  const mockSignOut = signOut as jest.Mock
  const mockAddToast = addToast as jest.Mock
  let mockSyncSession: jest.Mock
  let mockUpdate: jest.Mock

  beforeEach(() => {
    jest.clearAllMocks()
    sessionStorage.clear()
    mockSyncSession = jest.fn()
    mockUpdate = jest.fn().mockResolvedValue({ user: { name: 'Test User' } })
    mockSignOut.mockResolvedValue(undefined)
    mockUseMutation.mockReturnValue([mockSyncSession, { loading: false }])
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-123',
        expires: '2099-01-01T00:00:00.000Z',
        user: { name: 'Test User', email: 'test@example.com', login: 'testuser' },
      },
      status: 'authenticated',
      update: mockUpdate,
    })
  })

  it('clears sync status from sessionStorage when unauthenticated', () => {
    sessionStorage.setItem(SYNC_STATUS_KEY, 'true')
    mockUseSession.mockReturnValue({
      data: null,
      status: 'unauthenticated',
      update: mockUpdate,
    })

    const { result } = renderHook(() => useDjangoSession())

    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()
    expect(mockSyncSession).not.toHaveBeenCalled()
    expect(result.current.isSyncing).toBe(false)
  })

  it('reports isSyncing while NextAuth session is loading', () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: 'loading',
      update: mockUpdate,
    })

    const { result } = renderHook(() => useDjangoSession())

    expect(result.current.isSyncing).toBe(true)
    expect(mockSyncSession).not.toHaveBeenCalled()
  })

  it('skips sync when already synced or accessToken is missing', () => {
    sessionStorage.setItem(SYNC_STATUS_KEY, 'true')
    renderHook(() => useDjangoSession())
    expect(mockSyncSession).not.toHaveBeenCalled()

    sessionStorage.clear()
    mockUseSession.mockReturnValue({
      data: { expires: '2099-01-01T00:00:00.000Z', user: { name: 'Test User' } },
      status: 'authenticated',
      update: mockUpdate,
    })
    renderHook(() => useDjangoSession())
    expect(mockSyncSession).not.toHaveBeenCalled()
  })

  it('syncs Django session, awaits update before finishing, and stores sync status', async () => {
    const updateDeferred = createDeferred<{ user: { name: string } }>()
    mockUpdate.mockReturnValueOnce(updateDeferred.promise)
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: true,
          user: { isOwaspStaff: true },
        },
      },
    })

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockUpdate).toHaveBeenCalledWith({
        user: {
          name: 'Test User',
          email: 'test@example.com',
          login: 'testuser',
          isOwaspStaff: true,
        },
      })
    })

    expect(result.current.isSyncing).toBe(true)
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()

    await act(async () => {
      updateDeferred.resolve({ user: { name: 'Test User' } })
      await updateDeferred.promise
    })

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')
    expect(mockSyncSession).toHaveBeenCalledWith({
      variables: { accessToken: 'gh-token-123' },
    })
  })

  it('catches update() rejection without unhandled rejection and shows failure toast', async () => {
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: true,
          user: { isOwaspStaff: false },
        },
      },
    })
    mockUpdate.mockRejectedValueOnce(new Error('NextAuth session update failed'))

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockAddToast).toHaveBeenCalledWith({
        color: 'danger',
        description: 'Failed to sign in with GitHub',
        shouldShowTimeoutProgress: true,
        timeout: 4000,
        title: 'Authentication Failed',
        variant: 'bordered',
      })
    })

    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()
    expect(result.current.isSyncing).toBe(false)
  })

  it('shows failure toast and calls signOut when githubAuth is not ok', async () => {
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: false,
          message: 'Verified primary email is required',
        },
      },
    })

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockSignOut).toHaveBeenCalledTimes(1)
    })

    expect(mockAddToast).toHaveBeenCalledTimes(1)
    expect(mockAddToast).toHaveBeenCalledWith({
      color: 'danger',
      description: 'Verified primary email is required',
      shouldShowTimeoutProgress: true,
      timeout: 4000,
      title: 'Authentication Failed',
      variant: 'bordered',
    })
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()
    expect(result.current.isSyncing).toBe(false)
  })

  it('catches signOut() rejection cleanly without duplicate toasts', async () => {
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: false,
          message: 'Invalid token',
        },
      },
    })
    mockSignOut.mockRejectedValueOnce(new Error('Network error during signOut'))

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })

    expect(mockSignOut).toHaveBeenCalledTimes(1)
    expect(mockAddToast).toHaveBeenCalledTimes(1)
    expect(mockAddToast).toHaveBeenCalledWith(
      expect.objectContaining({
        description: 'Invalid token',
        title: 'Authentication Failed',
      })
    )
  })

  it('handles syncSession rejection gracefully', async () => {
    mockSyncSession.mockRejectedValueOnce(new Error('GraphQL error'))

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })

    expect(mockAddToast).toHaveBeenCalledWith({
      color: 'danger',
      description: 'Failed to sign in with GitHub',
      shouldShowTimeoutProgress: true,
      timeout: 4000,
      title: 'Authentication Failed',
      variant: 'bordered',
    })
  })

  it('prevents duplicate concurrent syncSession calls across re-renders', async () => {
    const syncDeferred = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession.mockReturnValue(syncDeferred.promise)

    const { rerender, result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(1)
    })

    // Simulate dependency changes (new session and update references) while sync is still in flight.
    const nextUpdate = jest.fn().mockResolvedValue({ user: { name: 'Test User' } })
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-123',
        expires: '2099-01-01T00:00:00.000Z',
        user: { name: 'Test User', email: 'test@example.com', login: 'testuser' },
      },
      status: 'authenticated',
      update: nextUpdate,
    })

    rerender()

    expect(mockSyncSession).toHaveBeenCalledTimes(1)

    await act(async () => {
      syncDeferred.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
      })
      await syncDeferred.promise
    })

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(mockSyncSession).toHaveBeenCalledTimes(1)
  })

  it('does not mark session synced when update() resolves to null', async () => {
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: true,
          user: { isOwaspStaff: true },
        },
      },
    })
    mockUpdate.mockResolvedValueOnce(null)

    const { result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockUpdate).toHaveBeenCalledTimes(1)
    })
    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })

    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()
  })

  it('does not retry a failed shared sync from follower instances for the same token', async () => {
    const syncDeferred = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession.mockReturnValueOnce(syncDeferred.promise)

    const first = renderHook(() => useDjangoSession())
    const second = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(1)
    })

    await act(async () => {
      syncDeferred.reject(new Error('Network error'))
      await Promise.resolve()
    })

    await waitFor(() => {
      expect(first.result.current.isSyncing).toBe(false)
      expect(second.result.current.isSyncing).toBe(false)
    })

    expect(mockSyncSession).toHaveBeenCalledTimes(1)
    expect(mockAddToast).toHaveBeenCalledTimes(1)
  })

  it('preserves active token across loading status during update() without re-syncing', async () => {
    const updateDeferred = createDeferred<{ user: { name: string } }>()
    mockUpdate.mockReturnValueOnce(updateDeferred.promise)
    mockSyncSession.mockResolvedValueOnce({
      data: {
        githubAuth: {
          ok: true,
          user: { isOwaspStaff: true },
        },
      },
    })

    const { rerender, result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockUpdate).toHaveBeenCalledTimes(1)
    })

    // NextAuth transitions useSession to 'loading' while update() is in flight.
    mockUseSession.mockReturnValue({
      data: null,
      status: 'loading',
      update: mockUpdate,
    })
    rerender()
    expect(result.current.isSyncing).toBe(true)

    await act(async () => {
      updateDeferred.resolve({ user: { name: 'Test User' } })
      await updateDeferred.promise
    })

    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')

    // NextAuth returns to 'authenticated' with the updated session.
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-123',
        expires: '2099-01-01T00:00:00.000Z',
        user: {
          name: 'Test User',
          email: 'test@example.com',
          login: 'testuser',
          isOwaspStaff: true,
        },
      },
      status: 'authenticated',
      update: mockUpdate,
    })
    rerender()

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(mockSyncSession).toHaveBeenCalledTimes(1)
  })

  it('deduplicates concurrent syncs across multiple mounted useDjangoSession instances', async () => {
    const syncDeferred = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession.mockReturnValue(syncDeferred.promise)

    const first = renderHook(() => useDjangoSession())
    const second = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(1)
    })
    expect(first.result.current.isSyncing).toBe(true)
    expect(second.result.current.isSyncing).toBe(true)

    await act(async () => {
      syncDeferred.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
      })
      await syncDeferred.promise
    })

    await waitFor(() => {
      expect(first.result.current.isSyncing).toBe(false)
      expect(second.result.current.isSyncing).toBe(false)
    })
    expect(mockSyncSession).toHaveBeenCalledTimes(1)
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')
  })

  it('serializes sync when accessToken changes while an earlier sync is in flight', async () => {
    const firstSync = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    const secondSync = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession.mockReturnValueOnce(firstSync.promise).mockReturnValueOnce(secondSync.promise)

    const { rerender, result } = renderHook(() => useDjangoSession())

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(1)
    })
    expect(mockSyncSession).toHaveBeenLastCalledWith({
      variables: { accessToken: 'gh-token-123' },
    })

    // Access token rotates before the first sync finishes: must wait until first sync settles.
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-456',
        expires: '2099-01-01T00:00:00.000Z',
        user: { name: 'Test User', email: 'test@example.com', login: 'testuser' },
      },
      status: 'authenticated',
      update: mockUpdate,
    })

    rerender()

    expect(mockSyncSession).toHaveBeenCalledTimes(1)

    // Stale first sync resolves — must be ignored and then trigger serialized sync for new token.
    await act(async () => {
      firstSync.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
      })
      await firstSync.promise
    })

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(2)
    })
    expect(mockSyncSession).toHaveBeenLastCalledWith({
      variables: { accessToken: 'gh-token-456' },
    })
    expect(mockUpdate).not.toHaveBeenCalled()
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()
    expect(result.current.isSyncing).toBe(true)

    // Second sync resolves — updates session and marks synced.
    await act(async () => {
      secondSync.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: true } } },
      })
      await secondSync.promise
    })

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(mockUpdate).toHaveBeenCalledTimes(1)
    expect(mockUpdate).toHaveBeenCalledWith({
      user: {
        name: 'Test User',
        email: 'test@example.com',
        login: 'testuser',
        isOwaspStaff: true,
      },
    })
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')
  })

  it('invalidates previous sync marker when replacement sync starts so returning to A re-syncs A', async () => {
    const syncB = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    const resyncA = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession
      .mockResolvedValueOnce({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
      })
      .mockReturnValueOnce(syncB.promise)
      .mockReturnValueOnce(resyncA.promise)

    const { rerender, result } = renderHook(() => useDjangoSession())

    // Token A completes sync and stores marker.
    await waitFor(() => {
      expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')
    })

    // Token B starts replacement sync — must invalidate A's old marker immediately.
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-456',
        expires: '2099-01-01T00:00:00.000Z',
        user: { name: 'User B', email: 'b@example.com', login: 'second-user' },
      },
      status: 'authenticated',
      update: mockUpdate,
    })
    rerender()

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(2)
    })
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBeNull()

    // Token A returns before B settles.
    mockUseSession.mockReturnValue({
      data: {
        accessToken: 'gh-token-123',
        expires: '2099-01-01T00:00:00.000Z',
        user: { name: 'Test User', email: 'test@example.com', login: 'testuser' },
      },
      status: 'authenticated',
      update: mockUpdate,
    })
    rerender()

    // B settles — A must be re-synced rather than trusting the invalidated marker.
    await act(async () => {
      syncB.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: true } } },
      })
      await syncB.promise
    })

    await waitFor(() => {
      expect(mockSyncSession).toHaveBeenCalledTimes(3)
    })
    expect(mockSyncSession).toHaveBeenLastCalledWith({
      variables: { accessToken: 'gh-token-123' },
    })

    await act(async () => {
      resyncA.resolve({
        data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
      })
      await resyncA.promise
    })

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(sessionStorage.getItem(SYNC_STATUS_KEY)).toBe('true')
  })

  it('skips syncSession if activeToken clears before the deferred sync microtask runs', async () => {
    const { rerender, result } = renderHook(() => useDjangoSession())

    // User signs out synchronously before Promise.resolve().then(() => performSync(...)) runs.
    mockUseSession.mockReturnValue({
      data: null,
      status: 'unauthenticated',
      update: mockUpdate,
    })
    rerender()

    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })

    await waitFor(() => {
      expect(result.current.isSyncing).toBe(false)
    })
    expect(mockSyncSession).not.toHaveBeenCalled()
  })

  it('does not call local setIsSyncing after unmount while syncSession is in flight', async () => {
    const syncDeferred = createDeferred<{
      data: { githubAuth: { ok: boolean; user: { isOwaspStaff: boolean } } }
    }>()
    mockSyncSession.mockReturnValueOnce(syncDeferred.promise)

    const realUseState = React.useState
    let setIsSyncingSpy: jest.Mock | undefined
    const useStateSpy = jest.spyOn(React, 'useState').mockImplementation(((initial: unknown) => {
      const [state, setState] = realUseState(initial)
      if (initial === false && !setIsSyncingSpy) {
        setIsSyncingSpy = jest.fn(setState)
        return [state, setIsSyncingSpy]
      }
      return [state, setState]
    }) as typeof React.useState)

    try {
      const { unmount } = renderHook(() => useDjangoSession())

      await waitFor(() => {
        expect(mockSyncSession).toHaveBeenCalledTimes(1)
      })
      expect(setIsSyncingSpy).toHaveBeenCalledWith(true)
      setIsSyncingSpy?.mockClear()

      unmount()

      await act(async () => {
        syncDeferred.resolve({
          data: { githubAuth: { ok: true, user: { isOwaspStaff: false } } },
        })
        await syncDeferred.promise
      })

      expect(setIsSyncingSpy).not.toHaveBeenCalled()
    } finally {
      useStateSpy.mockRestore()
    }
  })
})
