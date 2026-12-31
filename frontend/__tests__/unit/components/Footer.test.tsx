/**
 * @file Complete unit tests for the Footer component.
 * @see {@link AutoScrollToTop.test.tsx} for structural reference.
 */
import { render, screen, fireEvent } from '@testing-library/react'
import '@testing-library/jest-dom'
import React, { ReactNode } from 'react'

interface MockButtonProps {
  children: ReactNode
  onPress?: () => void
  className?: string
  disableAnimation?: boolean
  'aria-expanded'?: boolean
  'aria-controls'?: string
}

jest.mock('@heroui/button', () => ({
  Button: ({ children, onPress, className, disableAnimation, ...props }: MockButtonProps) => (
    <button
      onClick={onPress}
      className={className}
      data-disable-animation={disableAnimation}
      {...props}
    >
      {children}
    </button>
  ),
}))

jest.mock('@heroui/tooltip', () => ({
  Tooltip: ({ children, content }: { children: React.ReactNode; content?: string }) => (
    <div data-testid="tooltip" data-content={content}>
      {children}
    </div>
  ),
}))

jest.mock('react-icons/fa6', () => ({
  FaGithub: (props: React.SVGProps<SVGSVGElement>) => <svg data-testid="github-icon" {...props} />,
  FaSlack: (props: React.SVGProps<SVGSVGElement>) => <svg data-testid="slack-icon" {...props} />,
  FaChevronDown: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="chevron-down" {...props} />
  ),
  FaChevronUp: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="chevron-up" {...props} />
  ),
}))

jest.mock('utils/constants', () => ({
  footerSections: [
    {
      title: 'OWASP Nest',
      links: [
        { text: 'About', href: '/about' },
        { text: 'Contribute', href: 'https://github.com/OWASP/Nest/blob/main/CONTRIBUTING.md' },
        { text: 'Empty Href Link', href: '' }, // Empty href to test fallback
      ],
    },
    {
      title: 'Resources',
      links: [
        { text: 'Chapters', href: '/chapters/' },
        { text: 'Projects', href: '/projects/' },
        { text: 'Plain Text', isSpan: true },
      ],
    },
  ],
  footerIcons: [
    {
      icon: 'FA_GITHUB_PLACEHOLDER',
      href: 'https://github.com/owasp/nest',
      label: 'GitHub',
    },
    {
      icon: 'FA_SLACK_PLACEHOLDER',
      href: 'https://owasp.slack.com/archives/project-nest',
      label: 'Slack',
    },
  ],
}))

let mockEnv = {
  ENVIRONMENT: 'production',
  RELEASE_VERSION: '1.2.3',
}

jest.mock('utils/env.client', () => ({
  get ENVIRONMENT() {
    return mockEnv.ENVIRONMENT
  },
  get RELEASE_VERSION() {
    return mockEnv.RELEASE_VERSION
  },
}))

import { FaGithub, FaSlack } from 'react-icons/fa6'
import { footerSections, footerIcons } from 'utils/constants'
import Footer from 'components/Footer'
;(footerIcons as unknown)[0].icon = FaGithub
;(footerIcons as unknown)[1].icon = FaSlack

