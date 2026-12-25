import { useQuery, useApolloClient, useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { useParams, useRouter } from 'next/navigation'
import { useSession } from 'next-auth/react'
import EditProgramPage from 'app/my/mentorship/programs/[programKey]/edit/page'
import { ProgramStatusEnum } from 'types/__generated__/graphql'

jest.mock('next-auth/react', () => ({
  useSession: jest.fn(),
}))
jest.mock('next/navigation', () => ({
  useRouter: jest.fn(),
  useParams: jest.fn(),
}))

const mockUpdateProgram = jest.fn()

jest.mock('@apollo/client/react', () => {
  const actual = jest.requireActual('@apollo/client/react')
  return {
    ...actual,
    useMutation: jest.fn(),
    useQuery: jest.fn(),
    useApolloClient: jest.fn(),
  }
})
jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

describe('EditProgramPage', () => {
  const mockPush = jest.fn()
  const mockReplace = jest.fn()
  const mockQuery = jest.fn().mockResolvedValue({
    data: {
      myPrograms: {
        programs: [],
      },
    },
  })

  beforeEach(() => {
    ;(useRouter as jest.Mock).mockReturnValue({ push: mockPush, replace: mockReplace })
    ;(useParams as jest.Mock).mockReturnValue({ programKey: 'program_1' })
    ;(useApolloClient as jest.Mock).mockReturnValue({
      query: mockQuery,
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([mockUpdateProgram, { loading: false }])
    jest.clearAllMocks()
  })

  test('shows loading spinner while checking access', () => {
    ;(useSession as jest.Mock).mockReturnValue({ status: 'loading' })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({ loading: true })

    render(<EditProgramPage />)

    expect(screen.getAllByAltText('Loading indicator')).toHaveLength(2)
  })

  test('denies access for non-admins and redirects', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'nonadmin' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin1' }],
        },
      },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByText('Access Denied')).toBeInTheDocument()
    })
  })

  test('renders form for valid admin', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: 1735689600,
          endedAt: 1767225600,
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })

    render(<EditProgramPage />)

    expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Test')).toBeInTheDocument()
  })

  test('denies access when session user has no login property', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { name: 'User Without Login' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin1' }],
        },
      },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByText('Access Denied')).toBeInTheDocument()
    })
  })

  test('denies access when program data is not found', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: null,
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByText('Program Not Found')).toBeInTheDocument()
    })
  })

  test('submits form successfully and navigates', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })
    mockUpdateProgram.mockResolvedValue({
      data: { updateProgram: { key: 'program_1' } },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })

    const submitButton = screen.getByRole('button', { name: /save/i })
    fireEvent.click(submitButton)

    await waitFor(() => {
      expect(mockUpdateProgram).toHaveBeenCalled()
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Program Updated',
          color: 'success',
        })
      )
      expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/program_1')
    })
  })

  test('handles form submission error', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })
    mockUpdateProgram.mockRejectedValue(new Error('Update failed'))

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })

    const submitButton = screen.getByRole('button', { name: /save/i })
    fireEvent.click(submitButton)

    await waitFor(() => {
      expect(addToast).toHaveBeenCalledTimes(1)
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Update Failed',
          description: 'Update failed',
          color: 'danger',
        })
      )
    })
  })

  test('uses default program key when mutation returns no key', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })
    mockUpdateProgram.mockResolvedValue({
      data: { updateProgram: null },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })

    const submitButton = screen.getByRole('button', { name: /save/i })
    fireEvent.click(submitButton)

    await waitFor(() => {
      expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/program_1')
    })
  })

  test('handles graphql query error', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
      error: new Error('GraphQL error'),
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByText('Error Loading Program')).toBeInTheDocument()
      expect(screen.getByText('GraphQL error')).toBeInTheDocument()
    })
  })

  test('handles program with null/empty fields and multiple admins', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: null,
          menteesLimit: null,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: null,
          domains: null,
          admins: [{ login: 'admin1' }, { login: 'admin2' }],
          status: null,
        },
      },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })
  })

  test('redirects after timeout when access is denied', async () => {
    jest.useFakeTimers()
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'nonadmin' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin1' }],
        },
      },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByText('Access Denied')).toBeInTheDocument()
    })

    jest.advanceTimersByTime(1500)

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/my/mentorship/programs')
    })

    jest.useRealTimers()
  })

  test('handles program with null name field', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: null as unknown as string,
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      const nameInput = await screen.findByLabelText('Name')
      expect(nameInput).toHaveValue('')
    })
  })

  test('submits form with null status using default', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: null as unknown as ProgramStatusEnum,
        },
      },
    })
    mockUpdateProgram.mockResolvedValue({
      data: { updateProgram: { key: 'program_1' } },
    })

    render(<EditProgramPage />)

    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })

    const submitButton = screen.getByRole('button', { name: /save/i })
    fireEvent.click(submitButton)

    await waitFor(() => {
      expect(mockUpdateProgram).toHaveBeenCalledWith(
        expect.objectContaining({
          variables: expect.objectContaining({
            input: expect.objectContaining({
              status: ProgramStatusEnum.Draft,
            }),
          }),
        })
      )
    })
  })

  test('handles null admins when access is initially allowed', async () => {
    const validData = {
      managementProgram: {
        name: 'Test',
        description: 'Test description',
        menteesLimit: 10,
        startedAt: '2025-01-01',
        endedAt: '2025-12-31',
        tags: ['react'],
        domains: ['web'],
        admins: [{ login: 'admin1' }],
        status: ProgramStatusEnum.Draft,
      },
    }

    const nullAdminsData = {
      managementProgram: {
        ...validData.managementProgram,
        admins: null,
      },
    }

    let currentData = validData

    jest.clearAllMocks()
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockImplementation(() => ({
      loading: false,
      data: currentData,
    }))
    const { rerender } = render(<EditProgramPage />)
    await waitFor(async () => {
      expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    })
    currentData = nullAdminsData
    rerender(<EditProgramPage />)
    await waitFor(async () => {
      expect(await screen.findByText('Access Denied')).toBeInTheDocument()
    })
  })

  test('does not show error toast when update rejects with GraphQL VALIDATION_ERROR', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })
    mockUpdateProgram.mockRejectedValue({
      errors: [
        {
          message: 'A program with this name already exists.',
          extensions: { code: 'VALIDATION_ERROR', field: 'name' },
        },
      ],
    })

    render(<EditProgramPage />)

    expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /save/i }))

    expect(
      await screen.findByText('A program with this name already exists.')
    ).toBeInTheDocument()
    expect(mockUpdateProgram).toHaveBeenCalled()
    expect(addToast).not.toHaveBeenCalled()
  })

  test('falls back to default message when update rejects with non-Error value', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin1' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          name: 'Test',
          description: 'Test description',
          menteesLimit: 10,
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
          tags: ['react', 'js'],
          domains: ['web'],
          admins: [{ login: 'admin1' }],
          status: ProgramStatusEnum.Draft,
        },
      },
    })
    mockUpdateProgram.mockRejectedValue('unexpected failure')

    render(<EditProgramPage />)

    expect(await screen.findByLabelText('Name')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /save/i }))

    await waitFor(() => {
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Update Failed',
          description: 'There was an error updating the program.',
          color: 'danger',
        })
      )
    })
  })
})
