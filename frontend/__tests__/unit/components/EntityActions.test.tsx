import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRouter } from 'next/navigation'
import { ProgramStatusEnum } from 'types/__generated__/graphql'
import EntityActions from 'components/EntityActions'

// Mock next/navigation
const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  useRouter: jest.fn(),
}))

jest.mock('@apollo/client/react', () => ({
  useMutation: jest.fn(),
}))

jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

describe('EntityActions', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    ;(useRouter as jest.Mock).mockReturnValue({
      push: mockPush,
    })
    ;(useMutation as unknown as jest.Mock).mockReturnValue([jest.fn()])
  })

  describe('Program Actions - Create Module', () => {
    it('navigates to create module page when Add Module is clicked', () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const addModuleButton = screen.getByText('Add Module')
      fireEvent.click(addModuleButton)

      expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program/modules/create')
    })

    it('closes dropdown after clicking Add Module', () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const addModuleButton = screen.getByText('Add Module')
      fireEvent.click(addModuleButton)

      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Module Actions - Edit Module', () => {
    it('navigates to edit module page when Edit is clicked with moduleKey', () => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      const button = screen.getByRole('button', { name: /Module actions menu/ })
      fireEvent.click(button)

      const editButton = screen.getByText('Edit')
      fireEvent.click(editButton)

      expect(mockPush).toHaveBeenCalledWith(
        '/my/mentorship/programs/test-program/modules/test-module/edit'
      )
    })

    it('does not navigate when moduleKey is missing for edit action', () => {
      render(<EntityActions type="module" programKey="test-program" isAdmin={true} />)
      const button = screen.getByRole('button', { name: /Module actions menu/ })
      fireEvent.click(button)

      const editButton = screen.getByText('Edit')
      fireEvent.click(editButton)

      expect(mockPush).not.toHaveBeenCalled()
    })

    it('closes dropdown after clicking Edit', () => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      const button = screen.getByRole('button', { name: /Module actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const editButton = screen.getByText('Edit')
      fireEvent.click(editButton)

      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Program Status Changes - Publish', () => {
    it('calls setStatus with PUBLISHED when Publish is clicked', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Draft}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const publishButton = screen.getByText('Publish')
      fireEvent.click(publishButton)

      expect(mockSetStatus).toHaveBeenCalledWith(ProgramStatusEnum.Published)
    })

    it('shows Publish option only when status is DRAFT', () => {
      render(
        <EntityActions type="program" programKey="test-program" status={ProgramStatusEnum.Draft} />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.getByText('Publish')).toBeInTheDocument()
    })

    it('does not show Publish option when status is PUBLISHED', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.queryByText('Publish')).not.toBeInTheDocument()
    })

    it('closes dropdown after clicking Publish', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Draft}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const publishButton = screen.getByText('Publish')
      fireEvent.click(publishButton)

      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Program Status Changes - Draft (Unpublish)', () => {
    it('calls setStatus with DRAFT when Unpublish is clicked from PUBLISHED', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const unpublishButton = screen.getByText('Unpublish')
      fireEvent.click(unpublishButton)

      expect(mockSetStatus).toHaveBeenCalledWith(ProgramStatusEnum.Draft)
    })

    it('calls setStatus with DRAFT when Unpublish is clicked from COMPLETED', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Completed}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const unpublishButton = screen.getByText('Unpublish')
      fireEvent.click(unpublishButton)

      expect(mockSetStatus).toHaveBeenCalledWith(ProgramStatusEnum.Draft)
    })

    it('shows Unpublish option when status is PUBLISHED', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.getByText('Unpublish')).toBeInTheDocument()
    })

    it('shows Unpublish option when status is COMPLETED', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Completed}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.getByText('Unpublish')).toBeInTheDocument()
    })

    it('does not show Unpublish option when status is DRAFT', () => {
      render(
        <EntityActions type="program" programKey="test-program" status={ProgramStatusEnum.Draft} />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.queryByText('Unpublish')).not.toBeInTheDocument()
    })

    it('closes dropdown after clicking Unpublish', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const unpublishButton = screen.getByText('Unpublish')
      fireEvent.click(unpublishButton)

      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Program Status Changes - Completed', () => {
    it('calls setStatus with COMPLETED when Mark as Completed is clicked', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const completedButton = screen.getByText('Mark as Completed')
      fireEvent.click(completedButton)

      expect(mockSetStatus).toHaveBeenCalledWith(ProgramStatusEnum.Completed)
    })

    it('shows Mark as Completed option only when status is PUBLISHED', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.getByText('Mark as Completed')).toBeInTheDocument()
    })

    it('does not show Mark as Completed when status is DRAFT', () => {
      render(
        <EntityActions type="program" programKey="test-program" status={ProgramStatusEnum.Draft} />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.queryByText('Mark as Completed')).not.toBeInTheDocument()
    })

    it('does not show Mark as Completed when status is COMPLETED', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Completed}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(screen.queryByText('Mark as Completed')).not.toBeInTheDocument()
    })

    it('closes dropdown after clicking Mark as Completed', () => {
      const mockSetStatus = jest.fn()
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
          setStatus={mockSetStatus}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const completedButton = screen.getByText('Mark as Completed')
      fireEvent.click(completedButton)

      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Click Outside Behavior', () => {
    it('closes dropdown when clicking outside', async () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      fireEvent.mouseDown(document.body)

      await waitFor(() => {
        expect(button).toHaveAttribute('aria-expanded', 'false')
      })
    })

    it('does not close dropdown when clicking inside', () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      fireEvent.mouseDown(button)

      expect(button).toHaveAttribute('aria-expanded', 'true')
    })

    it('cleans up event listener on unmount', () => {
      const removeEventListenerSpy = jest.spyOn(document, 'removeEventListener')
      const { unmount } = render(<EntityActions type="program" programKey="test-program" />)

      unmount()

      expect(removeEventListenerSpy.mock.calls).toEqual(
        expect.arrayContaining([['mousedown', expect.any(Function)]])
      )
      removeEventListenerSpy.mockRestore()
    })
  })

  describe('Edge Cases and Error Handling', () => {
    it('handles undefined setStatus gracefully when clicking Publish', () => {
      render(
        <EntityActions type="program" programKey="test-program" status={ProgramStatusEnum.Draft} />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const publishButton = screen.getByText('Publish')
      // Should not throw error even without setStatus
      expect(() => fireEvent.click(publishButton)).not.toThrow()
    })

    it('handles undefined setStatus gracefully when clicking Unpublish', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const unpublishButton = screen.getByText('Unpublish')
      expect(() => fireEvent.click(unpublishButton)).not.toThrow()
    })

    it('handles undefined setStatus gracefully when clicking Mark as Completed', () => {
      render(
        <EntityActions
          type="program"
          programKey="test-program"
          status={ProgramStatusEnum.Published}
        />
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const completedButton = screen.getByText('Mark as Completed')
      expect(() => fireEvent.click(completedButton)).not.toThrow()
    })

    it('handles undefined status gracefully', () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      // Should still show Edit and Add Module
      expect(screen.getByText('Edit')).toBeInTheDocument()
      expect(screen.getByText('Add Module')).toBeInTheDocument()
    })
  })

  describe('Event Propagation', () => {
    it('prevents event propagation on button click', () => {
      const mockParentClick = jest.fn()
      render(
        // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
        <div onClick={mockParentClick}>
          <EntityActions type="program" programKey="test-program" />
        </div>
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      expect(mockParentClick).not.toHaveBeenCalled()
    })

    it('prevents event propagation on menu item click', () => {
      const mockParentClick = jest.fn()
      render(
        // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
        <div onClick={mockParentClick}>
          <EntityActions type="program" programKey="test-program" />
        </div>
      )
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const editButton = screen.getByText('Edit')
      fireEvent.click(editButton)

      expect(mockParentClick).not.toHaveBeenCalled()
    })
  })

  describe('handles keyboard navigation', () => {
    it('closes menu when escape key is pressed', async () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      const menu = screen.getByRole('menu')
      fireEvent.keyDown(menu, { key: 'Escape' })

      await waitFor(() => {
        expect(button).toHaveAttribute('aria-expanded', 'false')
      })
    })

    it('returns focus to trigger button when escape is pressed', async () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })
      fireEvent.click(button)

      const menu = screen.getByRole('menu')
      fireEvent.keyDown(menu, { key: 'Escape' })

      await waitFor(() => {
        expect(button).toHaveFocus()
      })
    })
  })

  it('focuses first menu item when menu opens', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const editButton = screen.getByText('Edit')
    expect(editButton).toHaveFocus()
  })

  it('navigates down through menu items with ArrowDown', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const editButton = screen.getByText('Edit')
    const addModuleButton = screen.getByText('Add Module')

    expect(editButton).toHaveFocus()

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'ArrowDown' })

    await waitFor(() => {
      expect(addModuleButton).toHaveFocus()
    })
  })

  it('navigates up through menu items with ArrowUp', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const editButton = screen.getByText('Edit')

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'ArrowDown' })
    fireEvent.keyDown(menu, { key: 'ArrowUp' })

    await waitFor(() => {
      expect(editButton).toHaveFocus()
    })
  })

  it('wraps around to last item when ArrowUp is pressed on first item', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    const menuItems = screen.getAllByRole('menuitem')

    fireEvent.keyDown(menu, { key: 'ArrowUp' })

    await waitFor(() => {
      expect(menuItems[menuItems.length - 1]).toHaveFocus()
    })
  })

  it('wraps around to first item when ArrowDown is pressed on last item', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    const menuItems = screen.getAllByRole('menuitem')

    for (let i = 0; i < menuItems.length - 1; i++) {
      fireEvent.keyDown(menu, { key: 'ArrowDown' })
    }

    fireEvent.keyDown(menu, { key: 'ArrowDown' })

    await waitFor(() => {
      expect(menuItems[0]).toHaveFocus()
    })
  })

  it('activates menu item when Enter is pressed', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'Enter' })

    expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program/edit')
  })

  it('activates menu item when Space is pressed', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: ' ' })

    expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program/edit')
  })

  it('closes menu after activating item with Enter', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'Enter' })

    await waitFor(() => {
      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  it('closes menu after activating item with Space', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: ' ' })

    await waitFor(() => {
      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  it('navigates to specific action with keyboard', async () => {
    const mockSetStatus = jest.fn()
    render(
      <EntityActions
        type="program"
        programKey="test-program"
        status={ProgramStatusEnum.Draft}
        setStatus={mockSetStatus}
      />
    )
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'ArrowDown' })
    fireEvent.keyDown(menu, { key: 'ArrowDown' })

    fireEvent.keyDown(menu, { key: 'Enter' })

    expect(mockSetStatus).toHaveBeenCalledWith(ProgramStatusEnum.Published)
  })

  it('sets appropriate tabIndex for focused and non-focused items', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menuItems = screen.getAllByRole('menuitem')

    expect(menuItems[0]).toHaveAttribute('tabIndex', '0')

    expect(menuItems[1]).toHaveAttribute('tabIndex', '-1')
  })

  it('updates tabIndex as focus changes with arrow keys', async () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menuItems = screen.getAllByRole('menuitem')
    const menu = screen.getByRole('menu')

    expect(menuItems[0]).toHaveAttribute('tabIndex', '0')

    fireEvent.keyDown(menu, { key: 'ArrowDown' })

    await waitFor(() => {
      expect(menuItems[0]).toHaveAttribute('tabIndex', '-1')
      expect(menuItems[1]).toHaveAttribute('tabIndex', '0')
    })
  })

  it('does not process keyboard events when menu is closed', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })

    expect(() => {
      fireEvent.keyDown(button, { key: 'ArrowDown' })
    }).not.toThrow()
  })

  it('navigates to edit page when enter key is pressed', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    const editButton = screen.getByText('Edit')

    expect(editButton).toHaveFocus()

    fireEvent.keyDown(menu, { key: 'Enter' })

    expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program/edit')
  })
  it('does nothing when an unhandled key is pressed', () => {
    render(<EntityActions type="program" programKey="test-program" />)
    const button = screen.getByRole('button', { name: /Program actions menu/ })
    fireEvent.click(button)

    const menu = screen.getByRole('menu')
    fireEvent.keyDown(menu, { key: 'a' })
    expect(button).toHaveAttribute('aria-expanded', 'true')
  })

  describe('Toggle Behavior', () => {
    it('closes the dropdown and resets focus when toggled off via click', () => {
      render(<EntityActions type="program" programKey="test-program" />)
      const button = screen.getByRole('button', { name: /Program actions menu/ })

      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'false')
    })
  })

  describe('Module Actions - Delete Module', () => {
    let mockDeleteMutation: jest.Mock

    beforeEach(() => {
      mockDeleteMutation = jest.fn()
      ;(useMutation as unknown as jest.Mock).mockReturnValue([mockDeleteMutation])
    })

    it('opens delete modal when Delete is clicked', () => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      const button = screen.getByRole('button', { name: /Module actions menu/ })
      fireEvent.click(button)

      const deleteButton = screen.getByText('Delete')
      fireEvent.click(deleteButton)

      expect(screen.getByText('Delete Module')).toBeInTheDocument()
      expect(screen.getByText(/Are you sure you want to delete this module/)).toBeInTheDocument()
    })

    it('closes delete modal when Cancel is clicked', async () => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      expect(screen.getByText('Delete Module')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: /Cancel/i }))

      await waitFor(() => {
        expect(screen.queryByText('Delete Module')).not.toBeInTheDocument()
      })
    })

    it('closes delete modal when Modal close button is clicked (onClose)', async () => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      expect(screen.getByText('Delete Module')).toBeInTheDocument()

      const closeButton = screen.getByRole('button', { name: /Close/i })
      fireEvent.click(closeButton)

      await waitFor(() => {
        expect(screen.queryByText('Delete Module')).not.toBeInTheDocument()
      })
    })

    it('does not do anything if moduleKey is missing on submit', async () => {
      render(<EntityActions type="module" programKey="test-program" isAdmin={true} />)
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      const confirmButton = screen.getByRole('button', { name: 'Delete' })
      fireEvent.click(confirmButton)

      expect(mockDeleteMutation).not.toHaveBeenCalled()
    })

    it('disables Cancel and Delete buttons with HeroUI isDisabled while deleting', async () => {
      let resolveDelete!: (value: { data: { deleteModule: boolean } }) => void
      const deletePromise = new Promise<{ data: { deleteModule: boolean } }>((resolve) => {
        resolveDelete = resolve
      })
      mockDeleteMutation.mockReturnValueOnce(deletePromise)

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        const cancelBtn = screen.getByRole('button', { name: /Cancel/i })
        const deleteBtn = screen.getByRole('button', { name: /Delete/i })
        expect(cancelBtn).toBeDisabled()
        expect(cancelBtn).toHaveAttribute('data-disabled', 'true')
        expect(cancelBtn).not.toHaveAttribute('tabindex')
        expect(deleteBtn).toBeDisabled()
        expect(deleteBtn).toHaveAttribute('data-disabled', 'true')
        expect(deleteBtn).not.toHaveAttribute('tabindex')
      })

      resolveDelete({ data: { deleteModule: true } })

      await waitFor(() => {
        expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program')
      })
    })

    it('handles successful module deletion', async () => {
      mockDeleteMutation.mockResolvedValueOnce({ data: { deleteModule: true } })

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      const confirmButton = screen.getByRole('button', { name: 'Delete' })
      fireEvent.click(confirmButton)

      await waitFor(() => {
        expect(mockDeleteMutation).toHaveBeenCalledWith({
          variables: { programKey: 'test-program', moduleKey: 'test-module' },
          update: expect.any(Function),
        })
        expect(addToast).toHaveBeenCalledWith({
          title: 'Success',
          description: 'Module has been deleted successfully.',
          color: 'success',
        })
        expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program')
      })
    })

    it('calls update cache function when delete is successful', async () => {
      const mockCache = {
        readQuery: jest.fn().mockReturnValue({
          managementProgramModules: [{ key: 'test-module' }, { key: 'other-module' }],
        }),
        writeQuery: jest.fn(),
      }

      mockDeleteMutation.mockImplementationOnce(({ update }) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        if (update) update(mockCache as any)
        return Promise.resolve({ data: { deleteModule: true } })
      })

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(mockCache.readQuery).toHaveBeenCalled()
        expect(mockCache.writeQuery).toHaveBeenCalledWith(
          expect.objectContaining({
            data: {
              managementProgramModules: [{ key: 'other-module' }],
            },
          })
        )
      })
    })

    it('handles mutation structural failure', async () => {
      mockDeleteMutation.mockResolvedValueOnce({ data: { deleteModule: false } })

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(addToast).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Error',
            color: 'danger',
            description: 'Failed to delete module. Please try again.',
          })
        )
      })
    })

    it('handles Permission Denied error from server', async () => {
      mockDeleteMutation.mockRejectedValueOnce(
        new Error('Permission denied: You do not have permission')
      )

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(addToast).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Error',
            color: 'danger',
            description:
              'You do not have permission to delete this module. Only program admins can delete modules.',
          })
        )
      })
    })

    it('handles Unauthorized error from server', async () => {
      mockDeleteMutation.mockRejectedValueOnce(new Error('Unauthorized request'))

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(addToast).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Error',
            color: 'danger',
            description: 'Unauthorized: You must be a program admin to delete modules.',
          })
        )
      })
    })

    it('handles a generic network error from server', async () => {
      mockDeleteMutation.mockRejectedValueOnce(new Error('Network disconnected'))

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(addToast).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Error',
            color: 'danger',
            description: 'Failed to delete module. Please try again.',
          })
        )
      })
    })

    it('skips cache update when managementProgramModules is not in cache', async () => {
      const mockCache = {
        readQuery: jest.fn().mockReturnValue(null),
        writeQuery: jest.fn(),
      }

      mockDeleteMutation.mockImplementationOnce(({ update }) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        if (update) update(mockCache as any)
        return Promise.resolve({ data: { deleteModule: true } })
      })

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(mockCache.readQuery).toHaveBeenCalled()
        expect(mockCache.writeQuery).not.toHaveBeenCalled()
        expect(mockPush).toHaveBeenCalledWith('/my/mentorship/programs/test-program')
      })
    })

    it('handles non-Error thrown values gracefully', async () => {
      mockDeleteMutation.mockRejectedValueOnce('string error')

      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          isAdmin={true}
        />
      )
      fireEvent.click(screen.getByRole('button', { name: /Module actions menu/ }))
      fireEvent.click(screen.getByText('Delete'))

      fireEvent.click(screen.getByRole('button', { name: 'Delete' }))

      await waitFor(() => {
        expect(addToast).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Error',
            color: 'danger',
            description: 'Failed to delete module. Please try again.',
          })
        )
      })
    })
  })
  describe('Role tooltip', () => {
    // Keyboard focus opens a tooltip immediately. Hover goes through a global
    // warm-up in react-aria that swallows the first hover of a run, which makes
    // hover-driven assertions order-dependent.
    it.each([
      { role: 'isAdmin', label: 'Admin actions' },
      { role: 'isMentor', label: 'Mentor actions' },
    ])('names the $label role on the module trigger', async ({ role, label }) => {
      render(
        <EntityActions
          type="module"
          programKey="test-program"
          moduleKey="test-module"
          {...{ [role]: true }}
        />
      )

      await userEvent.tab()

      expect(screen.getByRole('button', { name: /Module actions menu/ })).toHaveFocus()
      expect(await screen.findByText(label)).toBeInTheDocument()
    })

    it('names the admin role on the program trigger', async () => {
      render(<EntityActions type="program" programKey="test-program" isAdmin={true} />)

      await userEvent.tab()

      expect(await screen.findByText('Admin actions')).toBeInTheDocument()
    })

    it('shows no tooltip when no role is known', async () => {
      render(<EntityActions type="program" programKey="test-program" />)

      await userEvent.tab()

      expect(screen.getByRole('button', { name: /Program actions menu/ })).toHaveFocus()
      await waitFor(() => {
        expect(screen.queryByText(/actions$/)).not.toBeInTheDocument()
      })
    })
  })
})
