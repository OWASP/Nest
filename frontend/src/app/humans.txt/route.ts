import { print } from 'graphql'
import { NextResponse } from 'next/server'
import { fetchCsrfTokenServer } from 'server/fetchCsrfTokenServer'
import { GET_ABOUT_PAGE_DATA } from 'server/queries/aboutQueries'

const PROJECT_KEY = 'nest'
const LEADER_LOGINS = ['arkid15r', 'kasya', 'mamicidal'] as const
const CONTRIBUTORS_LIMIT = 100
const CACHE_SECONDS = 86400

export const revalidate = 86400

type AboutUser = {
  id: string
  login: string
  name: string | null
  avatarUrl: string | null
}

type AboutQueryResponse = {
  data?: {
    topContributors?: AboutUser[] | null
    leader1?: AboutUser | null
    leader2?: AboutUser | null
    leader3?: AboutUser | null
  }
  errors?: Array<{ message: string }>
}

const formatPerson = (user: AboutUser, role?: string): string => {
  const lines = [`Name: ${user.name?.trim() || user.login}`]
  if (role) {
    lines.push(`Role: ${role}`)
  }
  lines.push(`GitHub: https://github.com/${user.login}`)
  return lines.join('\n')
}

const formatHumansTxt = (leaders: AboutUser[], contributors: AboutUser[]): string => {
  const leaderSet = new Set(leaders.map((leader) => leader.login.toLowerCase()))
  const uniqueContributors = contributors.filter(
    (contributor) => !leaderSet.has(contributor.login.toLowerCase())
  )

  const sections: string[] = []

  if (leaders.length > 0) {
    sections.push(
      ['/* TEAM */', ...leaders.map((leader) => formatPerson(leader, 'Project Leader'))].join(
        '\n\n'
      )
    )
  }

  if (uniqueContributors.length > 0) {
    sections.push(
      [
        '/* CONTRIBUTORS */',
        ...uniqueContributors.map((contributor) => formatPerson(contributor)),
      ].join('\n\n')
    )
  }

  sections.push(
    [
      '/* SITE */',
      'Project: OWASP Nest',
      'URL: https://nest.owasp.org',
      'Repository: https://github.com/OWASP/Nest',
      'Contributing: https://github.com/OWASP/Nest/blob/main/CONTRIBUTING.md',
    ].join('\n')
  )

  return `${sections.join('\n\n')}\n`
}

export async function GET() {
  const graphqlUrl = process.env.NEXT_SERVER_GRAPHQL_URL
  if (!graphqlUrl) {
    return new NextResponse('Service unavailable\n', {
      status: 503,
      headers: {
        'Cache-Control': 'no-store',
        'Content-Type': 'text/plain; charset=utf-8',
      },
    })
  }

  try {
    const csrfToken = await fetchCsrfTokenServer()
    const response = await fetch(graphqlUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Cookie: csrfToken ? `csrftoken=${csrfToken}` : '',
        'X-CSRFToken': csrfToken ?? '',
      },
      body: JSON.stringify({
        query: print(GET_ABOUT_PAGE_DATA),
        variables: {
          projectKey: PROJECT_KEY,
          excludedUsernames: [...LEADER_LOGINS],
          hasFullName: false,
          limit: CONTRIBUTORS_LIMIT,
          leader1: LEADER_LOGINS[0],
          leader2: LEADER_LOGINS[1],
          leader3: LEADER_LOGINS[2],
        },
      }),
      next: { revalidate: CACHE_SECONDS },
    })

    if (!response.ok) {
      throw new Error(`GraphQL request failed: ${response.status} ${response.statusText}`)
    }

    const payload = (await response.json()) as AboutQueryResponse
    if (payload.errors?.length) {
      throw new Error(payload.errors[0].message)
    }

    const data = payload.data
    const leaders = [data?.leader1, data?.leader2, data?.leader3].filter(
      (user): user is AboutUser => Boolean(user?.login)
    )
    const contributors = (data?.topContributors ?? []).filter(
      (user): user is AboutUser => Boolean(user?.login)
    )

    return new NextResponse(formatHumansTxt(leaders, contributors), {
      status: 200,
      headers: {
        'Cache-Control': `public, max-age=${CACHE_SECONDS}, s-maxage=${CACHE_SECONDS}, stale-while-revalidate=${CACHE_SECONDS}`,
        'Content-Type': 'text/plain; charset=utf-8',
      },
    })
  } catch {
    return new NextResponse('Unable to generate humans.txt\n', {
      status: 503,
      headers: {
        'Cache-Control': 'no-store',
        'Content-Type': 'text/plain; charset=utf-8',
      },
    })
  }
}
