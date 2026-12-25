'use client'
import { useApolloClient } from '@apollo/client/react'
import { Autocomplete, AutocompleteItem, Switch } from '@heroui/react'
import { Select, SelectItem } from '@heroui/select'
import debounce from 'lodash/debounce'
import type React from 'react'
import { useState, useEffect, useCallback, useRef } from 'react'
import { ExperienceLevelEnum } from 'types/__generated__/graphql'
import { SearchProjectNamesDocument } from 'types/__generated__/projectQueries.generated'
import type { ValidationErrors } from 'utils/helpers/handleGraphQLError'
import { FormButtons } from 'components/forms/shared/FormButtons'
import { FormDateInput } from 'components/forms/shared/FormDateInput'
import { FormTextarea } from 'components/forms/shared/FormTextarea'
import { FormTextInput } from 'components/forms/shared/FormTextInput'
import {
  getCommonValidationRules,
  validateDescription,
  validateEndDate,
  validateName,
  validateRequired,
  validateStartDate,
} from 'components/forms/shared/formValidationUtils'
import { useFormValidation } from 'components/forms/shared/useFormValidation'

interface ModuleFormProps {
  formData: {
    description: string
    domains: string
    endedAt: string
    experienceLevel: string
    labels: string
    menteeCanManageDeadlines: boolean
    mentorLogins: string
    name: string
    projectId: string
    projectName: string
    startedAt: string
    tags: string
  }
  setFormData: React.Dispatch<React.SetStateAction<ModuleFormProps['formData']>>
  onSubmit: (e: React.FormEvent) => void
  loading: boolean
  title: string
  submitText?: string
  minDate?: string
  maxDate?: string
  validationErrors?: ValidationErrors
}

const EXPERIENCE_LEVELS = [
  { key: ExperienceLevelEnum.Beginner, label: 'Beginner' },
  { key: ExperienceLevelEnum.Intermediate, label: 'Intermediate' },
  { key: ExperienceLevelEnum.Advanced, label: 'Advanced' },
  { key: ExperienceLevelEnum.Expert, label: 'Expert' },
]

