export function isValidSearchQuery(query: string): boolean {
    return /^[\p{L}\p{N}\s._-]+$/u.test(query)
}
