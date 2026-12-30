import { render, screen } from '@testing-library/react'
import type { EntityChannelLink } from 'utils/entityChannels'
import EntityChannelLinks from 'components/EntityChannelLinks'

describe('EntityChannelLinks', () => {
  it('renders valid Slack channel links with expected attributes and icon', () => {
    const channels: EntityChannelLink[] = [
      { externalId: 'C123456', name: 'project-nest', platform: 'slack' },
      { externalId: 'C789012', name: 'community', platform: 'Slack' },
    ]

    render(<EntityChannelLinks channels={channels} />)

    const firstLink = screen.getByRole('link', { name: 'slack channel #project-nest' })
    expect(firstLink).toHaveAttribute('href', 'https://owasp.slack.com/archives/C123456')
    expect(firstLink).toHaveAttribute('target', '_blank')
    expect(firstLink).toHaveAttribute('rel', 'noopener noreferrer')
    expect(firstLink).toHaveClass('inline-flex', 'items-center', 'gap-1', 'text-blue-400')
    expect(firstLink).toHaveTextContent('#project-nest')

    const firstIcon = firstLink.querySelector('svg')
    expect(firstIcon).toBeInTheDocument()
    expect(firstIcon).toHaveAttribute('aria-hidden', 'true')
    expect(firstIcon).toHaveClass('h-4', 'w-4', 'shrink-0', 'grayscale')

    const secondLink = screen.getByRole('link', { name: 'Slack channel #community' })
    expect(secondLink).toHaveAttribute('href', 'https://owasp.slack.com/archives/C789012')
    expect(secondLink).toHaveTextContent('#community')
  })

  it('skips channels when getEntityChannelUrl returns null', () => {
    const channels: EntityChannelLink[] = [
      { externalId: 'C123456', name: 'project-nest', platform: 'slack' },
      { externalId: 'D999999', name: 'discord-room', platform: 'discord' },
      { externalId: '', name: 'missing-id', platform: 'slack' },
      { externalId: 'U000111', name: 'unknown-platform', platform: 'matrix' },
    ]

    render(<EntityChannelLinks channels={channels} />)

    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('aria-label', 'slack channel #project-nest')
    expect(screen.queryByText('#discord-room')).not.toBeInTheDocument()
    expect(screen.queryByText('#missing-id')).not.toBeInTheDocument()
    expect(screen.queryByText('#unknown-platform')).not.toBeInTheDocument()
  })

  it('renders wrapper container with no links when channels array is empty', () => {
    const { container } = render(<EntityChannelLinks channels={[]} />)

    const wrapper = container.firstChild as HTMLElement
    expect(wrapper).toBeInTheDocument()
    expect(wrapper).toHaveClass('inline-flex', 'flex-wrap', 'items-center', 'gap-3')
    expect(screen.queryAllByRole('link')).toHaveLength(0)
  })
})
