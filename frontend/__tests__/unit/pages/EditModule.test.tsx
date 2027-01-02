import { useMutation, useQuery, useApolloClient } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { screen, fireEvent, waitFor, act } from '@testing-library/react'
import { useRouter, useParams } from 'next/navigation'
import { useSession } from 'next-auth/react'
import { render } from 'wrappers/testUtil'
import EditModulePage from 'app/my/mentorship/programs/[programKey]/modules/[moduleKey]/edit/page'
import { ExperienceLevelEnum } from 'types/__generated__/graphql'

// Mocks
jest.mock('next-auth/react', () => ({
  ...jest.requireActual('next-auth/react'),
  useSession: jest.fn(),
}))

jest.mock('next/navigation', () => ({
  useRouter: jest.fn(),
  useParams: jest.fn(),
}))

jest.mock('@apollo/client/react', () => ({
  useMutation: jest.fn(),
  useQuery: jest.fn(),
  useApolloClient: jest.fn(),
}))

jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

jest.mock('components/forms/shared/formValidationUtils', () => ({
  ...jest.requireActual('components/forms/shared/formValidationUtils'),
  validateStartDate: jest.fn(),
  validateEndDate: jest.fn(),
}))

jest.mock('app/global-error', () => ({
  ErrorDisplay: ({ title }: { title: string }) => <div>{title}</div>,
  handleAppError: jest.fn(),
}))

