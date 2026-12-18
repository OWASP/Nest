import { render, screen } from '@testing-library/react'
import React from 'react'
import RepositoryDetailsLayout, {
  generateMetadata,
} from 'app/organizations/[organizationKey]/repositories/[repositoryKey]/layout'
import { apolloClient } from 'server/apolloClient'

jest.mock('server/apolloClient', () => ({
  apolloClient: { query: jest.fn() },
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

const mockRepository = {
  id: 'repo-1',
  description: 'Your gateway to OWASP.',
  key: 'nest',
  name: 'Nest',
  organization: {
    id: 'org-1',
    login: 'OWASP',
  },
}

describe('RepositoryDetailsLayout', () => {
  afterEach(() => {
    jest.clearAllMocks()
  })

  it('uses canonical organization login and repository key for metadata canonical URL', async () => {
    mockQuery.mockResolvedValue({ data: { repository: mockRepository } })

    const metadata = await generateMetadata({
      params: Promise.resolve({ organizationKey: 'owasp', repositoryKey: 'Nest' }),
    })

    expect(metadata?.alternates?.canonical).toBe(
      'https://nest.owasp.org/organizations/OWASP/repositories/nest'
    )
    expect(metadata?.keywords).toContain('nest')
  })

  it('uses canonical organization login and repository key for breadcrumb path', async () => {
    mockQuery.mockResolvedValue({ data: { repository: mockRepository } })

    const element = await RepositoryDetailsLayout({
      children: <div>child</div>,
      params: Promise.resolve({ organizationKey: 'owasp', repositoryKey: 'Nest' }),
    })
    render(element)

    const layout = screen.getByTestId('page-layout')
    expect(layout).toHaveAttribute('data-title', 'Nest')
    expect(layout).toHaveAttribute('data-path', '/organizations/OWASP/repositories/nest')
  })

  it('falls back to route params when repository lookup returns null', async () => {
    mockQuery.mockResolvedValue({ data: { repository: null } })

    const element = await RepositoryDetailsLayout({
      children: <div>child</div>,
      params: Promise.resolve({ organizationKey: 'missing-org', repositoryKey: 'missing-repo' }),
    })
    render(element)

    const layout = screen.getByTestId('page-layout')
    expect(layout).toHaveAttribute(
      'data-path',
      '/organizations/missing-org/repositories/missing-repo'
    )
  })
})
