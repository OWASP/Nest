import { MockedProvider } from '@apollo/client/testing/react'
import { addToast } from '@heroui/toast'
import * as Sentry from '@sentry/nextjs'
import { act, renderHook } from '@testing-library/react'
import { GraphQLError } from 'graphql'
import { useUpdateProgramStatus } from 'hooks/useUpdateProgramStatus'
import type React from 'react'
import { ProgramStatusEnum } from 'types/__generated__/graphql'
import { UpdateProgramStatusDocument } from 'types/__generated__/programsMutations.generated'

// jest.setup.ts stubs useMutation globally; restore the real one, since a stub would hide how
// Apollo reports errors (it calls onError and also rejects).
jest.mock('@apollo/client/react', () => jest.requireActual('@apollo/client/react'))
jest.mock('@heroui/toast', () => ({ addToast: jest.fn() }))
jest.mock('@sentry/nextjs', () => ({ captureException: jest.fn() }))

const request = {
  query: UpdateProgramStatusDocument,
  variables: {
    inputData: {
      key: 'test-program',
      name: 'Test Program',
      status: ProgramStatusEnum.Published,
    },
  },
}

const renderStatusHook = (result: Record<string, unknown>, isAdmin = true) => {
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <MockedProvider mocks={[{ request, ...result }]}>{children}</MockedProvider>
  )
  return renderHook(
    () =>
      useUpdateProgramStatus({
        programKey: 'test-program',
        programName: 'Test Program',
        isAdmin,
      }),
    { wrapper }
  )
}

describe('useUpdateProgramStatus', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  test.each([
    ['GraphQL error', { result: { errors: [new GraphQLError('Update failed')] } }],
    ['network error', { error: new Error('Update failed') }],
  ])('reports a %s exactly once', async (_, response) => {
    const { result } = renderStatusHook(response)

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(addToast).toHaveBeenCalledTimes(1)
    expect(addToast).toHaveBeenCalledWith(
      expect.objectContaining({ color: 'danger', description: 'Update failed' })
    )
    expect(Sentry.captureException).toHaveBeenCalledTimes(1)
  })

  test('shows one success toast when the update succeeds', async () => {
    const { result } = renderStatusHook({
      result: {
        data: {
          updateProgramStatus: {
            __typename: 'ProgramNode',
            id: '1',
            key: 'test-program',
            status: ProgramStatusEnum.Published,
          },
        },
      },
    })

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(addToast).toHaveBeenCalledTimes(1)
    expect(addToast).toHaveBeenCalledWith(expect.objectContaining({ color: 'success' }))
    expect(Sentry.captureException).not.toHaveBeenCalled()
  })

  test('denies the update for non-admins', async () => {
    const { result } = renderStatusHook({ error: new Error('Should not be requested') }, false)

    await act(async () => {
      await result.current.updateProgramStatus(ProgramStatusEnum.Published)
    })

    expect(addToast).toHaveBeenCalledTimes(1)
    expect(addToast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Permission Denied' }))
  })
})
