import { test, expect } from '@playwright/test'

test('create an isolated account, search memory, and resolve a pending conflict', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.locator('input[name="display_name"]').fill('Workflow verification')
  await page.locator('input[name="email"]').fill(`workflow-${Date.now()}@example.com`)
  await page.locator('input[name="password"]').fill('WorkflowTest!2026')
  await page.getByRole('button', { name: /create account/i }).click()
  // New accounts see the one-time welcome introduction first.
  await page.getByRole('button', { name: 'Go to Dashboard' }).click({ timeout: 15000 })
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible({ timeout: 15000 })

  const entity = `Browser Test Server ${Date.now()}`
  await page.getByRole('button', { name: 'Add memory', exact: true }).first().click()
  await page.getByPlaceholder(/Server A migrated/i).fill(`${entity} uses Python 3.10`)
  await page.getByRole('button', { name: /evaluate & save memory/i }).click()
  await expect(page.locator('.toast')).toContainText('Saved')
  await page.getByPlaceholder(/Server A migrated/i).fill(`${entity} migrated to Python 3.12 on December 1, 2026`)
  await page.getByRole('button', { name: /evaluate & save memory/i }).click()
  await expect(page.locator('.toast')).toContainText('Replaced previous version')

  await page.getByLabel('Primary navigation').getByRole('button', { name: /^Memory chat/ }).click()
  await page.locator('#mc-input').fill(`Which Python version does ${entity} currently use?`)
  await page.locator('#mc-input').press('Enter')
  await expect(page.getByText(/Python 3\.12/i).first()).toBeVisible({ timeout: 10000 })

  await page.getByRole('button', { name: 'Add memory', exact: true }).first().click()
  await page.getByPlaceholder(/Server A migrated/i).fill(`${entity} currently uses Python 3.11`)
  await page.getByRole('button', { name: /evaluate & save memory/i }).click()
  await expect(page.locator('.toast')).toContainText('Held for review')

  await page.getByRole('button', { name: /^Conflicts/ }).click()
  await expect(page.getByText(/CONFLICT #/i).first()).toBeVisible()
  await page.getByRole('button', { name: /Accept new/i }).first().click()
  await page.getByRole('button', { name: /Confirm resolution/i }).click()
  await expect(page.getByText(/Conflict resolved and recorded/i)).toBeVisible()

  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('heading', { name: 'Conflicts', exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
})

test('manage an entity alias and retrieve through its canonical memory', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.locator('input[name="display_name"]').fill('Alias workflow')
  await page.locator('input[name="email"]').fill(`alias-${Date.now()}@example.com`)
  await page.locator('input[name="password"]').fill('AliasWorkflow!2026')
  await page.getByRole('button', { name: /create account/i }).click()
  // New accounts see the one-time welcome introduction first.
  await page.getByRole('button', { name: 'Go to Dashboard' }).click({ timeout: 15000 })
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible({ timeout: 15000 })

  await page.getByRole('button', { name: 'Add memory', exact: true }).first().click()
  await page.getByPlaceholder(/Server A migrated/i).fill('Server A uses Python 3.12')
  await page.getByRole('button', { name: /evaluate & save memory/i }).click()
  await expect(page.locator('.toast')).toContainText('Saved')

  await page.getByRole('button', { name: 'Settings' }).click()
  await page.locator('.alias-form select').selectOption({ value: 'Server A' })
  await page.getByPlaceholder('e.g. Srv-A').fill('Compute One')
  await page.getByRole('button', { name: 'Add alias' }).click()
  await expect(page.locator('.toast')).toContainText('Alias added')

  await page.getByRole('button', { name: 'Add memory', exact: true }).first().click()
  await page.getByPlaceholder(/Server A migrated/i).fill('Compute One uses Python 3.12')
  await page.getByRole('button', { name: /evaluate & save memory/i }).click()
  await expect(page.locator('.toast')).toContainText('Duplicate not stored')

  await page.getByLabel('Primary navigation').getByRole('button', { name: /^Memory chat/ }).click()
  await page.locator('#mc-input').fill('Which Python version does Compute One currently use?')
  await page.locator('#mc-input').press('Enter')
  await expect(page.getByText(/Server A's programming language version is Python 3\.12/i)).toBeVisible({ timeout: 10000 })
})


test('memory chat learns a fact, raises a contradiction, and resolves it inline', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.locator('input[name="display_name"]').fill('Chat workflow')
  await page.locator('input[name="email"]').fill(`chat-${Date.now()}@example.com`)
  await page.locator('input[name="password"]').fill('ChatWorkflow!2026')
  await page.getByRole('button', { name: /create account/i }).click()
  await page.getByRole('button', { name: 'Go to Dashboard' }).click({ timeout: 15000 })

  await page.getByLabel('Primary navigation').getByRole('button', { name: /^Memory chat/ }).click()
  const input = page.locator('#mc-input')
  await input.fill('The ledger service uses Redis.')
  await input.press('Enter')
  await expect(page.getByText(/Remembered: The ledger service's database engine is Redis/)).toBeVisible()

  await input.fill('The ledger service uses MySQL.')
  await input.press('Enter')
  await expect(page.getByText(/Which one is correct\?/)).toBeVisible()
  await page.getByRole('button', { name: 'Use MySQL' }).click()
  await expect(page.getByText('Using MySQL')).toBeVisible()

  await input.fill('What database does the ledger service use?')
  await input.press('Enter')
  await expect(page.getByText(/The ledger service's database engine is MySQL/)).toBeVisible()

  await page.getByRole('button', { name: /^Accuracy benchmark/ }).click()
  await expect(page.getByText(/How often each memory gives the right answer/)).toBeVisible()
})