describe('Footer', () => {
  // Use the imported mocked constants
  const mockFooterSections = footerSections
  const mockFooterIcons = footerIcons

  const renderFooter = () => {
    return render(<Footer />)
  }

  beforeEach(() => {
    jest.clearAllMocks()
    mockEnv = {
      ENVIRONMENT: 'production',
      RELEASE_VERSION: '1.2.3',
    }
  })

  afterEach(() => {
    jest.clearAllMocks()
    jest.restoreAllMocks()
  })

  describe('Rendering & Content', () => {
    test('renders successfully with all required elements', () => {
      renderFooter()

      const footer = screen.getByRole('contentinfo')
      expect(footer).toBeInTheDocument()
      expect(footer.tagName).toBe('FOOTER')
    })

    test('renders all footer sections with correct titles', () => {
      renderFooter()

      for (const section of mockFooterSections) {
        expect(screen.getByText(section.title)).toBeInTheDocument()
      }
    })

    test('renders all section links correctly', () => {
      renderFooter()

      const regularLinks = []
      const spanElements = []

      for (const section of mockFooterSections) {
        for (const link of section.links) {
          if (link.isSpan) {
            spanElements.push(link)
          } else {
            regularLinks.push(link)
          }
        }
      }

      const externalLinks = regularLinks.filter((link) => (link.href || '/').startsWith('http'))
      const internalLinks = regularLinks.filter((link) => !(link.href || '/').startsWith('http'))

      for (const link of regularLinks) {
        const linkElement = screen.getByRole('link', { name: link.text })
        expect(linkElement).toBeInTheDocument()
        const expectedHref = link.href || '/'
        expect(linkElement).toHaveAttribute('href', expectedHref)
      }

      for (const link of externalLinks) {
        const linkElement = screen.getByRole('link', { name: link.text })
        expect(linkElement).toHaveAttribute('target', '_blank')
        expect(linkElement).toHaveAttribute('rel', 'noopener noreferrer')
      }

      for (const link of internalLinks) {
        const linkElement = screen.getByRole('link', { name: link.text })
        expect(linkElement).not.toHaveAttribute('target')
      }

      for (const link of spanElements) {
        expect(screen.getByText(link.text)).toBeInTheDocument()
      }
    })

    test('renders social media icons with correct attributes', () => {
      renderFooter()

      // Test GitHub icon
      const githubLink = screen.getByLabelText('OWASP Nest on GitHub')
      expect(githubLink).toBeInTheDocument()
      expect(githubLink).toHaveAttribute('href', 'https://github.com/owasp/nest')
      expect(githubLink).toHaveAttribute('target', '_blank')
      expect(githubLink).toHaveAttribute('rel', 'noopener noreferrer')
      expect(githubLink.querySelector('[data-testid="github-icon"]')).toBeInTheDocument()

      // Test Slack icon
      const slackLink = screen.getByLabelText('OWASP Nest on Slack')
      expect(slackLink).toBeInTheDocument()
      expect(slackLink).toHaveAttribute('href', 'https://owasp.slack.com/archives/project-nest')
      expect(slackLink).toHaveAttribute('target', '_blank')
      expect(slackLink).toHaveAttribute('rel', 'noopener noreferrer')
      expect(slackLink.querySelector('[data-testid="slack-icon"]')).toBeInTheDocument()

      // Test that all icons have basic attributes
      for (const icon of mockFooterIcons) {
        const link = screen.getByLabelText(`OWASP Nest on ${icon.label}`)
        expect(link).toBeInTheDocument()
        expect(link).toHaveAttribute('href', icon.href)
        expect(link).toHaveAttribute('target', '_blank')
        expect(link).toHaveAttribute('rel', 'noopener noreferrer')

        const iconElement = link.querySelector('svg')
        expect(iconElement).toBeInTheDocument()
      }
    })

    test('renders tooltip content and title fallback for each social link', () => {
      renderFooter()

      const tooltips = screen.getAllByTestId('tooltip')
      expect(tooltips).toHaveLength(mockFooterIcons.length)

      for (const icon of mockFooterIcons) {
        const expectedText = `OWASP Nest on ${icon.label}`
        const link = screen.getByRole('link', { name: `OWASP Nest on ${icon.label}` })

        expect(link).toHaveAttribute('title', expectedText)
        expect(link.closest('[data-testid="tooltip"]')).toHaveAttribute(
          'data-content',
          expectedText
        )
      }
    })

    test('renders copyright information with current year', () => {
      renderFooter()

      const currentYear = new Date().getFullYear()
      const copyrightText = screen.getByText((content, element) => {
        return element?.textContent === `© ${currentYear} OWASP Nest. All rights reserved.`
      })
      expect(copyrightText).toBeInTheDocument()

      const yearSpan = screen.getByText(currentYear.toString())
      expect(yearSpan).toHaveAttribute('id', 'year')
    })

    test('renders version information when RELEASE_VERSION is provided', () => {
      renderFooter()

      expect(screen.getByText('v1.2.3')).toBeInTheDocument()
    })
  })

  describe('Interactive Behavior', () => {
    test('toggles section visibility when button is clicked', () => {
      renderFooter()

      const firstSection = mockFooterSections[0]
      const button = screen.getByRole('button', { name: new RegExp(firstSection.title) })

      expect(button).toHaveAttribute('aria-expanded', 'false')

      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')

      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'false')
    })

    test('shows correct chevron icons based on section state', () => {
      renderFooter()

      const firstSection = mockFooterSections[0]
      const button = screen.getByRole('button', { name: new RegExp(firstSection.title) })

      // Initial state - should show chevron down (collapsed)
      expect(button).toHaveAttribute('aria-expanded', 'false')
      expect(button.querySelector('[data-testid="chevron-down"]')).toBeInTheDocument()
      expect(button.querySelector('[data-testid="chevron-up"]')).not.toBeInTheDocument()

      // Click to expand - should show chevron up
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'true')
      expect(button.querySelector('[data-testid="chevron-up"]')).toBeInTheDocument()
      expect(button.querySelector('[data-testid="chevron-down"]')).not.toBeInTheDocument()

      // Click to collapse - should show chevron down again
      fireEvent.click(button)
      expect(button).toHaveAttribute('aria-expanded', 'false')
      expect(button.querySelector('[data-testid="chevron-down"]')).toBeInTheDocument()
      expect(button.querySelector('[data-testid="chevron-up"]')).not.toBeInTheDocument()
    })

    test('handles multiple section toggles independently', () => {
      renderFooter()

      const buttons = screen.getAllByRole('button')

      fireEvent.click(buttons[0])
      expect(buttons[0]).toHaveAttribute('aria-expanded', 'true')
      expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')

      fireEvent.click(buttons[1])
      expect(buttons[0]).toHaveAttribute('aria-expanded', 'false')
      expect(buttons[1]).toHaveAttribute('aria-expanded', 'true')
    })
  })

  describe('Conditional Rendering', () => {
    test('renders version as link in production environment', () => {
      renderFooter()

      const versionText = screen.getByText('v1.2.3')
      const versionLink = versionText.closest('a')
      expect(versionLink).toBeInTheDocument()
      expect(versionLink).toHaveAttribute(
        'href',
        'https://github.com/OWASP/Nest/releases/tag/1.2.3'
      )
      expect(versionLink).toHaveAttribute('target', '_blank')
      expect(versionLink).toHaveAttribute('rel', 'noopener noreferrer')
    })

    test('renders version as commit link in non-production environment', () => {
      mockEnv.ENVIRONMENT = 'staging'
      mockEnv.RELEASE_VERSION = '24.2.10-12c25c5'

      renderFooter()

      const versionText = screen.getByText('v24.2.10-12c25c5')
      const versionLink = versionText.closest('a')
      expect(versionLink).toBeInTheDocument()
      expect(versionLink).toHaveAttribute('href', 'https://github.com/OWASP/Nest/commit/12c25c5')
      expect(versionLink).toHaveAttribute('target', '_blank')
      expect(versionLink).toHaveAttribute('rel', 'noopener noreferrer')

      mockEnv.ENVIRONMENT = 'production'
      mockEnv.RELEASE_VERSION = '1.2.3'
    })

    test('renders commit link for non-main branch version with suffix', () => {
      mockEnv.ENVIRONMENT = 'staging'
      mockEnv.RELEASE_VERSION = '24.2.10-12c25c5-a1b2c3d'

      renderFooter()

      const versionText = screen.getByText('v24.2.10-12c25c5-a1b2c3d')
      const versionLink = versionText.closest('a')
      expect(versionLink).toHaveAttribute('href', 'https://github.com/OWASP/Nest/commit/12c25c5')

      mockEnv.ENVIRONMENT = 'production'
      mockEnv.RELEASE_VERSION = '1.2.3'
    })

    test('handles span elements correctly', () => {
      renderFooter()

      const spanText = screen.getByText('Plain Text')
      expect(spanText.tagName).toBe('SPAN')
      expect(spanText).toHaveClass('text-slate-700', 'dark:text-slate-400')
    })
  })

  describe('Accessibility', () => {
    test('has correct ARIA attributes on buttons', () => {
      renderFooter()

      const buttons = screen.getAllByRole('button')

      for (const [index, button] of buttons.entries()) {
        const sectionTitle = mockFooterSections[index].title
        expect(button).toHaveAttribute('aria-controls', `footer-section-${sectionTitle}`)
        expect(button).toHaveAttribute('aria-expanded')
      }
    })

    test('has correct section IDs matching aria-controls', () => {
      renderFooter()

      for (const section of mockFooterSections) {
        const sectionElement = document.getElementById(`footer-section-${section.title}`)
        expect(sectionElement).toBeInTheDocument()
      }
    })

    test('has proper semantic structure', () => {
      renderFooter()

      expect(screen.getByRole('contentinfo')).toBeInTheDocument()

      for (const section of mockFooterSections) {
        const heading = screen.getByRole('heading', { name: section.title, level: 3 })
        expect(heading).toBeInTheDocument()
      }
    })

    test('has proper aria-labels for social media links', () => {
      renderFooter()
      for (const icon of mockFooterIcons) {
        const link = screen.getByLabelText(`OWASP Nest on ${icon.label}`)
        expect(link).toBeInTheDocument()
      }
    })
  })

  describe('CSS Classes and Styling', () => {
    test('applies correct base CSS classes to footer element', () => {
      renderFooter()

      const footer = screen.getByRole('contentinfo')
      expect(footer).toHaveClass(
        'mt-auto',
        'w-full',
        'border-t-1',
        'bg-owasp-blue',
        'dark:bg-slate-800',
        'xl:max-w-full'
      )
    })

    test('applies correct responsive grid classes', () => {
      renderFooter()

      const footer = screen.getByRole('contentinfo')
      const gridContainer = footer.querySelector(String.raw`.grid.w-full.sm\:grid-cols-2`)
      expect(gridContainer).toBeInTheDocument()
    })

    test('applies correct button styling classes', () => {
      renderFooter()

      const buttons = screen.getAllByRole('button')
      for (const button of buttons) {
        expect(button).toHaveClass('flex', 'w-full', 'items-center', 'justify-between')
        expect(button).toHaveAttribute('data-disable-animation', 'true')
      }
    })

    test('applies correct section content classes for collapsed/expanded states', () => {
      renderFooter()

      const button = screen.getAllByRole('button')[0]

      fireEvent.click(button)

      expect(button).toHaveAttribute('aria-expanded', 'true')
    })
  })

  describe('Edge Cases', () => {
    test('handles missing href in links gracefully', () => {
      renderFooter()

      const aboutLink = screen.getByRole('link', { name: 'About' })
      expect(aboutLink).toHaveAttribute('href', '/about')
    })

    test('handles empty href with fallback to root path', () => {
      renderFooter()

      const emptyHrefLink = screen.getByRole('link', { name: 'Empty Href Link' })
      expect(emptyHrefLink).toHaveAttribute('href', '/')
    })

    test('handles sections with span elements', () => {
      renderFooter()

      const spanElement = screen.getByText('Plain Text')
      expect(spanElement.tagName).toBe('SPAN')
      expect(spanElement.closest('a')).toBeNull()
    })
  })

  describe('Logos Section', () => {
    test('renders both Nest and OWASP logos', () => {
      renderFooter()

      const nestLogo = screen.getByAltText('Nest Logo')
      const owaspLogo = screen.getByAltText('OWASP Logo')

      expect(nestLogo).toBeInTheDocument()
      expect(owaspLogo).toBeInTheDocument()
    })

    test('renders logos with correct image sources', () => {
      renderFooter()

      const nestLogo = screen.getByAltText('Nest Logo') as HTMLImageElement
      const owaspLogo = screen.getByAltText('OWASP Logo') as HTMLImageElement

      expect(nestLogo.src).toMatch(/\/img\/logo_(light|dark)\.png/)
      expect(owaspLogo.src).toContain('/img/OWASP_logo.svg')
    })

    test('renders Nest text next to Nest logo', () => {
      renderFooter()

      expect(screen.getByText('Nest')).toBeInTheDocument()

      const nestText = screen.getByText('Nest')
      expect(nestText).toHaveClass('text-lg', 'font-semibold')
    })

    test('renders vertical separator between logos', () => {
      renderFooter()

      const footer = screen.getByRole('contentinfo')
      const separator = footer.querySelector('.h-8.w-px')

      expect(separator).toBeInTheDocument()
    })

    test('OWASP logo has dark mode invert class', () => {
      renderFooter()

      const owaspLogo = screen.getByAltText('OWASP Logo')
      expect(owaspLogo).toHaveClass('dark:invert')
    })

    test('logos section has proper accessibility attributes', () => {
      renderFooter()

      const nestLogo = screen.getByAltText('Nest Logo')
      const owaspLogo = screen.getByAltText('OWASP Logo')

      expect(nestLogo).toHaveAttribute('alt', 'Nest Logo')
      expect(owaspLogo).toHaveAttribute('alt', 'OWASP Logo')
    })

    test('Nest logo links to home', () => {
      renderFooter()

      const nestLink = screen.getByLabelText('Nest home')
      expect(nestLink).toBeInTheDocument()
      expect(nestLink).toHaveAttribute('href', '/')
      expect(nestLink).not.toHaveAttribute('target')
      expect(nestLink).not.toHaveAttribute('rel')
    })

    test('OWASP logo links to owasp.org', () => {
      renderFooter()

      const owaspLink = screen.getByLabelText('OWASP Foundation')
      expect(owaspLink).toBeInTheDocument()
      expect(owaspLink).toHaveAttribute('href', 'https://owasp.org/')
      expect(owaspLink).toHaveAttribute('target', '_blank')
      expect(owaspLink).toHaveAttribute('rel', 'noopener noreferrer')
    })
  })

  describe('Component Integration', () => {
    test('integrates properly with mocked dependencies', () => {
      renderFooter()

      const links = screen.getAllByRole('link')
      expect(links.length).toBeGreaterThan(0)

      const socialLinks = screen.getByLabelText('OWASP Nest on GitHub')
      const svgIcon = socialLinks.querySelector('svg')
      expect(svgIcon).toBeInTheDocument()

      const slackLink = screen.getByLabelText('OWASP Nest on Slack')
      const slackSvg = slackLink.querySelector('svg')
      expect(slackSvg).toBeInTheDocument()

      const buttons = screen.getAllByRole('button')
      expect(buttons.length).toBeGreaterThan(0)
      for (const button of buttons) {
        expect(button).toHaveAttribute('data-disable-animation', 'true')
      }
    })
  })
})