describe('EditModulePage', () => {
  const mockPush = jest.fn()
  const mockReplace = jest.fn()
  const mockUpdateModule = jest.fn()

  beforeEach(() => {
    jest.useFakeTimers()
    ;(useRouter as jest.Mock).mockReturnValue({ push: mockPush, replace: mockReplace })
    ;(useParams as jest.Mock).mockReturnValue({
      programKey: 'test-program',
      moduleKey: 'test-module',
    })
    ;(useApolloClient as jest.Mock).mockReturnValue({
      query: jest.fn().mockResolvedValue({
        data: {
          searchProjects: [{ id: '123', name: 'Awesome Project' }],
        },
      }),
    })
  })

  afterEach(() => {
    jest.runOnlyPendingTimers()
    jest.useRealTimers()
    jest.clearAllMocks()
  })

  it('renders and submits form for editing module', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
        },
        managementModule: {
          name: 'Existing Module',
          description: 'Old description',
          experienceLevel: ExperienceLevelEnum.Intermediate,
          startedAt: '2025-07-01T00:00:00Z',
          endedAt: '2025-07-31T00:00:00Z',
          domains: ['AI'],
          tags: ['graphql'],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [{ login: 'mentor1' }],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockResolvedValue({}),
      { loading: false },
    ])

    render(<EditModulePage />)

    // Ensure the form loads
    expect(await screen.findByDisplayValue('Existing Module')).toBeInTheDocument()

    // Modify values
    fireEvent.change(screen.getByLabelText('Name'), {
      target: { value: 'Updated Name' },
    })
    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Updated description' },
    })
    fireEvent.change(screen.getByLabelText(/Domains/i), {
      target: { value: 'AI, ML' },
    })
    fireEvent.change(screen.getByLabelText(/Tags/i), {
      target: { value: 'graphql, react' },
    })
    const projectInput = screen.getByPlaceholderText(/Start typing project name/i)
    fireEvent.change(projectInput, {
      target: { value: 'Awesome Project' },
    })

    await act(async () => {
      jest.runAllTimers()
    })

    fireEvent.click(screen.getByRole('button', { name: /Save/i }))

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalled()
      expect(mockPush).toHaveBeenCalledWith(
        '/my/mentorship/programs/test-program/modules/test-module'
      )
    })
  })

  it('shows access denied and redirects if user is not an admin', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'non-admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }], // User is not in this list
        },
        managementModule: {
          name: 'Existing Module',
        },
      },
    })

    render(<EditModulePage />)

    await waitFor(() => {
      expect(addToast).toHaveBeenCalledWith({
        title: 'Access Denied',
        description: 'Only program admins and module mentors can edit this module.',
        color: 'danger',
        variant: 'solid',
        timeout: 4000,
      })
    })
    expect(await screen.findByText('Access Denied')).toBeInTheDocument()

    // Advance timers to trigger the redirect
    act(() => {
      jest.advanceTimersByTime(1500)
    })

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/my/mentorship/programs/test-program')
    })
  })

  it('shows loading spinner initially', () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: null,
      status: 'loading',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({ loading: true })

    render(<EditModulePage />)

    expect(screen.getAllByAltText('Loading indicator').length).toBeGreaterThan(0)
  })

  it('shows loading spinner when query returns an error', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      error: new Error('GraphQL error'),
      data: null,
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([jest.fn(), { loading: false }])

    await act(async () => {
      render(<EditModulePage />)
    })

    // When denied, component shows ErrorDisplay
    expect(await screen.findByText('Access Denied')).toBeInTheDocument()
  })

  it('shows Access Denied when user is unauthenticated', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: null,
      status: 'unauthenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: { admins: [{ login: 'admin-user' }] },
        managementModule: { name: 'Module' },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([jest.fn(), { loading: false }])

    await act(async () => {
      render(<EditModulePage />)
    })

    // When denied, component shows ErrorDisplay
    expect(await screen.findByText('Access Denied')).toBeInTheDocument()
  })

  it('handles form submission error gracefully', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
        },
        managementModule: {
          name: 'Existing Module',
          description: 'Old description',
          experienceLevel: ExperienceLevelEnum.Intermediate,
          startedAt: '2025-07-01',
          endedAt: '2025-07-31',
          domains: ['AI'],
          tags: ['graphql'],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [{ login: 'mentor1' }],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockRejectedValue(new Error('Mutation failed')),
      { loading: false },
    ])

    render(<EditModulePage />)

    await act(async () => {
      jest.runAllTimers()
    })

    expect(await screen.findByDisplayValue('Existing Module')).toBeInTheDocument()

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Save/i }))
    })

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalled()
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Update Failed',
          description: 'Mutation failed',
          color: 'danger',
        })
      )
      expect(screen.queryByText('Mutation failed')).not.toBeInTheDocument()
    })
  })

  it('shows permission denied error when mutation throws Permission error', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
        },
        managementModule: {
          name: 'Test Module',
          description: 'Description',
          experienceLevel: ExperienceLevelEnum.Intermediate,
          startedAt: '2025-07-01',
          endedAt: '2025-07-31',
          domains: ['AI'],
          tags: ['graphql'],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [{ login: 'mentor1' }],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockRejectedValue(
        new Error('Permission denied: You do not have permission to edit this module')
      ),
      { loading: false },
    ])

    render(<EditModulePage />)

    await act(async () => {
      jest.runAllTimers()
    })

    expect(await screen.findByDisplayValue('Test Module')).toBeInTheDocument()

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Save/i }))
    })

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalled()
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Update Failed',
          description: 'Permission denied: You do not have permission to edit this module',
          color: 'danger',
        })
      )
      expect(
        screen.queryByText('Permission denied: You do not have permission to edit this module')
      ).not.toBeInTheDocument()
    })
  })

  it('renders form with module having missing optional fields', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
          startedAt: '2025-01-01',
          endedAt: '2025-12-31',
        },
        managementModule: {
          name: 'Minimal Module',
          description: '',
          experienceLevel: null,
          startedAt: null,
          endedAt: null,
          domains: null,
          tags: null,
          projectName: null,
          projectId: null,
          mentors: null,
          labels: null,
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockResolvedValue({ data: { updateModule: { key: 'new-key' } } }),
      { loading: false },
    ])

    render(<EditModulePage />)

    await act(async () => {
      jest.runAllTimers()
    })

    expect(await screen.findByDisplayValue('Minimal Module')).toBeInTheDocument()
    // Verify form renders with empty/fallback values for missing optional fields
    expect(screen.getByLabelText('Name')).toHaveValue('Minimal Module')
  })

  it('renders form without program dates', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
          startedAt: null,
          endedAt: null,
        },
        managementModule: {
          name: 'Test Module',
          description: 'Test description',
          experienceLevel: ExperienceLevelEnum.Advanced,
          startedAt: '',
          endedAt: '',
          domains: [],
          tags: [],
          projectName: '',
          projectId: '',
          mentors: [],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([jest.fn(), { loading: false }])
    render(<EditModulePage />)

    await act(async () => {
      jest.runAllTimers()
    })

    expect(await screen.findByDisplayValue('Test Module')).toBeInTheDocument()
  })
  it('submits form with null dates using mocked validation', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
          startedAt: null,
          endedAt: null,
        },
        managementModule: {
          name: null,
          description: 'Desc',
          experienceLevel: ExperienceLevelEnum.Beginner,
          startedAt: null,
          endedAt: null,
          domains: [],
          tags: [],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockResolvedValue({ data: { updateModule: { key: 'mod-key' } } }),
      { loading: false },
    ])

    render(<EditModulePage />)

    // Wait for form to load with fallback empty name
    expect(await screen.findByLabelText('Name')).toHaveValue('')

    await act(async () => {
      // Fill required fields that aren't dates
      fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Valid Name' } })

      // Project is already "valid" from mock data (projectId: '123')
      // Dates are null/empty, but we mocked validators to return undefined (valid).

      // Advance timers
      jest.runAllTimers()

      // Submit the form
      fireEvent.click(screen.getByRole('button', { name: /Save/i }))
    })

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalledWith(
        expect.objectContaining({
          variables: expect.objectContaining({
            input: expect.objectContaining({
              name: 'Valid Name',
              projectId: '123',
              startedAt: '',
              endedAt: '',
            }),
          }),
        })
      )
    })
  })

  it('displays projectId field error when mutation returns NOT_FOUND for projectId', async () => {
    const { handleAppError } = jest.requireMock('app/global-error')
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
          startedAt: null,
          endedAt: null,
        },
        managementModule: {
          name: 'Existing Module',
          description: 'Desc',
          experienceLevel: ExperienceLevelEnum.Beginner,
          startedAt: '2025-07-01T00:00:00Z',
          endedAt: '2025-07-31T00:00:00Z',
          domains: [],
          tags: [],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockRejectedValue({
        errors: [
          {
            message: "Project with id '123' not found.",
            extensions: { code: 'NOT_FOUND', field: 'projectId' },
          },
        ],
      }),
      { loading: false },
    ])

    render(<EditModulePage />)

    expect(await screen.findByDisplayValue('Existing Module')).toBeInTheDocument()

    await act(async () => {
      jest.runAllTimers()
      fireEvent.click(screen.getByRole('button', { name: /Save/i }))
    })

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalled()
      expect(screen.getByPlaceholderText('Start typing project name...')).toHaveAttribute(
        'aria-invalid',
        'true'
      )
      expect(screen.getByText("Project with id '123' not found.")).toBeInTheDocument()
      expect(handleAppError).not.toHaveBeenCalled()
    })
  })

  it('displays fallback toast description when unmapped GraphQL error message is empty', async () => {
    ;(useSession as jest.Mock).mockReturnValue({
      data: { user: { login: 'admin-user' } },
      status: 'authenticated',
    })
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      loading: false,
      data: {
        managementProgram: {
          admins: [{ login: 'admin-user' }],
          startedAt: null,
          endedAt: null,
        },
        managementModule: {
          name: 'Existing Module',
          description: 'Desc',
          experienceLevel: ExperienceLevelEnum.Beginner,
          startedAt: '2025-07-01T00:00:00Z',
          endedAt: '2025-07-31T00:00:00Z',
          domains: [],
          tags: [],
          projectName: 'Awesome Project',
          projectId: '123',
          mentors: [],
          labels: [],
        },
      },
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([
      mockUpdateModule.mockRejectedValue({
        errors: [{ message: '' }],
      }),
      { loading: false },
    ])

    render(<EditModulePage />)

    expect(await screen.findByDisplayValue('Existing Module')).toBeInTheDocument()

    await act(async () => {
      jest.runAllTimers()
      fireEvent.click(screen.getByRole('button', { name: /Save/i }))
    })

    await waitFor(() => {
      expect(mockUpdateModule).toHaveBeenCalled()
      expect(addToast).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Update Failed',
          description: 'There was an error updating the module.',
          color: 'danger',
        })
      )
    })
  })
})
