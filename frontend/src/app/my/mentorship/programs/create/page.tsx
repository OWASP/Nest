'use client'
import { useMutation } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { useRouter } from 'next/navigation'
import { useSession } from 'next-auth/react'
import React, { useEffect, useState } from 'react'

import { CreateProgramDocument } from 'types/__generated__/programsMutations.generated'
import { GetMyProgramsDocument } from 'types/__generated__/programsQueries.generated'
import { ExtendedSession } from 'types/auth'
import { extractGraphQLErrors } from 'utils/helpers/handleGraphQLError'
import { parseCommaSeparated } from 'utils/parser'
import LoadingSpinner from 'components/LoadingSpinner'
import ProgramForm from 'components/ProgramForm'

const CreateProgramPage = () => {
  const router = useRouter()
  const { data: session, status } = useSession()
  const isProjectLeader = (session as ExtendedSession | undefined)?.user?.isLeader

  const [redirected, setRedirected] = useState(false)

  const [createProgram, { loading }] = useMutation(CreateProgramDocument)

  const [formData, setFormData] = useState<{
    name: string
    description: string
    menteesLimit?: number
    startedAt: string
    endedAt: string
    tags: string
    domains: string
  }>({
    name: '',
    description: '',
    menteesLimit: undefined,
    startedAt: '',
    endedAt: '',
    tags: '',
    domains: '',
  })

  useEffect(() => {
    if (status === 'loading') return

    if (!session || !isProjectLeader) {
      addToast({
        title: 'Access Denied',
        description: 'You must be project leader to create a program.',
        color: 'danger',
        variant: 'solid',
        timeout: 3000,
        shouldShowTimeoutProgress: true,
      })
      router.push('/')
      setRedirected(true)
    }
  }, [session, status, router, isProjectLeader])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    try {
      const input = {
        name: formData.name,
        description: formData.description,
        menteesLimit: Number(formData.menteesLimit ?? 0),
        startedAt: formData.startedAt,
        endedAt: formData.endedAt,
        tags: parseCommaSeparated(formData.tags),
        domains: parseCommaSeparated(formData.domains),
      }

      await createProgram({
        awaitRefetchQueries: true,
        refetchQueries: [{ query: GetMyProgramsDocument }],
        variables: { input },
      })

      addToast({
        description: 'Program created successfully!',
        title: 'Success',
        timeout: 3000,
        shouldShowTimeoutProgress: true,
        color: 'success',
        variant: 'solid',
      })

      router.push('/my/mentorship')
    } catch (err) {
      const { hasValidationErrors } = extractGraphQLErrors(err)
      if (!hasValidationErrors) {
        addToast({
          description:
            err instanceof Error ? err.message : 'Unable to complete the requested operation.',
          title: 'GraphQL Request Failed',
          timeout: 3000,
          shouldShowTimeoutProgress: true,
          color: 'danger',
          variant: 'solid',
        })
      }
      throw err
    }
  }

  if (status === 'loading' || !session || redirected) {
    return <LoadingSpinner />
  }

  return (
    <ProgramForm
      formData={formData}
      setFormData={setFormData}
      onSubmit={handleSubmit}
      loading={loading}
      title="Create Program"
      isEdit={false}
    />
  )
}

export default CreateProgramPage
