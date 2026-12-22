export function isValidSearchQuery(query: string): boolean {
     return /^[\p{L}\p{N}\p{M}\s._-]+$/u.test(query)
}
