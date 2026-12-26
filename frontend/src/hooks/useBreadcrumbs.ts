import { useBreadcrumb } from 'contexts/BreadcrumbContext'
import { usePathname } from 'next/navigation'
import type { BreadcrumbItem } from 'types/breadcrumb'
import { formatBreadcrumbTitle } from 'utils/breadcrumb'

export type { BreadcrumbItem } from 'types/breadcrumb'

const HIDDEN_SEGMENTS = new Set(['mentees', 'modules', 'programs', 'repositories'])
// Paths that have no page of their own, so linking to them leads to a 404.
const PATHS_WITHOUT_PAGE = [
  /^\/auth$/,
  /^\/board(\/[^/]+)?$/,
  /^\/certificates$/,
  /^\/my$/,
  /^\/my\/mentorship\/programs\/[^/]+\/modules\/[^/]+\/issues$/,
  /^\/unsubscribe$/,
]
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function hasNoPage(path: string): boolean {
  return PATHS_WITHOUT_PAGE.some((pattern) => pattern.test(path))
}

function buildBreadcrumbItems(
  pathname: string | null,
  registeredItems: BreadcrumbItem[]
): BreadcrumbItem[] {
  const registeredMap = new Map<string, BreadcrumbItem>()
  for (const item of registeredItems) {
    registeredMap.set(item.path, item)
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

    const registeredItem = registeredMap.get(currentPath)
    if (registeredItem) {
      items.push(registeredItem)
    } else if (UUID_PATTERN.test(segment)) {
      continue
    } else {
      items.push({
        title: formatBreadcrumbTitle(segment),
        path: currentPath,
        ...(hasNoPage(currentPath) && { isTextOnly: true }),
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
