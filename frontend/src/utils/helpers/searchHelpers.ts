export function isValidSearchQuery(query: string): boolean {
  return /^[\p{L}\p{N}\p{M} ._-]+$/u.test(query)
}
