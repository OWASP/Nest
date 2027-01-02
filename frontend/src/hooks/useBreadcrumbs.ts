import { useBreadcrumb } from 'contexts/BreadcrumbContext'
import { usePathname } from 'next/navigation'
import type { BreadcrumbItem } from 'types/breadcrumb'
import { formatBreadcrumbTitle } from 'utils/breadcrumb'

export type { BreadcrumbItem } from 'types/breadcrumb'

const HIDDEN_SEGMENTS = new Set(['issues', 'mentees', 'modules', 'programs', 'repositories'])
const HIDDEN_PATHS = new Set(['/auth', '/board', '/certificates', '/my'])
const BOARD_YEAR_PATTERN = /^\/board\/\d{4}$/
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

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

    if (
      HIDDEN_SEGMENTS.has(segment) ||
      HIDDEN_PATHS.has(currentPath) ||
      BOARD_YEAR_PATTERN.test(currentPath)
    ) {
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
