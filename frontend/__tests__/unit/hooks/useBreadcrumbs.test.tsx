import { renderHook, act } from '@testing-library/react'
import { BreadcrumbRoot, registerBreadcrumb } from 'contexts/BreadcrumbContext'
import { useBreadcrumbs } from 'hooks/useBreadcrumbs'
import { usePathname } from 'next/navigation'
import React from 'react'

jest.mock('next/navigation', () => ({
  usePathname: jest.fn(),
}))

// Helper wrapper with BreadcrumbRoot
const wrapper = ({ children }: { children: React.ReactNode }) => (
  <BreadcrumbRoot>{children}</BreadcrumbRoot>
)

describe('useBreadcrumbs', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  describe('Hybrid Pattern (registered + auto-generated)', () => {
    test('returns Home for root path', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([{ title: 'Home', path: '/' }])
    })

    test('auto-generates breadcrumbs from URL when no items registered', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/members')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Members', path: '/members' },
      ])
    })

    test('uses registered title when available', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/projects/test-project')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      let unregister: () => void
      act(() => {
        unregister = registerBreadcrumb({ title: 'Test Project', path: '/projects/test-project' })
      })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Projects', path: '/projects' },
        { title: 'Test Project', path: '/projects/test-project' },
      ])

      act(() => {
        unregister()
      })
    })

    test('merges registered and auto-generated items', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/organizations/test-org/repositories/test-repo')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      const unregisterFns: (() => void)[] = []
      act(() => {
        unregisterFns.push(
          registerBreadcrumb({ title: 'Test Organization', path: '/organizations/test-org' }),
          registerBreadcrumb({
            title: 'Test Repository',
            path: '/organizations/test-org/repositories/test-repo',
          })
        )
      })

      // Note: 'repositories' segment is hidden (in HIDDEN_SEGMENTS)
      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Organizations', path: '/organizations' },
        { title: 'Test Organization', path: '/organizations/test-org' },
        { title: 'Test Repository', path: '/organizations/test-org/repositories/test-repo' },
      ])

      act(() => {
        for (const fn of unregisterFns) {
          fn()
        }
      })
    })

    test('matches registered breadcrumb items case-insensitively and preserves canonical path', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/organizations/owasp/repositories/Nest')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      const unregisterFns: (() => void)[] = []
      act(() => {
        unregisterFns.push(
          registerBreadcrumb({ title: 'OWASP', path: '/organizations/OWASP' }),
          registerBreadcrumb({ title: 'Nest', path: '/organizations/OWASP/repositories/nest' })
        )
      })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Organizations', path: '/organizations' },
        { title: 'OWASP', path: '/organizations/OWASP' },
        { title: 'Nest', path: '/organizations/OWASP/repositories/nest' },
      ])

      act(() => {
        for (const fn of unregisterFns) {
          fn()
        }
      })
    })

    test('keeps non-organization breadcrumb matching case-sensitive', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/custom/Foo')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      const unregisterFns: (() => void)[] = []
      act(() => {
        unregisterFns.push(
          registerBreadcrumb({ title: 'Upper Foo', path: '/custom/Foo' }),
          registerBreadcrumb({ title: 'Lower foo', path: '/custom/foo' })
        )
      })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Custom', path: '/custom' },
        { title: 'Upper Foo', path: '/custom/Foo' },
      ])

      act(() => {
        for (const fn of unregisterFns) {
          fn()
        }
      })
    })
  })

  describe('HIDDEN_SEGMENTS', () => {
    test('shows Community in breadcrumbs for paths under /community', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/community/forum')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Community', path: '/community' },
        { title: 'Forum', path: '/community/forum' },
      ])
    })
    test('hides mentees and other HIDDEN_SEGMENTS but keeps Community visible', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/community/mentees/profile')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      const titles = result.current.map((item) => item.title)
      expect(titles).not.toContain('Mentees')
      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Community', path: '/community' },
        { title: 'Profile', path: '/community/mentees/profile' },
      ])
    })
  })

  describe('Edge cases', () => {
    test('handles null pathname', () => {
      ;(usePathname as jest.Mock).mockReturnValue(null)

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([{ title: 'Home', path: '/' }])
    })

    test('formats hyphenated URL segments', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/test-page/test-section')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Test Page', path: '/test-page' },
        { title: 'Test Section', path: '/test-page/test-section' },
      ])
    })
  })

  describe('UUID segment handling', () => {
    test('hides unregistered UUID segments from breadcrumbs', () => {
      ;(usePathname as jest.Mock).mockReturnValue(
        '/unsubscribe/ae5476d1-2676-4a79-8ada-ac2f0c36ff4a'
      )

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Unsubscribe', path: '/unsubscribe' },
      ])
    })

    test('shows registered UUID segments with custom title', () => {
      ;(usePathname as jest.Mock).mockReturnValue(
        '/unsubscribe/ae5476d1-2676-4a79-8ada-ac2f0c36ff4a'
      )

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      let unregister: () => void
      act(() => {
        unregister = registerBreadcrumb({
          title: 'My Weekly Digest',
          path: '/unsubscribe/ae5476d1-2676-4a79-8ada-ac2f0c36ff4a',
        })
      })

      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Unsubscribe', path: '/unsubscribe' },
        { title: 'My Weekly Digest', path: '/unsubscribe/ae5476d1-2676-4a79-8ada-ac2f0c36ff4a' },
      ])

      act(() => {
        unregister()
      })
    })

    test('hides uppercase UUID segments', () => {
      ;(usePathname as jest.Mock).mockReturnValue('/page/AE5476D1-2676-4A79-8ADA-AC2F0C36FF4A')

      const { result } = renderHook(() => useBreadcrumbs(), { wrapper })

      const titles = result.current.map((item) => item.title)
      expect(titles).not.toContain('AE5476D1-2676-4A79-8ADA-AC2F0C36FF4A')
      expect(result.current).toEqual([
        { title: 'Home', path: '/' },
        { title: 'Page', path: '/page' },
      ])
    })
  })
})
