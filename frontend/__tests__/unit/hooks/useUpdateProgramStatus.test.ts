import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { renderHook, act } from '@testing-library/react'
import { handleAppError } from 'app/global-error'
import { useUpdateProgramStatus } from 'hooks/useUpdateProgramStatus'
import { ProgramStatusEnum } from 'types/__generated__/graphql'

jest.mock('@apollo/client/react', () => ({ useMutation: jest.fn() }))
jest.mock('@heroui/toast', () => ({ addToast: jest.fn() }))
jest.mock('app/global-error', () => ({ handleAppError: jest.fn() }))

describe('useUpdateProgramStatus', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  it('shows permission denied toast and does not call mutation when user is not admin', async () => {
    const mockMutate = jest.fn()
    ;(useMutation as unknown as jest.Mock).mockReturnValue([mockMutate])

    const { result } = renderHook(() =>
      useUpdateProgramStatus({
        programKey: 'test-program',
        programName: 'Test Program',
        isAdmin: false,
      })
    )

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(mockMutate).not.toHaveBeenCalled()
    expect(addToast).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Permission Denied',
        color: 'danger',
      })
    )
  })

  it('calls handleAppError exactly once when the mutation fails (no duplicate onError)', async () => {
    const mockError = new Error('Update failed')
    ;(useMutation as unknown as jest.Mock).mockImplementation(
      (_doc: unknown, options?: { onError?: (err: Error) => void }) => [
        jest.fn(async () => {
          options?.onError?.(mockError)
          throw mockError
        }),
      ]
    )

    const { result } = renderHook(() =>
      useUpdateProgramStatus({
        programKey: 'test-program',
        programName: 'Test Program',
        isAdmin: true,
      })
    )

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(handleAppError).toHaveBeenCalledTimes(1)
    expect(handleAppError).toHaveBeenCalledWith(mockError)
  })

  it('shows success toast when mutation succeeds', async () => {
    const mockMutate = jest.fn().mockResolvedValue({})
    ;(useMutation as unknown as jest.Mock).mockReturnValue([mockMutate])

    const { result } = renderHook(() =>
      useUpdateProgramStatus({
        programKey: 'test-program',
        programName: 'Test Program',
        isAdmin: true,
      })
    )

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(handleAppError).not.toHaveBeenCalled()
    expect(addToast).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Program status updated to PUBLISHED',
        color: 'success',
      })
    )
  })
})
