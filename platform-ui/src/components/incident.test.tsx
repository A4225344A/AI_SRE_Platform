import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RecommendationPanel } from './RecommendationPanel'
import { IncidentAskBox } from './IncidentAskBox'
import type { Labeler } from '../types'

const labels: Labeler = {
  mode: 'en',
  text: (key) => key,
  node: (key, options) => options?.error ? `${key}: ${options.error}` : key,
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('incident interactions', () => {
  it('copies a recommended command without executing a remediation request', async () => {
    const user = userEvent.setup()
    const clipboard = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    render(<RecommendationPanel labels={labels} judged={{ action: 'restart', reason: 'Crash loop' }}
      steps={[{ text: 'Ask an authorized operator', commands: ['kubectl rollout restart deployment/orders-api'] }]} />)
    expect(screen.getByText('incident.actionRestart')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'incident.copyCommand' }))
    expect(clipboard).toHaveBeenCalledWith('kubectl rollout restart deployment/orders-api')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows an ask error and permits a successful read-only retry', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 503, text: async () => 'unavailable' })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ answer: 'Waiting for operator approval.' }) })
    vi.stubGlobal('fetch', fetchMock)
    render(<IncidentAskBox labels={labels} incidentId={42} />)
    const input = screen.getByRole('textbox')
    await user.type(input, 'why & when?')
    await user.click(screen.getByRole('button', { name: 'incident.askSend' }))
    expect((await screen.findByRole('alert')).textContent).toContain('HTTP 503')
    expect((input as HTMLInputElement).disabled).toBe(false)
    await user.click(screen.getByRole('button', { name: 'incident.askSend' }))
    expect(await screen.findByText('Waiting for operator approval.')).toBeTruthy()
    expect(fetchMock).toHaveBeenLastCalledWith('/api/v1/incidents/42/ask?question=why%20%26%20when%3F')
    expect((input as HTMLInputElement).value).toBe('')
  })
})
