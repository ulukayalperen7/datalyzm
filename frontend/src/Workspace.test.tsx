import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Workspace } from './Workspace'
import { createApi, type Api, type Detail } from './api'
import * as analytics from './analytics'

const dataset: Detail = {
  id: 'dataset-1', name: 'Retail', size_bytes: 24,
  created_at: 1780000000, updated_at: 1780000000, status: 'completed', failure: null,
  analysis: {
    rows: 2, columns: 1,
    profiles: [{ name: 'units', missing: 0, kind: 'numeric', distinct: null,
      categories: null, other_count: null, numeric: { count: 2, min: 2, max: 4, mean: 3, median: 3 } }],
  },
}

function fakeApi(): Api {
  return {
    list: vi.fn(async () => ({ items: [], next_cursor: null })),
    detail: vi.fn(async () => dataset),
    create: vi.fn(async () => ({
      dataset: { ...dataset, status: 'pending_upload' as const },
      upload: { url: 'https://storage.example.test/file', headers: {}, expires_in: 120 },
    })),
    send: vi.fn(async () => {}),
    rename: vi.fn(async (_id, name) => ({ ...dataset, name })),
    remove: vi.fn(async () => {}),
  }
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('dataset workspace', () => {
  it('uploads, renders the returned analysis, and emits one opted-in completion event', async () => {
    const api = fakeApi()
    const completion = vi.spyOn(analytics, 'recordCompletion').mockImplementation(() => {})
    render(<Workspace api={api} displayName="Demo" signOut={vi.fn()}
      measurementId="G-TEST" analyticsDebug={false} />)
    await screen.findByText('Your uploads will appear here.')
    const file = new File(['units\n2\n4\n'], 'retail.csv', { type: 'text/csv' })
    fireEvent.change(screen.getByLabelText('CSV file'), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Upload and analyze' }))
    await screen.findByRole('heading', { name: 'Data completeness' })
    expect(screen.getByRole('meter', { name: 'units nonempty rows' }).getAttribute('value')).toBe('2')
    expect(api.send).toHaveBeenCalledWith(expect.objectContaining({ expires_in: 120 }), file)
    expect(completion).toHaveBeenCalledExactlyOnceWith('G-TEST', false)
    fireEvent.click(screen.getByRole('button', { name: /Retail.*Completed/ }))
    await waitFor(() => expect(api.detail).toHaveBeenCalledTimes(2))
    expect(completion).toHaveBeenCalledTimes(1)
  })

  it('renames and deletes the selected dataset after confirmation', async () => {
    const api = fakeApi()
    vi.mocked(api.list).mockResolvedValue({ items: [dataset], next_cursor: null })
    render(<Workspace api={api} displayName="Demo" signOut={vi.fn()}
      measurementId="" analyticsDebug={false} />)
    fireEvent.click(await screen.findByRole('button', { name: /Retail.*Completed/ }))
    await screen.findByRole('heading', { name: 'Retail' })
    fireEvent.click(screen.getByRole('button', { name: 'Rename' }))
    fireEvent.change(screen.getByLabelText('Dataset name'), { target: { value: 'New name' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save name' }))
    await waitFor(() => expect(api.rename).toHaveBeenCalledWith(dataset.id, 'New name'))
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(api.remove).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Delete dataset' }))
    await screen.findByText('Your uploads will appear here.')
    expect(api.remove).toHaveBeenCalledExactlyOnceWith(dataset.id)
  })

  it('explains failed analysis', async () => {
    const api = fakeApi()
    const failed = { ...dataset, status: 'failed' as const, failure: 'Every row must match the header.',
      analysis: null }
    vi.mocked(api.list).mockResolvedValue({ items: [failed], next_cursor: null })
    vi.mocked(api.detail).mockResolvedValue(failed)
    render(<Workspace api={api} displayName="Demo" signOut={vi.fn()}
      measurementId="" analyticsDebug={false} />)
    fireEvent.click(await screen.findByRole('button', { name: /Retail.*Failed/ }))
    expect((await screen.findByRole('alert')).textContent).toBe(failed.failure)
  })
})

it('sends the bearer token to the API and leaves it out of the signed storage PUT', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ items: [], next_cursor: null })))
    .mockResolvedValueOnce(new Response(null, { status: 200 }))
  vi.stubGlobal('fetch', fetch)
  const api = createApi('https://api.example.test', async () => 'access-token')
  const file = new File(['value\n1'], 'sample.csv')
  const headers = { 'If-None-Match': '*', 'Content-Type': 'text/csv' }
  await api.list()
  await api.send({ url: 'https://storage.example.test/object', headers, expires_in: 120 }, file)
  expect(fetch.mock.calls[0][1].headers.Authorization).toBe('Bearer access-token')
  expect(fetch.mock.calls[1][1]).toMatchObject({ method: 'PUT', headers, body: file, credentials: 'omit' })
})

it('queues the completion event with only the GA destination and debug flag', () => {
  analytics.recordCompletion('G-TEST', true)
  const page = window as Window & { dataLayer?: IArguments[] }
  const commands = (page.dataLayer ?? []).map((command) => Array.from(command))
  expect(commands.find((command) => command[0] === 'event')).toEqual([
    'event', 'dataset_analysis_completed', { send_to: 'G-TEST', debug_mode: true },
  ])
  expect(commands.find((command) => command[0] === 'config')?.[2]).toMatchObject({
    send_page_view: false, page_location: window.location.origin + '/', page_referrer: '',
  })
})
