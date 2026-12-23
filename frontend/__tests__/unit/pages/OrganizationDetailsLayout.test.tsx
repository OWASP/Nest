import { render, screen } from '@testing-library/react'
import React from 'react'
import OrganizationDetailsLayout, {
  generateMetadata,
} from 'app/organizations/[organizationKey]/layout'
import { apolloClient } from 'server/apolloClient'

jest.mock('isomorphic-dompurify', () => ({
  sanitize: jest.fn((input: string) => input),
}))

jest.mock('server/apolloClient', () => ({
  apolloClient: { query: jest.fn() },
}))

jest.mock('next/script', () => ({
  __esModule: true,
  default: ({
    id,
    type,
    dangerouslySetInnerHTML,
  }: {
    id?: string
    type?: string
    dangerouslySetInnerHTML?: { __html: string }
  }) => <script data-testid={id} type={type} dangerouslySetInnerHTML={dangerouslySetInnerHTML} />,
}))

jest.mock('components/PageLayout', () => ({
  __esModule: true,
  default: ({
    title,
    path,
    children,
  }: {
    title: string
    path?: string
    children: React.ReactNode
  }) => (
    <div data-testid="page-layout" data-title={title} data-path={path}>
      {children}
    </div>
  ),
}))

const mockQuery = apolloClient.query as jest.Mock

const mixedCaseOrg = {
  avatarUrl: 'https://avatars.githubusercontent.com/u/155815?v=4',
  createdAt: '2009-11-20T00:00:00Z',
  description: 'Open Worldwide Application Security Project',
  email: 'info@owasp.org',
  location: 'United States of America',
  login: 'OWASP',
  name: 'OWASP',
  url: 'https://github.com/owasp',
}

describe('OrganizationDetailsLayout', () => {
  afterEach(() => {
    jest.clearAllMocks()
  })

  it('uses canonical organization login for metadata canonical URL', async () => {
    mockQuery.mockResolvedValue({ data: { organization: mixedCaseOrg } })

    const metadata = await generateMetadata({
      params: Promise.resolve({ organizationKey: 'OwAsP' }),
    })

    expect(metadata?.alternates?.canonical).toBe('https://nest.owasp.org/organizations/OWASP')
  })

  it('uses canonical organization login for breadcrumb path and JSON-LD url', async () => {
    mockQuery.mockResolvedValue({ data: { organization: mixedCaseOrg } })

    const element = await OrganizationDetailsLayout({
      children: <div>child</div>,
      params: Promise.resolve({ organizationKey: 'OwAsP' }),
    })
    render(element)

    const layout = screen.getByTestId('page-layout')
    expect(layout).toHaveAttribute('data-title', 'OWASP')
    expect(layout).toHaveAttribute('data-path', '/organizations/OWASP')

    const jsonLd = JSON.parse(
      screen.getByTestId('organization-structured-data').textContent ?? '{}'
    )
    expect(jsonLd.url).toBe('https://nest.owasp.org/organizations/OWASP')
  })

  it('falls back to route param when organization lookup returns null', async () => {
    mockQuery.mockResolvedValue({ data: { organization: null } })

    const element = await OrganizationDetailsLayout({
      children: <div>child</div>,
      params: Promise.resolve({ organizationKey: 'OwAsP' }),
    })
    render(element)

    const layout = screen.getByTestId('page-layout')
    expect(layout).toHaveAttribute('data-title', 'OwAsP')
    expect(layout).toHaveAttribute('data-path', '/organizations/OwAsP')
  })
})
