import { expect, test } from '@playwright/test'

import { EMPLOYEE, signIn, signOut, uniqueTitle } from './support'

test('AI triage suggestion can be applied and persists on created ticket', async ({ page }) => {
  const title = uniqueTitle('E2E triage')
  const description = `Triage E2E description for ${title}. I cannot log in after MFA reset.`
  const suggestedReply = 'We can reset your MFA enrollment and confirm when access is restored.'

  let triageCalls = 0
  await page.route('**/ai/triage', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    triageCalls += 1
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        category: 'access',
        priority: 'high',
        suggested_reply: suggestedReply,
        source: 'ai',
      }),
    })
  })

  let createPayload: Record<string, unknown> | null = null
  await page.route('**/tickets', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    createPayload = route.request().postDataJSON() as Record<string, unknown>
    await route.fallback()
  })

  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  await page.getByRole('button', { name: /New Ticket/i }).click()
  const dialog = page.getByRole('dialog', { name: 'New ticket' })
  await expect(dialog).toBeVisible()

  await dialog.getByLabel('Title').fill(title)
  await dialog.getByLabel('Description').fill(description)

  await dialog.getByRole('button', { name: 'AI Suggest Triage' }).click()

  const meta = dialog.locator('.triage-panel__meta')
  await expect(meta).toContainText('Source: ai')
  await expect(meta).toContainText('Category: access')
  await expect(meta).toContainText('Priority: high')
  await expect(meta).toContainText(suggestedReply)
  expect(triageCalls).toBe(1)

  await dialog.getByRole('button', { name: 'Apply suggestion' }).click()
  await expect(dialog.getByLabel('Category')).toHaveValue('access')
  await expect(dialog.getByLabel('Priority')).toHaveValue('high')
  await expect(dialog.getByLabel('Suggested reply (optional)')).toHaveValue(suggestedReply)

  await dialog.getByRole('button', { name: 'Create ticket' }).click()
  await expect(dialog).toBeHidden()

  const detail = page.locator('.workspace__detail')
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()
  await expect(detail.getByText('High', { exact: true })).toBeVisible()

  expect(createPayload).not.toBeNull()
  expect(createPayload?.category).toBe('access')
  expect(createPayload?.priority).toBe('high')
  expect(createPayload?.suggested_reply).toBe(suggestedReply)
  expect(createPayload?.ai_category).toBe('access')
  expect(createPayload?.ai_priority).toBe('high')
  expect(createPayload?.triage_source).toBe('ai')

  // Verify persisted values via API (detail view does not expose category/suggested reply).
  const ticketId = await detail.locator('.ticket-detail__id').textContent()
  const id = Number(ticketId?.replace(/[^0-9]/g, ''))
  expect(id).toBeGreaterThan(0)
  const token = await page.evaluate(() => {
    const direct = localStorage.getItem('support-desk.access-token')
    if (direct) return direct
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)
      if (k && k.toLowerCase().includes('token')) return localStorage.getItem(k)
    }
    return null
  })
  expect(token).toBeTruthy()
  const resp = await page.request.get(`http://127.0.0.1:8000/tickets/${id}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(resp.ok()).toBeTruthy()
  const body = await resp.json()
  expect(body.category).toBe('access')
  expect(body.priority).toBe('high')
  expect(body.suggested_reply).toBe(suggestedReply)
  // AI audit fields are stored but not exposed in TicketResponse schema; create payload asserted above.

  await signOut(page)
})

test('AI triage failure shows readable error and manual creation still works', async ({ page }) => {
  const title = uniqueTitle('E2E triage fallback')

  let triageCalls = 0
  await page.route('**/ai/triage', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    triageCalls += 1
    await route.fulfill({
      status: 502,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        type: 'about:blank',
        title: 'Bad Gateway',
        status: 502,
        detail: 'AI provider unavailable.',
        instance: 'http://127.0.0.1:8000/ai/triage',
      }),
    })
  })

  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  await page.getByRole('button', { name: /New Ticket/i }).click()
  const dialog = page.getByRole('dialog', { name: 'New ticket' })
  await expect(dialog).toBeVisible()

  await dialog.getByLabel('Title').fill(title)
  await dialog.getByLabel('Description').fill(`Manual fallback description for ${title}`)

  await dialog.getByRole('button', { name: 'AI Suggest Triage' }).click()

  await expect(dialog.getByRole('alert')).toBeVisible()
  await expect(dialog.getByText(/unavailable|could not|error/i).first()).toBeVisible()
  await expect(dialog.getByRole('button', { name: 'AI Suggest Triage' })).toBeEnabled()
  expect(triageCalls).toBe(1)

  // Manual creation still works after failure.
  await dialog.getByRole('button', { name: 'Create ticket' }).click()
  await expect(dialog).toBeHidden()

  const detail = page.locator('.workspace__detail')
  await expect(detail.getByRole('heading', { name: title })).toBeVisible()

  await signOut(page)
})
