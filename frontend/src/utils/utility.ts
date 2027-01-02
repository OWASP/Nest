import { type ClassValue, clsx } from 'clsx'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import { FaGlobe } from 'react-icons/fa6'
import { twMerge } from 'tailwind-merge'
import { fetchCsrfToken } from 'server/fetchCsrfToken'

import type { Chapter } from 'types/chapter'
import type { Committee } from 'types/committee'
import type { Icon } from 'types/icon'
import type { Issue } from 'types/issue'
import type { Project } from 'types/project'
import { IconKeys, ICONS, urlMappings } from 'utils/data'

dayjs.extend(relativeTime)

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

type ProjectType = Project | Issue | Committee | Chapter

export const getFilteredIcons = (project: ProjectType, params: string[]): Icon => {
  const filteredIcons = params.reduce((acc: Icon, key) => {
    const value = project[key as keyof typeof project]
    if (ICONS[key as IconKeys] && value !== undefined) {
      if (key === 'createdAt' || key === 'updatedAt') {
        // dayjs().fromNow() returns "a month ago" for invalid dates, so skip them entirely.
        if (value == null || value === '') return acc
        const date = dayjs(value as string)
        if (date.isValid()) acc[key] = date.fromNow()
      } else {
        acc[key] = value as unknown as number
      }
    }
    return acc
  }, {})

  return filteredIcons
}

const getHostname = (url: string): string | null => {
  try {
    return new URL(url).hostname.toLowerCase()
  } catch {
    return null
  }
}

export const handleSocialUrls = (relatedUrls: string[]) => {
  return relatedUrls.map((url) => {
    const hostname = getHostname(url)
    const match = hostname
      ? urlMappings.find(({ key }) => hostname === key || hostname.endsWith(`.${key}`))
      : undefined

    return match
      ? { title: match.title, icon: match.icon, url }
      : { title: 'Social Links', icon: FaGlobe, url }
  })
}

export type IndexedObject = {
  [key: string]: unknown
}

export const getCsrfToken = async (): Promise<string> => {
  const csrfToken = document.cookie
    ? document.cookie
        .split(';')
        .map((cookie) => cookie.split('='))
        .find(([key]) => key.trim() === 'csrftoken')?.[1]
        ?.trim()
    : undefined

  if (csrfToken) {
    return csrfToken
  }

  return await fetchCsrfToken()
}
