import { Metadata } from 'next'
import React, { cache } from 'react'
import { apolloClient } from 'server/apolloClient'
import { GetRepositoryMetadataDocument } from 'types/__generated__/repositoryQueries.generated'
import { formatBreadcrumbTitle } from 'utils/breadcrumb'
import { generateSeoMetadata } from 'utils/metaconfig'
import PageLayout from 'components/PageLayout'

const getRepositoryMetadata = cache(async (organizationKey: string, repositoryKey: string) => {
  try {
    const { data } = await apolloClient.query({
      query: GetRepositoryMetadataDocument,
      variables: { organizationKey, repositoryKey },
    })
    return data
  } catch {
    return null
  }
})

export async function generateMetadata({
  params,
}: {
  params: Promise<{
    repositoryKey: string
    organizationKey: string
  }>
}): Promise<Metadata | undefined> {
  const { repositoryKey, organizationKey } = await params
  const data = await getRepositoryMetadata(organizationKey, repositoryKey)
  const repository = data?.repository

  if (!repository) {
    return {}
  }

  const canonicalOrganizationKey = repository.organization?.login || organizationKey
  const canonicalRepositoryKey = repository.key || repositoryKey

  return generateSeoMetadata({
    canonicalPath: `/organizations/${canonicalOrganizationKey}/repositories/${canonicalRepositoryKey}`,
    description: repository.description ?? `${repository.name} repository details`,
    keywords: ['owasp', 'repository', canonicalRepositoryKey, repository.name],
    title: repository.name,
  })
}

export default async function RepositoryDetailsLayout({
  children,
  params,
}: Readonly<{
  children: React.ReactNode
  params: Promise<{ repositoryKey: string; organizationKey: string }>
}>) {
  const { repositoryKey, organizationKey } = await params
  const data = await getRepositoryMetadata(organizationKey, repositoryKey)
  const repository = data?.repository
  const canonicalOrganizationKey = repository?.organization?.login || organizationKey
  const canonicalRepositoryKey = repository?.key || repositoryKey
  const repoName = repository?.name
    ? formatBreadcrumbTitle(repository.name)
    : formatBreadcrumbTitle(repositoryKey)

  return (
    <PageLayout
      title={repoName}
      path={`/organizations/${canonicalOrganizationKey}/repositories/${canonicalRepositoryKey}`}
    >
      {children}
    </PageLayout>
  )
}
