import { mockPrograms } from '@mockData/mockProgramData'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { useRouter } from 'next/navigation'
import { render } from 'wrappers/testUtil'
import ProgramsPage from 'app/mentorship/programs/page'

import { fetchAlgoliaData } from 'server/fetchAlgoliaData'
jest.mock('server/fetchAlgoliaData', () => ({
  fetchAlgoliaData: jest.fn(),
}))

const mockRouter = {
  push: jest.fn(),
}
const mockSearchParams = new URLSearchParams()
jest.mock('hooks/useUpdateProgramStatus', () => ({
  useUpdateProgramStatus: () => ({ updateProgramStatus: jest.fn() }),
}))
jest.mock('next/navigation', () => ({
  ...jest.requireActual('next/navigation'),
  useRouter: jest.fn(() => mockRouter),
  useSearchParams: () => mockSearchParams,
}))

jest.mock('components/Pagination', () =>
  jest.fn(({ currentPage, onPageChange }) => (
    <div>
      <button onClick={() => onPageChange(currentPage + 1)}>Next Page</button>
    </div>
  ))
)

jest.mock('@/components/MarkdownWrapper', () => {
  return ({ content, className }: { content: string; className?: string }) => (
    <div
      className={`md-wrapper ${className || ''}`}
      dangerouslySetInnerHTML={{ __html: content }}
    />
  )
})

describe('ProgramsPage Component', () => {
  let mockRouter: { push: jest.Mock }
  beforeEach(() => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockPrograms,
      totalPages: 2,
    })
    mockRouter = { push: jest.fn() }
    ;(useRouter as jest.Mock).mockReturnValue(mockRouter)
  })

  afterEach(() => {
    jest.clearAllMocks()
  })

  test('renders published program cards', async () => {
    render(<ProgramsPage />)

    await waitFor(() => {
      expect(screen.getByText('Program 1')).toBeInTheDocument()
    })

    expect(screen.getByText('This is a summary of Program 1.')).toBeInTheDocument()
    // Card is now clickable, no separate "View Details" button
  })

  test('shows empty message when no programs found', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    render(<ProgramsPage />)

    await waitFor(() => {
      expect(screen.getByText('No programs found')).toBeInTheDocument()
    })
  })

  test('handles page change correctly', async () => {
    window.scrollTo = jest.fn()
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockPrograms,
      totalPages: 2,
    })
    render(<ProgramsPage />)
    await waitFor(() => {
      const nextPageButton = screen.getByText('Next Page')
      fireEvent.click(nextPageButton)
    })
    expect(window.scrollTo).toHaveBeenCalledWith({
      top: 0,
      behavior: 'auto',
    })
  })

  test('navigates to program detail page on card click', async () => {
    render(<ProgramsPage />)

    await waitFor(() => {
      expect(screen.getByText('Program 1')).toBeInTheDocument()
    })

    const card = screen.getByRole('link', { name: /Program 1/i })
    expect(card).toHaveAttribute('href', '/mentorship/programs/program_1')
  })
  test('searches the name replica when a sort option is selected', async () => {
    render(<ProgramsPage />)

    await waitFor(() => {
      expect(screen.getByText('Program 1')).toBeInTheDocument()
    })

    expect(screen.getByRole('button', { name: /Sort by/i })).toBeInTheDocument()

    const hiddenSelect = screen.getByRole('combobox', { hidden: true })
    fireEvent.change(hiddenSelect, { target: { value: 'name' } })

    await waitFor(() => {
      const calls = (fetchAlgoliaData as jest.Mock).mock.calls
      expect(calls[calls.length - 1][0]).toBe('programs_name_desc')
    })
    expect(mockRouter.push).toHaveBeenCalledWith('?sortBy=name&order=desc')
  })

  test('searches the ascending name replica when the order button is clicked', async () => {
    render(<ProgramsPage />)

    await waitFor(() => {
      expect(screen.getByText('Program 1')).toBeInTheDocument()
    })

    const hiddenSelect = screen.getByRole('combobox', { hidden: true })
    fireEvent.change(hiddenSelect, { target: { value: 'name' } })

    await waitFor(() => {
      expect(screen.getByLabelText(/Sort in descending order/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByLabelText(/Sort in descending order/i))

    await waitFor(() => {
      const calls = (fetchAlgoliaData as jest.Mock).mock.calls
      expect(calls[calls.length - 1][0]).toBe('programs_name_asc')
    })
  })
})
