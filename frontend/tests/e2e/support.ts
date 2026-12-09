import { expect, type Page } from '@playwright/test'

export const EMPLOYEE = { email: 'ada@example.com', password: 'employee-ada-2026' } as const
export const AGENT = { email: 'grace@example.com', password: 'agent-grace-2026' } as const

export async function signIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto('/')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Support Desk' })).toBeVisible()
}

export async function signOut(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
}

export async function createTicket(
  page: Page,
  options: {
    title: string
    description?: string
    priority?: 'critical' | 'high' | 'medium' | 'low'
  },
): Promise<void> {
  await page.getByRole('button', { name: /New Ticket/i }).click()
  const dialog = page.getByRole('dialog', { name: 'New ticket' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Title').fill(options.title)
  await dialog
    .getByLabel('Description')
    .fill(options.description ?? `E2E description for ${options.title}`)
  if (options.priority) {
    await dialog.getByLabel('Priority').selectOption(options.priority)
  }
  await dialog.getByRole('button', { name: 'Create ticket' }).click()
  await expect(dialog).toBeHidden()
}

/**
 * Tickets are ordered by ascending id with a fixed 10-item page size.
 * A newly created ticket has the highest id, so it appears on the last page.
 * This helper pages forward until the ticket button is visible.
 */
export async function searchForTicket(page: Page, title: string): Promise<void> {
  const search = page.getByLabel('Search')
  await search.fill('')
  const ticketButton = page.getByRole('button', { name: new RegExp(escapeRegExp(title)) })

  // Try current page first.
  if (await ticketButton.isVisible().catch(() => false)) return

  // Walk pages forward (new tickets are at the end due to ascending id order).
  const next = page.getByRole('button', { name: 'Next page of tickets' })
  for (let i = 0; i < 20; i++) {
    if (!(await next.isEnabled().catch(() => false))) break
    await next.click()
    // wait for page content to settle
    await expect(page.locator('.pagination__status')).toBeVisible()
    if (await ticketButton.isVisible().catch(() => false)) return
  }

  // Fallback: use search filter on last visible page (in case ordering differs)
  await search.fill(title)
  await expect(ticketButton).toBeVisible({ timeout: 10_000 })
}

export function uniqueTitle(prefix: string): string {
  const rand = Math.random().toString(36).slice(2, 8)
  return `${prefix} ${Date.now()}-${rand}`
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}