const ModuleForm = ({
  formData,
  setFormData,
  onSubmit,
  loading,
  title,
  submitText = 'Save',
  minDate,
  maxDate,
  validationErrors,
}: ModuleFormProps) => {
  const [touched, setTouched] = useState<Record<string, boolean>>({})
  const [serverErrors, setServerErrors] = useState<ValidationErrors>(validationErrors ?? {})

  useEffect(() => {
    setServerErrors(validationErrors ?? {})
  }, [validationErrors])

  const handleInputChange = (name: string, value: string) => {
    setFormData((prev) => ({ ...prev, [name]: value }))
    if (serverErrors[name]) {
      setServerErrors((prev) => {
        const next = { ...prev }
        delete next[name]
        return next
      })
    }
  }

  const handleSelectChange = (keys: React.Key | Set<React.Key> | 'all') => {
    let keySet: Set<React.Key>
    if (keys instanceof Set) {
      keySet = keys
    } else if (keys === 'all') {
      keySet = new Set()
    } else {
      keySet = new Set([keys])
    }
    const [value] = Array.from(keySet as Set<string>)
    if (value) {
      setFormData((prev) => ({ ...prev, experienceLevel: value }))
      setTouched((prev) => ({ ...prev, experienceLevel: true }))
    }
  }

  const validateNameLocal = (value: string): string | undefined => {
    if (serverErrors.name) {
      return serverErrors.name
    }
    return validateName(value)
  }

  const validateEndDateLocal = (value: string): string | undefined => {
    return validateEndDate(value, formData.startedAt)
  }

  const validateProject = (projectId: string, projectName: string): string | undefined => {
    if (!projectId || !projectName.trim()) {
      return 'Project is required'
    }
    return undefined
  }

  const validateExperienceLevel = (value: string): string | undefined => {
    return validateRequired(value, 'Experience level')
  }

  const errors = useFormValidation(
    [
      ...getCommonValidationRules(formData, touched, validateNameLocal, validateEndDateLocal),
      {
        field: 'projectId',
        shouldValidate: touched.projectId ?? false,
        validator: () => validateProject(formData.projectId, formData.projectName),
      },
      {
        field: 'experienceLevel',
        shouldValidate: touched.experienceLevel ?? false,
        validator: () => validateExperienceLevel(formData.experienceLevel),
      },
    ],
    [formData, touched, serverErrors]
  )

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()

    const allFields = [
      'name',
      'description',
      'startedAt',
      'endedAt',
      'projectId',
      'experienceLevel',
    ]
    const newTouched: Record<string, boolean> = {}
    allFields.forEach((field) => {
      newTouched[field] = true
    })
    setTouched(newTouched)

    const nameError = validateName(formData.name)
    const descriptionError = validateDescription(formData.description)
    const startDateError = validateStartDate(formData.startedAt)
    const endDateError = validateEndDateLocal(formData.endedAt)
    const projectError = validateProject(formData.projectId, formData.projectName)
    const experienceLevelError = validateExperienceLevel(formData.experienceLevel)

    if (
      nameError ||
      descriptionError ||
      startDateError ||
      endDateError ||
      projectError ||
      experienceLevelError
    ) {
      return
    }

    onSubmit(e)
  }

  return (
    <div className="text-text module-form-container flex w-full flex-col items-center justify-normal p-5">
      <div className="mb-8 text-left">
        <h1 className="mb-2 text-4xl font-bold text-gray-800 dark:text-gray-200">{title}</h1>
      </div>

      <div className="w-full max-w-4xl overflow-hidden rounded-2xl bg-white shadow-2xl dark:bg-[#212529]">
        <form onSubmit={handleSubmit} noValidate>
          <div className="flex flex-col gap-8 p-8">
            {/* Basic Information */}
            <section className="flex flex-col gap-6">
              <div className="grid grid-cols-1 gap-6 text-gray-600 lg:grid-cols-2 dark:text-gray-300">
                <FormTextInput
                  id="module-name"
                  label="Name"
                  placeholder="Enter module name"
                  value={formData.name}
                  onValueChange={(value) => {
                    handleInputChange('name', value)
                    setTouched((prev) => ({ ...prev, name: true }))
                  }}
                  error={errors.name || serverErrors.name}
                  touched={touched.name || Boolean(serverErrors.name)}
                  required
                  className="w-full min-w-0 lg:col-span-2"
                />

                <FormTextarea
                  id="module-description"
                  label="Description"
                  placeholder="Enter module description"
                  value={formData.description}
                  onChange={(e) => {
                    handleInputChange('description', e.target.value)
                    setTouched((prev) => ({ ...prev, description: true }))
                  }}
                  error={errors.description || serverErrors.description}
                  touched={touched.description || Boolean(serverErrors.description)}
                  required
                />
              </div>
            </section>

            {/* Configuration */}
            <section className="flex flex-col gap-6 text-gray-600 dark:text-gray-300">
              <div className="module-config-grid grid gap-6">
                <FormDateInput
                  id="module-start-date"
                  label="Start Date"
                  value={formData.startedAt}
                  onValueChange={(value) => {
                    handleInputChange('startedAt', value)
                    setTouched((prev) => ({ ...prev, startedAt: true }))
                  }}
                  error={errors.startedAt || serverErrors.startedAt}
                  touched={touched.startedAt || Boolean(serverErrors.startedAt)}
                  required
                  min={minDate}
                  max={maxDate}
                />
                <FormDateInput
                  id="module-end-date"
                  label="End Date"
                  value={formData.endedAt}
                  onValueChange={(value) => {
                    handleInputChange('endedAt', value)
                    setTouched((prev) => ({ ...prev, endedAt: true }))
                  }}
                  error={errors.endedAt || serverErrors.endedAt}
                  touched={touched.endedAt || Boolean(serverErrors.endedAt)}
                  required
                  min={formData.startedAt || minDate || undefined}
                  max={maxDate}
                />
                <div className="w-full min-w-0" style={{ maxWidth: '100%', overflow: 'hidden' }}>
                  <Select
                    id="experienceLevel"
                    label="Experience Level"
                    labelPlacement="outside"
                    selectedKeys={
                      formData.experienceLevel ? new Set([formData.experienceLevel]) : new Set()
                    }
                    onSelectionChange={handleSelectChange}
                    isRequired
                    isInvalid={touched.experienceLevel && !!errors.experienceLevel}
                    errorMessage={touched.experienceLevel ? errors.experienceLevel : undefined}
                    classNames={{
                      base: 'w-full min-w-0',
                      label: 'text-sm font-semibold text-gray-600 dark:text-gray-300',
                      trigger: 'bg-gray-50 dark:bg-gray-800 text-gray-800 dark:text-gray-200',
                      value: 'text-gray-800 dark:text-gray-200',
                      helperWrapper: 'min-w-0 max-w-full w-full',
                      errorMessage: 'break-words whitespace-normal max-w-full w-full',
                    }}
                  >
                    {EXPERIENCE_LEVELS.map((lvl) => (
                      <SelectItem key={lvl.key}>{lvl.label}</SelectItem>
                    ))}
                  </Select>
                </div>
              </div>
            </section>

            {/* Additional Details */}
            <section className="flex flex-col gap-6">
              <div className="grid grid-cols-1 gap-6 text-gray-600 lg:grid-cols-2 dark:text-gray-300">
                <FormTextInput
                  id="module-domains"
                  label="Domains"
                  placeholder="AI, Web Development"
                  value={formData.domains}
                  onValueChange={(value) => handleInputChange('domains', value)}
                />
                <FormTextInput
                  id="module-tags"
                  label="Tags"
                  placeholder="javascript, react"
                  value={formData.tags}
                  onValueChange={(value) => handleInputChange('tags', value)}
                />
                <FormTextInput
                  id="module-labels"
                  label="Labels"
                  placeholder="good first issue, bug, enhancement"
                  value={formData.labels}
                  onValueChange={(value) => handleInputChange('labels', value)}
                />
                <div className="w-full min-w-0" style={{ maxWidth: '100%', overflow: 'hidden' }}>
                  <ProjectSelector
                    value={formData.projectId}
                    defaultName={formData.projectName}
                    onProjectChange={(id, name) => {
                      setFormData((prev) => ({
                        ...prev,
                        projectId: id ?? '',
                        projectName: name,
                      }))
                      setTouched((prev) => ({ ...prev, projectId: true }))
                      if (serverErrors.projectId) {
                        setServerErrors((prev) => {
                          const next = { ...prev }
                          delete next.projectId
                          return next
                        })
                      }
                    }}
                    isInvalid={
                      (touched.projectId && !!errors.projectId) || Boolean(serverErrors.projectId)
                    }
                    errorMessage={
                      (touched.projectId ? errors.projectId : undefined) || serverErrors.projectId
                    }
                  />
                </div>
                <FormTextInput
                  id="module-mentor-logins"
                  label="Mentor GitHub Usernames"
                  placeholder="johndoe, jane-doe"
                  value={formData.mentorLogins}
                  onValueChange={(value) => {
                    handleInputChange('mentorLogins', value)
                    setTouched((prev) => ({ ...prev, mentorLogins: true }))
                  }}
                  error={serverErrors.mentorLogins}
                  touched={touched.mentorLogins || Boolean(serverErrors.mentorLogins)}
                  className="w-full min-w-0 lg:col-span-2"
                />
                <div className="flex w-full min-w-0 items-center gap-3 lg:col-span-2">
                  <Switch
                    aria-label="Mentees can manage deadlines"
                    isSelected={formData.menteeCanManageDeadlines}
                    onValueChange={(value) =>
                      setFormData((prev) => ({ ...prev, menteeCanManageDeadlines: value }))
                    }
                  />
                  <div>
                    <p className="text-sm font-semibold text-gray-600 dark:text-gray-300">
                      Mentees can manage deadlines
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Allow enrolled mentees to set or update deadlines on issues assigned only to
                      them in this module.
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <FormButtons loading={loading} submitText={submitText} />
          </div>
        </form>
      </div>
    </div>
  )
}

