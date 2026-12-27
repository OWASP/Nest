import { test, expect } from '@playwright/test'

test.describe('Chapter Details Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/chapters/rosario', { waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: 'OWASP Rosario', exact: true })).toBeVisible()
  })

  test('should have a heading and summary', async ({ page }) => {
    await expect(
      page.getByText(/The OWASP Rosario chapter is located in Argentina, South America/i)
    ).toBeVisible()
  })

  test('should have chapter details block', async ({ page }) => {
    await expect(page.getByText('Location: Rosario, Santa Fe, Argentina')).toBeVisible()
    await expect(page.getByText('Region: South America')).toBeVisible()
    await expect(
      page.getByRole('link', { name: 'https://owasp.org/chapters/www-chapter-rosario' })
    ).toBeVisible()
  })

  test('should have map with geolocation', async ({ page }) => {
    const unlockButton = page.getByRole('button', { name: 'Unlock map' })
    await expect(unlockButton).toBeAttached()

    await unlockButton.dispatchEvent('click')

    await expect(unlockButton).not.toBeAttached()

    await expect(page.locator('.leaflet-control-zoom-in')).toBeAttached()
    await expect(page.locator('.leaflet-control-zoom-out')).toBeAttached()
    await expect(page.locator('.leaflet-container')).toBeAttached()
    await expect(page.locator('.leaflet-tile-pane')).toBeAttached()

    // Being attached is not enough: on wide screens the map used to render 0px tall.
    await expect
      .poll(async () => (await page.locator('.leaflet-container').boundingBox())?.height ?? 0)
      .toBeGreaterThan(0)
  })

  test('should have top contributors', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Top Contributors' })).toBeVisible()
    await expect(
      page.getByRole('img', { name: "Tomas Illuminati Balbin's avatar", exact: true })
    ).toBeVisible()
    await expect(page.getByText('Tomas Illuminati Balbin', { exact: true })).toBeVisible()
  })

  test('should have buttons for sponsoring', async ({ page }) => {
    await expect(page.getByRole('link', { name: 'Sponsor OWASP Rosario' })).toBeVisible()
  })
})
