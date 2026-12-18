import { test, expect } from '@playwright/test'

test.describe('Repository Details Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/organizations/OWASP/repositories/Nest', { waitUntil: 'domcontentloaded' })
  })

  test('should have a heading and summary', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Nest', exact: true })).toBeVisible()
    await expect(page.getByText(/Your gateway to OWASP/i)).toBeVisible()
  })

  test('should have repository details block', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Repository Details' })).toBeVisible()
    await expect(page.getByText('License: MIT')).toBeVisible()
    await expect(page.getByRole('link', { name: 'https://github.com/OWASP/Nest' })).toBeVisible()
    await expect(page.getByText(/Last Updated:/i)).toBeVisible()
  })

  test('should have statistics block', async ({ page }) => {
    const stats = ['Stars', 'Forks', 'Contributors', 'Issues', 'Commits']
    for (const stat of stats) {
      // Look for the stat label and ensure a number is nearby
      const text = String.raw`\d.*${stat}`
      await expect(
        page
          .locator('div')
          .filter({ hasText: new RegExp(text) })
          .first()
      ).toBeVisible()
    }
  })

  test('should have topics', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Topics' })).toBeVisible()
    const topics = ['python', 'nextjs', 'typescript']
    for (const topic of topics) {
      await expect(page.getByText(topic).first()).toBeVisible()
    }
  })

  test('should have languages', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Languages' })).toBeVisible()
    await expect(page.getByText('TypeScript', { exact: true }).first()).toBeVisible()
    await expect(page.getByText('Python', { exact: true }).first()).toBeVisible()
  })

  test('should have top contributors', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Top Contributors' })).toBeVisible()
    // Check for presence of contributor avatars/names
    const contributor = page.locator('img[alt*="avatar"]').first()
    await expect(contributor).toBeVisible()
  })

  test('should have recent activity sections', async ({ page }) => {
    // Grouping activity checks as they are dynamic lists (using data-anchor-title attribute for AnchorTitle components)
    await expect(
      page.locator('[data-anchor-title="true"]', { hasText: 'Recent Issues' })
    ).toBeVisible()
    await expect(
      page.locator('[data-anchor-title="true"]', { hasText: 'Recent Releases' })
    ).toBeVisible()
    await expect(
      page.locator('[data-anchor-title="true"]', { hasText: 'Recent Pull Requests' })
    ).toBeVisible()
    await expect(
      page.locator('[data-anchor-title="true"]', { hasText: 'Recent Milestones' })
    ).toBeVisible()
  })

  test('toggle top contributors', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Show more' }).last()).toBeVisible()
    await page.getByRole('button', { name: 'Show more' }).last().click()
    await expect(page.getByRole('button', { name: 'Show less' }).last()).toBeVisible()
    await page.getByRole('button', { name: 'Show less' }).last().click()
    await expect(page.getByRole('button', { name: 'Show more' }).last()).toBeVisible()
  })
})

for (const organization of ['owasp', 'OwAsP']) {
  test(`should display repository activity for organization casing ${organization}`, async ({
    page,
  }) => {
    await page.goto(`/organizations/${organization}/repositories/Nest`)

    const main = page.getByRole('main')
    await expect(main.getByRole('heading', { name: 'Nest', exact: true })).toBeVisible()
    await expect(main.getByTestId('contributor-link').first()).toBeVisible()
    await expect(main.locator('a[href*="/OWASP/Nest/pull/"]').first()).toBeVisible()
  })
}

test('should open the organization from a lowercase repository URL', async ({ page }) => {
  await page.goto('/organizations/owasp/repositories/Nest')
  await expect(page.getByRole('heading', { name: 'Nest', exact: true })).toBeVisible()
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
    'href',
    'https://nest.owasp.org/organizations/OWASP/repositories/nest'
  )

  await page
    .getByRole('navigation', { name: 'breadcrumb' })
    .locator('a[href="/organizations/OWASP"]')
    .click()
  await expect(page).toHaveURL(/\/organizations\/OWASP$/)
  await expect(page.getByRole('heading', { name: 'OWASP', exact: true })).toBeVisible()
  await expect(page.getByText('@OWASP', { exact: true })).toBeVisible()
})
