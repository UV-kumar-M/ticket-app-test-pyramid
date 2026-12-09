import { expect, test } from '@playwright/test'

import { AGENT, EMPLOYEE, createTicket, searchForTicket, signIn, signOut, uniqueTitle } from './support'

test('employee creates a ticket and agent moves it to closed across reloads', async ({ page }) => {
  const title = uniqueTitle('E2E lifecycle')

  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  await createTicket(page, {
    title,
    description: `Lifecycle E2E description for ${title}`,
    priority: 'high',
  })

  const detail = page.locator('.workspace__detail')
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()
  await expect(detail.locator('[data-status="open"]')).toBeVisible()

  await signOut(page)
  await signIn(page, AGENT.email, AGENT.password)

  await searchForTicket(page, title)
  await page.getByRole('button', { name: new RegExp(escapeRegExp(title)) }).click()
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()

  const statusSelect = detail.getByLabel('Ticket status')
  await statusSelect.selectOption('in_progress')
  await expect(detail.locator('[data-status="in_progress"]')).toBeVisible()

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Support Desk' })).toBeVisible()
  await searchForTicket(page, title)
  await page.getByRole('button', { name: new RegExp(escapeRegExp(title)) }).click()
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()
  await expect(detail.getByLabel('Ticket status')).toHaveValue('in_progress')
  await expect(detail.locator('[data-status="in_progress"]')).toBeVisible()

  await detail.getByLabel('Ticket status').selectOption('closed')
  await expect(detail.locator('[data-status="closed"]')).toBeVisible()

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Support Desk' })).toBeVisible()
  await searchForTicket(page, title)
  const listItem = page.getByRole('button', { name: new RegExp(escapeRegExp(title)) })
  await expect(listItem).toBeVisible()
  await listItem.click()
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()
  await expect(detail.getByLabel('Ticket status')).toHaveValue('closed')
  await expect(detail.locator('[data-status="closed"]')).toBeVisible()

  // List context also reflects closed status for the selected ticket.
  const card = page.locator('li').filter({ has: page.getByRole('button', { name: new RegExp(escapeRegExp(title)) }) }).first()
  await expect(card.locator('[data-status="closed"]')).toBeVisible()

  await signOut(page)
})

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}
