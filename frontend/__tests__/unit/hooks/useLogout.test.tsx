import { useMutation } from '@apollo/client/react'
import { act, renderHook } from '@testing-library/react'
import { LOGOUT_ERROR_STORAGE_KEY, useLogout } from 'hooks/useLogout'
import { signOut } from 'next-auth/react'

jest.mock('@apollo/client/react', () => ({
  useMutation: jest.fn(),
}))

jest.mock('next-auth/react', () => ({
  signOut: jest.fn(),
}))

describe('useLogout', () => {
  const mockUseMutation = useMutation as unknown as jest.Mock
  const mockSignOut = signOut as jest.MockedFunction<typeof signOut>
  const mockLogoutUser = jest.fn()
  const mockClearStore = jest.fn()

  beforeEach(() => {
    jest.clearAllMocks()
    sessionStorage.clear()
    mockUseMutation.mockReturnValue([
      mockLogoutUser,
      { loading: false, client: { clearStore: mockClearStore } },
    ])
  })

  it('logs out from Django, NextAuth, and clears Apollo cache on success', async () => {
    mockLogoutUser.mockResolvedValueOnce({})
    mockSignOut.mockResolvedValueOnce(undefined as never)
    mockClearStore.mockResolvedValueOnce([])

    const { result } = renderHook(() => useLogout())

    await act(async () => {
      await result.current.logout()
    })

    expect(mockLogoutUser).toHaveBeenCalledTimes(1)
    expect(mockSignOut).toHaveBeenCalledWith({ callbackUrl: '/' })
    expect(mockClearStore).toHaveBeenCalledTimes(1)
    expect(sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)).toBeNull()
  })

  it('persists error in sessionStorage and resolves without throwing when fallback signOut succeeds', async () => {
    mockLogoutUser.mockRejectedValueOnce(new Error('Network error'))
    mockSignOut.mockResolvedValueOnce(undefined as never)

    const { result } = renderHook(() => useLogout())

    await act(async () => {
      await result.current.logout()
    })

    expect(mockSignOut).toHaveBeenCalledWith({ callbackUrl: '/' })
    expect(sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)).toBe('Logout failed: Network error')
  })

  it('throws error to caller when sessionStorage is unavailable and fallback signOut succeeds', async () => {
    const setItemSpy = jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('Storage disabled')
    })
    try {
      mockLogoutUser.mockRejectedValueOnce(new Error('Network error'))
      mockSignOut.mockResolvedValueOnce(undefined as never)

      const { result } = renderHook(() => useLogout())

      let caughtError: unknown
      await act(async () => {
        try {
          await result.current.logout()
        } catch (err) {
          caughtError = err
        }
      })

      expect(caughtError).toBeInstanceOf(Error)
      expect((caughtError as Error).message).toBe('Logout failed: Network error')
      expect(mockSignOut).toHaveBeenCalledWith({ callbackUrl: '/' })
    } finally {
      setItemSpy.mockRestore()
    }
  })

  it('removes persisted error when fallback signOut also fails', async () => {
    const removeItemSpy = jest.spyOn(Storage.prototype, 'removeItem')
    try {
      mockLogoutUser.mockRejectedValueOnce(new Error('Django error'))
      mockSignOut.mockRejectedValueOnce(new Error('NextAuth error'))

      const { result } = renderHook(() => useLogout())

      let caughtError: unknown
      await act(async () => {
        try {
          await result.current.logout()
        } catch (err) {
          caughtError = err
        }
      })

      expect(caughtError).toBeInstanceOf(Error)
      expect((caughtError as Error).message).toBe('NextAuth error')
      expect(removeItemSpy).toHaveBeenCalledWith(LOGOUT_ERROR_STORAGE_KEY)
      expect(sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)).toBeNull()
    } finally {
      removeItemSpy.mockRestore()
    }
  })

  it('persists error and runs fallback signOut when primary signOut fails', async () => {
    mockLogoutUser.mockResolvedValueOnce({})
    mockSignOut
      .mockRejectedValueOnce(new Error('Primary signOut failed'))
      .mockResolvedValueOnce(undefined as never)

    const { result } = renderHook(() => useLogout())

    await act(async () => {
      await result.current.logout()
    })

    expect(mockSignOut).toHaveBeenCalledTimes(2)
    expect(mockClearStore).not.toHaveBeenCalled()
    expect(sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)).toBe(
      'Logout failed: Primary signOut failed'
    )
  })

  it('persists error and runs fallback signOut when client.clearStore fails', async () => {
    mockLogoutUser.mockResolvedValueOnce({})
    mockSignOut
      .mockResolvedValueOnce(undefined as never)
      .mockResolvedValueOnce(undefined as never)
    mockClearStore.mockRejectedValueOnce(new Error('Store reset failed'))

    const { result } = renderHook(() => useLogout())

    await act(async () => {
      await result.current.logout()
    })

    expect(mockSignOut).toHaveBeenCalledTimes(2)
    expect(sessionStorage.getItem(LOGOUT_ERROR_STORAGE_KEY)).toBe(
      'Logout failed: Store reset failed'
    )
  })
})