export default ModuleForm

type ProjectSelectorProps = {
  value: string
  defaultName: string
  onProjectChange: (id: string | null, name: string) => void
  isInvalid?: boolean
  errorMessage?: string
}

export const ProjectSelector = ({
  value,
  defaultName,
  onProjectChange,
  isInvalid,
  errorMessage,
}: ProjectSelectorProps) => {
  const client = useApolloClient()
  const [inputValue, setInputValue] = useState(defaultName || '')
  const [items, setItems] = useState<{ id: string; name: string }[]>([])
  const [isLoading, setIsLoading] = useState(false)
  // Bumped before every new search (and on unmount) so stale in-flight responses are ignored.
  const requestGeneration = useRef(0)

  useEffect(() => {
    if (value && defaultName && defaultName !== inputValue) {
      setInputValue(defaultName)
    } else if (!value && !defaultName && inputValue) {
      setInputValue('')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [defaultName, value])

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const fetchSuggestions = useCallback(
    debounce(async (query: string) => {
      const generation = requestGeneration.current
      const isStale = () => generation !== requestGeneration.current
      setIsLoading(true)
      try {
        const { data } = await client.query({
          query: SearchProjectNamesDocument,
          variables: { query: query.trim() },
        })
        if (isStale()) return

        const projects = data?.searchProjects || []
        const filtered = projects.filter((proj) => proj.id !== value)
        setItems(filtered.slice(0, 5))
      } catch (err) {
        if (isStale()) return
        // eslint-disable-next-line no-console
        console.error(
          'Error fetching project suggestions:',
          err instanceof Error ? err.message : String(err),
          err
        )
        setItems([])
      } finally {
        if (!isStale()) setIsLoading(false)
      }
    }, 300),
    [client, value]
  )

  // Trigger search suggestions on user input
  useEffect(() => {
    if (inputValue.trim().length < 2) {
      // Nothing to search for, so clear right away instead of waiting for the debounce.
      // Keep the same empty array to avoid a render loop if this effect re-runs.
      setItems((current) => (current.length === 0 ? current : []))
      setIsLoading(false)
    } else {
      fetchSuggestions(inputValue)
    }
    return () => {
      fetchSuggestions.cancel()
      requestGeneration.current += 1
    }
  }, [inputValue, fetchSuggestions])

  const handleSelectionChange = (keys: React.Key | null) => {
    const selectedKey = keys as string
    if (selectedKey) {
      const selectedProject = items.find((item) => item.id === selectedKey)
      if (selectedProject) {
        setInputValue(selectedProject.name)
        onProjectChange(selectedProject.id, selectedProject.name)
      }
    } else if (!value) {
      // Selection cleared
      setInputValue('')
      onProjectChange(null, '')
    }
  }

  const handleInputChange = (newValue: string) => {
    setInputValue(newValue)
    onProjectChange(null, newValue)
  }

  // Don't show validation error while user is actively typing (has text but no project selected)
  const isTyping = inputValue.trim() !== '' && !value
  const displayError = isTyping ? undefined : errorMessage
  const shouldShowInvalid = isTyping ? false : isInvalid

  return (
    <div className="w-full min-w-0" style={{ maxWidth: '100%', overflow: 'hidden' }}>
      <Autocomplete
        id="projectSelector"
        label="Project Name"
        labelPlacement="outside"
        placeholder="Start typing project name..."
        inputValue={inputValue}
        selectedKey={value || null}
        onInputChange={handleInputChange}
        onSelectionChange={handleSelectionChange}
        menuTrigger="input"
        isRequired
        isInvalid={shouldShowInvalid}
        errorMessage={displayError}
        isLoading={isLoading}
        allowsCustomValue={false}
        classNames={{
          base: 'w-full min-w-0',
          selectorButton: 'hidden',
        }}
        inputProps={{
          classNames: {
            label: 'text-sm font-semibold text-gray-600 dark:text-gray-300',
            input: 'text-gray-800 dark:text-gray-200',
            inputWrapper: 'bg-gray-50 dark:bg-gray-800',
            helperWrapper: 'min-w-0 max-w-full w-full',
            errorMessage: 'break-words whitespace-normal max-w-full w-full',
          },
        }}
        clearButtonProps={{
          'aria-label': 'clear selected project',
        }}
      >
        {items.map((project) => (
          <AutocompleteItem key={project.id} textValue={project.name}>
            {project.name}
          </AutocompleteItem>
        ))}
      </Autocomplete>
    </div>
  )
}
