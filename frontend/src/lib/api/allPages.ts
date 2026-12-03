/** Reading a whole paginated list (ARCHITECTURE.md §3: lists are paginated). */

/** The largest page the API serves. */
export const MAX_PAGE_SIZE = 100

/**
 * Every row of a paginated list, page by page. For short lists that a screen shows whole
 * (grades, a year's sections, a class roster).
 */
export async function allPages<T>(
  fetchPage: (page: number) => Promise<{ items: T[]; total: number }>,
): Promise<{ items: T[]; total: number }> {
  const items: T[] = []
  for (let page = 1; ; page += 1) {
    const result = await fetchPage(page)
    items.push(...result.items)
    if (result.items.length === 0 || items.length >= result.total) {
      return { items, total: result.total }
    }
  }
}
