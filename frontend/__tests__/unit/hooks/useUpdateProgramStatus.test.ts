import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { act, renderHook } from '@testing-library/react'
import { handleAppError } from 'app/global-error'
import { useUpdateProgramStatus } from 'hooks/useUpdateProgramStatus'
import { ProgramStatusEnum } from 'types/__generated__/graphql'
import { UpdateProgramStatusDocument } from 'types/__generated__/programsMutations.generated'

jest.mock('@apollo/client/react', () => ({
  useMutation: jest.fn(),
}))

jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

jest.mock('app/global-error', () => ({
  handleAppError: jest.fn(),
}))

describe('useUpdateProgramStatus', () => {
  const mockMutate = jest.fn()

  beforeEach(() => {
    jest.clearAllMocks()
    ;(useMutation as unknown as jest.Mock).mockReturnValue([mockMutate])
  })

  it('does not pass onError to useMutation so errors are not handled twice', () => {
    renderHook(() =>
      useUpdateProgramStatus({
        programKey: 'test-program',
        programName: 'Test Program',
        isAdmin: true,
      })
    )

    expect(useMutation).toHaveBeenCalledWith(UpdateProgramStatusDocument)
  })

  it('shows permission denied toast when user is not an admin', async () => {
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

  it('calls handleAppError exactly once when the mutation rejects', async () => {
    const error = new Error('Network error')
    mockMutate.mockRejectedValueOnce(error)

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
    expect(handleAppError).toHaveBeenCalledWith(error)
    expect(addToast).not.toHaveBeenCalled()
  })

  it('shows success toast when the mutation succeeds', async () => {
    mockMutate.mockResolvedValueOnce({ data: {} })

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
        title: 'Program status updated to Published',
        color: 'success',
      })
    )
  })
})
