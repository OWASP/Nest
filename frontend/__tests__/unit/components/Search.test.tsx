import { sendGTMEvent } from '@next/third-parties/google'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { useShouldAutoFocusSearch } from 'hooks/useShouldAutoFocusSearch'
import SearchBar from 'components/Search'

jest.mock('@next/third-parties/google', () => ({
  sendGTMEvent: jest.fn(),
}))

jest.mock('lodash/debounce', () => {
  return (fn: (...args: unknown[]) => unknown, delay: number) => {
    let tid: ReturnType<typeof setTimeout>
    const debounced = (...a: unknown[]) => {
      clearTimeout(tid)
      tid = setTimeout(() => fn(...a), delay)
    }
    debounced.cancel = () => clearTimeout(tid)
    return debounced
  }
})

jest.mock('hooks/useShouldAutoFocusSearch', () => ({
  useShouldAutoFocusSearch: jest.fn(() => true),
}))

describe('SearchBar Component', () => {
  const mockOnSearch = jest.fn()
  const defaultProps = {
    isLoaded: true,
    onSearch: mockOnSearch,
    placeholder: 'Search projects...',
  }

  beforeEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
    ;(useShouldAutoFocusSearch as jest.Mock).mockReturnValue(true)
    jest.useFakeTimers()
  })

  afterEach(() => {
    jest.clearAllTimers()
    jest.useRealTimers()
  })

  describe('Renders successfully with minimal required props', () => {
    it('renders input with placeholder', () => {
      render(<SearchBar {...defaultProps} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toBeInTheDocument()
      expect(input).toHaveAttribute('type', 'text')
    })

    it('renders with correct input value', () => {
      render(<SearchBar {...defaultProps} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveValue('')
    })
  })

  describe('Conditional rendering logic', () => {
    it('shows skeleton when isLoaded is false', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={false} />)
      const skeleton = container.querySelector('.h-12.rounded-lg:not(input)')
      const input = screen.queryByPlaceholderText('Search projects...')
      expect(input).not.toBeInTheDocument()
      expect(skeleton).toBeInTheDocument()
      expect(skeleton).toHaveClass('h-12 rounded-lg')
    })

    it('shows input when isLoaded is true', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const skeleton = container.querySelector('.h-12.rounded-lg:not(input)')
      const input = screen.getByPlaceholderText('Search projects...')
      expect(skeleton).not.toBeInTheDocument()
      expect(input).toBeInTheDocument()
    })

    it('does not show clear button when searchQuery is empty', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveValue('')
      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      expect(clearButton).not.toBeInTheDocument()
    })

    it('shows clear button when searchQuery is not empty', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.change(input, { target: { value: 'test' } })
      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      expect(clearButton).toBeInTheDocument()
    })
  })

  describe('Prop-based behavior – different props affect output', () => {
    it('uses initialValue prop as default search query', async () => {
      const initialValue = 'default search'
      render(<SearchBar {...defaultProps} isLoaded={true} initialValue={initialValue} />)
      const input = screen.getByPlaceholderText('Search projects...')

      expect(input).toHaveValue(initialValue)

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).not.toHaveBeenCalled()
      expect(sendGTMEvent).not.toHaveBeenCalled()
    })

    it('renders with custom placeholder text', () => {
      const customPlaceholder = 'Search for anything...'
      render(<SearchBar {...defaultProps} placeholder={customPlaceholder} />)
      const input = screen.getByPlaceholderText(customPlaceholder)
      expect(input).toBeInTheDocument()
      expect(input).toHaveAttribute('placeholder', customPlaceholder)
    })
  })

  describe('Auto-focus functionality', () => {
    it('should auto-focus on initial render when shouldAutoFocus is true', () => {
      ;(useShouldAutoFocusSearch as jest.Mock).mockReturnValue(true)
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveFocus()
    })

    it('should NOT auto-focus on mobile/touch devices', () => {
      ;(useShouldAutoFocusSearch as jest.Mock).mockReturnValue(false)
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).not.toHaveFocus()
    })

    it('should not lose focus on re-renders when shouldAutoFocus is true', () => {
      ;(useShouldAutoFocusSearch as jest.Mock).mockReturnValue(true)
      const { rerender } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveFocus()

      rerender(<SearchBar {...defaultProps} isLoaded={true} placeholder="New placeholder" />)
      expect(input).toHaveFocus()
    })
  })

  describe('Event handling – simulate user actions and verify callbacks', () => {
    it('calls onSearch with debounced input value', async () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'test' } })

      expect(mockOnSearch).not.toHaveBeenCalled()

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('test')
    })

    it('clears input when clear button is clicked', async () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.change(input, { target: { value: 'test' } })
      expect(input).toHaveValue('test')
      const clearButton = screen.getByRole('button', { name: 'Clear search' })
      act(() => {
        input.blur()
      })
      // NOSONAR: Verifies input lost focus before testing refocus behavior
      expect(input).not.toHaveFocus()
      fireEvent.click(clearButton)
      expect(input).toHaveValue('')
      // NOSONAR: Verifies input is refocused after clear when shouldAutoFocus is true
      expect(input).toHaveFocus()
    })

    it('does not refocus input after clear when on mobile', async () => {
      ;(useShouldAutoFocusSearch as jest.Mock).mockReturnValue(false)
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.change(input, { target: { value: 'test' } })
      const clearButton = screen.getByRole('button', { name: 'Clear search' })
      fireEvent.click(clearButton)
      expect(input).toHaveValue('')
      // NOSONAR: Verifies input is not refocused on mobile when shouldAutoFocus is false
      expect(input).not.toHaveFocus()
    })

    it('calls onSearch when input value changes', async () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.change(input, { target: { value: 'test' } })

      expect(mockOnSearch).not.toHaveBeenCalled()

      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).toHaveBeenCalledWith('test')

      fireEvent.change(input, { target: { value: 'phase' } })

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('phase')
    })

    it('maintains focus management', async () => {
      render(<SearchBar {...defaultProps} />)

      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.focus(input)
      expect(input).toHaveFocus()
    })

    it('sends GTM event when search query is not empty', async () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'test' } })

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(sendGTMEvent).toHaveBeenCalledWith({
        event: 'search',
        path: globalThis.location.pathname,
        value: 'test',
      })
    })
  })

  describe('State changes / internal logic', () => {
    it('updates searchQuery state when input value changes', async () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'new query' } })

      expect(input).toHaveValue('new query')
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).toHaveBeenCalledWith('new query')
      expect(sendGTMEvent).toHaveBeenCalledWith({
        event: 'search',
        path: globalThis.location.pathname,
        value: 'new query',
      })

      fireEvent.change(input, { target: { value: 'change query' } })

      expect(input).toHaveValue('change query')
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).toHaveBeenCalledWith('change query')
      expect(sendGTMEvent).toHaveBeenCalledWith({
        event: 'search',
        path: globalThis.location.pathname,
        value: 'change query',
      })
    })

    it('maintains internal state correctly during rapid input changes', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'a' } })
      fireEvent.change(input, { target: { value: 'ab' } })
      fireEvent.change(input, { target: { value: 'abc' } })

      expect(input).toHaveValue('abc')
    })
  })

  describe('Default values and fallbacks', () => {
    it('uses default empty string when no initialValue provided', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveValue('')
    })

    it('handles undefined props gracefully', () => {
      const minimalProps = {
        isLoaded: true,
        onSearch: mockOnSearch,
        placeholder: 'Search projects...',
      }
      render(<SearchBar {...minimalProps} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toBeInTheDocument()
      expect(input).toHaveValue('')
    })
  })

  describe('Text and content rendering', () => {
    it('renders the correct placeholder text', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toBeInTheDocument()
      expect(input).toHaveAttribute('placeholder', 'Search projects...')
      expect(input).toHaveValue('')

      fireEvent.change(input, { target: { value: 'test' } })
      expect(input).toHaveValue('test')
    })

    it('displays typed text correctly in input', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      const testValue = 'search term'
      fireEvent.change(input, { target: { value: testValue } })
      expect(input).toHaveValue(testValue)
    })
  })

  describe('Handles edge cases and invalid inputs', () => {
    it('handles empty input gracefully', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: '' } })

      expect(input).toHaveValue('')
      expect(mockOnSearch).not.toHaveBeenCalled()
      expect(sendGTMEvent).not.toHaveBeenCalled()
    })

    it('handles special characters in input', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      const specialChars = '!@#$%^&*()_+-=[]{}|;:,.<>?'
      fireEvent.change(input, { target: { value: specialChars } })

      expect(input).toHaveValue(specialChars)
    })

    it('handles very long input strings', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      const longString = 'balance'.repeat(140)
      fireEvent.change(input, { target: { value: longString } })

      expect(input).toHaveValue(longString)
    })

    it('cancels pending debounced search when clear button is clicked', async () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'edge case' } })
      expect(mockOnSearch).not.toHaveBeenCalled()

      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      fireEvent.click(clearButton)

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledTimes(1)
      expect(mockOnSearch).toHaveBeenCalledWith('')
      expect(mockOnSearch).not.toHaveBeenCalledWith('edge case')

      expect(input).toHaveValue('')
      expect(input).toHaveFocus()
    })
    it('does not send GTM event for whitespace-only input', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: '   ' } })

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('')
      expect(sendGTMEvent).not.toHaveBeenCalled()
    })
  })

  describe('Keyboard event handling on clear button', () => {
    it('clears search when Enter key is pressed on clear button', async () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'test query' } })
      expect(input).toHaveValue('test query')

      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      fireEvent.keyDown(clearButton, { key: 'Enter' })

      expect(input).toHaveValue('')
      expect(mockOnSearch).toHaveBeenCalledWith('')
      expect(input).toHaveFocus()
    })

    it('clears search when Space key is pressed on clear button', async () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'test query' } })
      expect(input).toHaveValue('test query')

      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      fireEvent.keyDown(clearButton, { key: ' ' })

      expect(input).toHaveValue('')
      expect(mockOnSearch).toHaveBeenCalledWith('')
      expect(input).toHaveFocus()
    })

    it('does not clear search when other keys are pressed on clear button', async () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'test query' } })
      expect(input).toHaveValue('test query')

      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      fireEvent.keyDown(clearButton, { key: 'Tab' })

      expect(input).toHaveValue('test query')
    })
  })

  describe('Accessibility roles and labels', () => {
    it('has the correct accessibility labels', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toBeInTheDocument()
      expect(input).toHaveAttribute('type', 'text')
      let clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      expect(clearButton).not.toBeInTheDocument()
      fireEvent.change(input, { target: { value: 'test' } })
      clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      expect(clearButton).toBeInTheDocument()
    })

    it('provides proper ARIA attributes for screen readers', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveAttribute('type', 'text')
      expect(input).toHaveAttribute('placeholder', 'Search projects...')
    })
  })

  describe('DOM structure / classNames / styles', () => {
    it('has the correct class names and styles for input', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveClass(
        'box-border',
        'h-12',
        'w-full',
        'rounded-lg',
        'border-1',
        'border-gray-300',
        'bg-white',
        'py-0',
        'pr-10',
        'pl-10',
        'text-sm',
        'leading-12',
        'text-black',
        'placeholder:leading-12',
        'placeholder:text-gray-500',
        'focus:ring-1',
        'focus:ring-blue-500',
        'focus:outline-hidden',
        'dark:border-gray-600',
        'dark:bg-gray-800',
        'dark:text-white',
        'dark:placeholder:text-gray-400',
        'dark:focus:ring-blue-300'
      )
    })

    it('has the correct class names for skeleton', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={false} />)
      const skeleton = container.querySelector('.h-12.rounded-lg:not(input)')
      expect(skeleton).toHaveClass('h-12 rounded-lg')
    })

    it('has the correct class names for clear button', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.change(input, { target: { value: 'test' } })
      const clearButton = container.querySelector('button.absolute.rounded-md[class*="right-2"]')
      expect(clearButton).toHaveClass(
        'absolute top-1/2 right-2 h-8 w-8 -translate-y-1/2 rounded-md p-1 text-gray-400 hover:bg-gray-400 hover:text-gray-200 focus:ring-2 focus:ring-gray-300 focus:outline-hidden dark:hover:bg-gray-600'
      )
    })

    it('renders the search input', () => {
      render(<SearchBar {...defaultProps} isLoaded />)

      expect(screen.getByRole('textbox')).toBeInTheDocument()
    })

    it('maintains proper DOM structure with all elements', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} />)
      const input = screen.getByPlaceholderText('Search projects...')
      const searchIcon = document.querySelector(
        String.raw`svg.pointer-events-none.absolute.left-3.top-6.h-4.w-4.-translate-y-1\/2.text-gray-400`
      )

      expect(input).toBeInTheDocument()
      expect(searchIcon).toBeInTheDocument()
    })

    it('applies className prop to the input element', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} className="rounded-none" />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveClass('rounded-none')
    })

    it('keeps rounded-lg for md:rounded-none (mobile radius, desktop flat bar)', () => {
      render(<SearchBar {...defaultProps} isLoaded={true} className="md:rounded-none" />)
      const input = screen.getByPlaceholderText('Search projects...')
      expect(input).toHaveClass('rounded-lg', 'md:rounded-none')
    })

    it('applies className prop to the skeleton when not loaded', () => {
      const { container } = render(
        <SearchBar {...defaultProps} isLoaded={false} className="rounded-none" />
      )
      const skeleton = container.querySelector('.h-12')
      expect(skeleton).toHaveClass('rounded-none')
    })

    it('renders wrapper with md:py-4 class', () => {
      const { container } = render(<SearchBar {...defaultProps} isLoaded={true} />)
      const wrapper = container.firstChild as HTMLElement
      expect(wrapper).toHaveClass('md:py-4')
    })
  })

  describe('Recent searches functionality', () => {
    it('saves search query to custom storageKey after debounce delay', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'project1' } })
      expect(localStorage.getItem('recentSearchResults:projects')).toBeNull()
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'project1',
      ])
    })

    it('shows recent searches on focus when input is empty and hides when typing', () => {
      localStorage.setItem('recentSearchResults:projects', JSON.stringify(['zap', 'juice-shop']))

      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.focus(input)
      expect(screen.getByText('Recent:')).toBeInTheDocument()
      expect(screen.getByText('Recent:').parentElement).not.toHaveClass('absolute')
      expect(screen.getByRole('button', { name: 'zap' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'juice-shop' })).toBeInTheDocument()

      fireEvent.change(input, { target: { value: 'z' } })
      expect(screen.queryByText('Recent:')).not.toBeInTheDocument()
    })

    it('keeps the input shape while recent searches render in normal flow', () => {
      localStorage.setItem('recentSearchResults:chapters', JSON.stringify(['OWASP']))

      render(
        <SearchBar
          {...defaultProps}
          className="md:rounded-none"
          storageKey="recentSearchResults:chapters"
        />
      )
      const input = screen.getByPlaceholderText('Search projects...')
      const inputClassName = input.className
      fireEvent.focus(screen.getByPlaceholderText('Search projects...'))

      const panel = screen.getByText('Recent:').parentElement?.parentElement
      expect(panel).toHaveClass('mt-1', 'rounded-lg', 'border')
      expect(panel).not.toHaveClass('absolute')
      expect(input).toHaveClass('md:rounded-none')
      expect(input.className).toBe(inputClassName)
    })

    it('selects a recent search on click and triggers onSearch immediately', () => {
      localStorage.setItem('recentSearchResults:projects', JSON.stringify(['zap', 'juice-shop']))

      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.focus(input)
      const itemButton = screen.getByRole('button', { name: 'juice-shop' })
      fireEvent.click(itemButton)

      expect(input).toHaveValue('juice-shop')
      expect(mockOnSearch).toHaveBeenCalledWith('juice-shop')
      expect(sendGTMEvent).toHaveBeenCalledWith({
        event: 'search',
        path: globalThis.location.pathname,
        value: 'juice-shop',
      })
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'juice-shop',
        'zap',
      ])
    })

    it('removes a recent search when remove button is clicked', () => {
      localStorage.setItem('recentSearchResults:projects', JSON.stringify(['zap', 'juice-shop']))

      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')
      fireEvent.focus(input)
      const removeButton = screen.getByRole('button', { name: 'Remove zap' })
      fireEvent.click(removeButton)

      expect(input).toHaveValue('')
      expect(mockOnSearch).not.toHaveBeenCalledWith('zap')

      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'juice-shop',
      ])
    })

    it('does not add empty or whitespace-only queries to recent searches', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: '   ' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([])

      fireEvent.change(input, { target: { value: '' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([])
    })
  })

  describe('Search query validation and error feedback', () => {
    it('shows validation message and blocks search/storage for invalid characters', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'project@123' } })

      expect(
        screen.getByText(
          'Only letters, numbers, spaces, hyphens, underscores, and periods are allowed.'
        )
      ).toBeInTheDocument()
      expect(screen.getByRole('alert')).not.toHaveClass('absolute')

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).not.toHaveBeenCalled()
      expect(localStorage.getItem('recentSearchResults:projects')).toBeNull()
    })

    it('hides stale results for invalid input and resumes searching after a valid query', () => {
      const onInvalidQueryChange = jest.fn()
      render(<SearchBar {...defaultProps} onInvalidQueryChange={onInvalidQueryChange} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'foo@bar' } })
      expect(onInvalidQueryChange).toHaveBeenLastCalledWith(true)

      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).not.toHaveBeenCalled()

      fireEvent.change(input, { target: { value: 'foobar' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('foobar')
      expect(onInvalidQueryChange).toHaveBeenLastCalledWith(false)
    })

    it('hides validation message when input is cleared or becomes valid', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: '@@@' } })
      expect(
        screen.getByText(
          'Only letters, numbers, spaces, hyphens, underscores, and periods are allowed.'
        )
      ).toBeInTheDocument()

      fireEvent.change(input, { target: { value: 'valid-project_1' } })
      expect(
        screen.queryByText(
          'Only letters, numbers, spaces, hyphens, underscores, and periods are allowed.'
        )
      ).not.toBeInTheDocument()

      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).toHaveBeenCalledWith('valid-project_1')
    })

    it('accepts periods in the query and triggers onSearch with it', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'OWASP.JAPAN' } })

      expect(
        screen.queryByText(
          'Only letters, numbers, spaces, hyphens, underscores, and periods are allowed.'
        )
      ).not.toBeInTheDocument()

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('OWASP.JAPAN')
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'OWASP.JAPAN',
      ])
    })

    it('normalizes decomposed Unicode to NFC before searching and saving', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'cafe\u0301' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('café')
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'café',
      ])
    })

    it('allows GraphQL-specific query characters when validation is disabled', () => {
      render(<SearchBar {...defaultProps} validateQuery={false} />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'C++' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('C++')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it('does not show validation message for whitespace-only input', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: '   ' } })

      expect(
        screen.queryByText(
          'Only letters, numbers, spaces, hyphens, underscores, and periods are allowed.'
        )
      ).not.toBeInTheDocument()
    })

    it('calls onSearch with empty string when input is cleared via keyboard', () => {
      render(<SearchBar {...defaultProps} storageKey="recentSearchResults:projects" />)
      const input = screen.getByPlaceholderText('Search projects...')

      fireEvent.change(input, { target: { value: 'zap' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(mockOnSearch).toHaveBeenCalledWith('zap')

      fireEvent.change(input, { target: { value: '' } })
      act(() => {
        jest.advanceTimersByTime(750)
      })
      expect(mockOnSearch).toHaveBeenLastCalledWith('')
      expect(JSON.parse(localStorage.getItem('recentSearchResults:projects') || '[]')).toEqual([
        'zap',
      ])
    })
  })
})
