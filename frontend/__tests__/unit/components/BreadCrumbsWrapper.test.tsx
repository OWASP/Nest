import { render, screen } from '@testing-library/react'
import '@testing-library/jest-dom'
import { BreadcrumbRoot, registerBreadcrumb } from 'contexts/BreadcrumbContext'
import { usePathname } from 'next/navigation'
import React, { useEffect } from 'react'
import BreadCrumbsWrapper from 'components/BreadCrumbsWrapper'

jest.mock('next/navigation', () => ({
  usePathname: jest.fn(),
}))

// Wrapper with BreadcrumbRoot for context tests
const wrapper = ({ children }: { children: React.ReactNode }) => (
  <BreadcrumbRoot>{children}</BreadcrumbRoot>
)

// Helper component to register a breadcrumb before rendering BreadCrumbsWrapper
function BreadCrumbsWrapperWithTitle({ path, title }: Readonly<{ path: string; title: string }>) {
  useEffect(() => {
    const unregister = registerBreadcrumb({ path, title })
    return unregister
  }, [path, title])
  return <BreadCrumbsWrapper />
}

describe('BreadCrumbsWrapper', () => {
  afterEach(() => {
    jest.clearAllMocks()
  })

  describe('Route Detection - Should Hide', () => {
    test('returns null on home page', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/')

      const { container } = render(<BreadCrumbsWrapper />)
      expect(container.firstChild).toBeNull()
    })
  })

  describe('Route Detection - Should Render', () => {
    test('renders for routes with registered breadcrumbs', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/projects')

      render(<BreadCrumbsWrapperWithTitle path="/projects" title="Projects" />, { wrapper })
      expect(screen.getByText('Home')).toBeInTheDocument()
      expect(screen.getByText('Projects')).toBeInTheDocument()
    })

    test('uses registered title', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/projects/test-project-1')

      render(
        <BreadCrumbsWrapperWithTitle
          path="/projects/test-project-1"
          title="Security Scanner Tool"
        />,
        { wrapper }
      )
      // Should show registered title instead of URL slug
      expect(screen.getByText('Security Scanner Tool')).toBeInTheDocument()
    })

    test('links only to pages that exist', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/board/2025/candidates')

      render(<BreadCrumbsWrapper />, { wrapper })

      expect(screen.getByText('Home').closest('a')).toHaveAttribute('href', '/')
      for (const title of ['Board', '2025', 'Candidates']) {
        expect(screen.getByText(title).closest('a')).toBeNull()
      }
    })

    test('keeps text-only items out of the tab order', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/board/2025/candidates')

      render(<BreadCrumbsWrapper />, { wrapper })

      for (const title of ['Board', '2025']) {
        expect(screen.getByText(title).closest('a, button, [tabindex]')).toBeNull()
      }
    })

    test('keeps links to parent pages that exist', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/community/snapshots/2025-01')

      render(<BreadCrumbsWrapper />, { wrapper })

      expect(screen.getByText('Community').closest('a')).toHaveAttribute('href', '/community')
      expect(screen.getByText('Snapshots').closest('a')).toHaveAttribute(
        'href',
        '/community/snapshots'
      )
    })
  })
})
