import { useBreadcrumb } from 'contexts/BreadcrumbContext'
import { usePathname } from 'next/navigation'
import type { BreadcrumbItem } from 'types/breadcrumb'
import { formatBreadcrumbTitle } from 'utils/breadcrumb'

export type { BreadcrumbItem } from 'types/breadcrumb'

const HIDDEN_SEGMENTS = new Set(['mentees', 'modules', 'programs', 'repositories'])
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const CASE_INSENSITIVE_PATH_PATTERN = /^\/organizations\/[^/]+(?:\/repositories\/[^/]+)?$/i

function buildBreadcrumbItems(
  pathname: string | null,
  registeredItems: BreadcrumbItem[]
): BreadcrumbItem[] {
  const registeredMap = new Map<string, BreadcrumbItem>()
  const caseInsensitiveMap = new Map<string, BreadcrumbItem>()
  for (const item of registeredItems) {
    registeredMap.set(item.path, item)
    if (CASE_INSENSITIVE_PATH_PATTERN.test(item.path)) {
      caseInsensitiveMap.set(item.path.toLowerCase(), item)
    }
  }

  const items: BreadcrumbItem[] = [registeredMap.get('/') ?? { title: 'Home', path: '/' }]

  if (!pathname || pathname === '/') {
    return items
  }

  const segments = pathname.split('/').filter(Boolean)
  let currentPath = ''

  for (const segment of segments) {
    currentPath = `${currentPath}/${segment}`

    if (HIDDEN_SEGMENTS.has(segment)) {
      continue
    }

    const registeredItem =
      registeredMap.get(currentPath) ??
      (CASE_INSENSITIVE_PATH_PATTERN.test(currentPath)
        ? caseInsensitiveMap.get(currentPath.toLowerCase())
        : undefined)
    if (registeredItem) {
      items.push(registeredItem)
    } else if (UUID_PATTERN.test(segment)) {
      continue
    } else {
      items.push({
        title: formatBreadcrumbTitle(segment),
        path: currentPath,
      })
    }
  }

  return items
}

export function useBreadcrumbs(): BreadcrumbItem[] {
  const pathname = usePathname()
  const registeredItems = useBreadcrumb()

  return buildBreadcrumbItems(pathname, registeredItems)
}
