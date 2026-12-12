export type Status = 'pending_upload' | 'processing' | 'completed' | 'failed' | 'deleting'

export interface Dataset {
  id: string
  name: string
  status: Status
  size_bytes: number
  created_at: number
  updated_at: number
}

interface Numeric {
  count: number
  min: number | null
  max: number | null
  mean: number | null
  median: number | null
}

export interface Column {
  name: string
  missing: number
  kind: 'numeric' | 'categorical'
  numeric: Numeric | null
  categories: { value: string; count: number }[] | null
  other_count: number | null
  distinct: number | null
}

export interface Analysis {
  rows: number
  columns: number
  profiles: Column[]
}

export interface Detail extends Dataset {
  analysis: Analysis | null
  failure: string | null
}

export interface DatasetPage {
  items: Dataset[]
  next_cursor: string | null
}

interface Created {
  dataset: Dataset
  upload: { url: string; headers: Record<string, string>; expires_in: number }
}

export const MAX_UPLOAD_BYTES = 2 * 1024 * 1024

export function createApi(base: string, getToken: () => Promise<string>) {
  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const token = await getToken()
    const deadline = AbortSignal.timeout(15_000)
    const signal = init.signal ? AbortSignal.any([deadline, init.signal]) : deadline
    let response: Response
    try {
      response = await fetch(base + path, {
        ...init, signal, credentials: 'omit', cache: 'no-store', redirect: 'error',
        headers: { Authorization: 'Bearer ' + token, ...init.headers },
      })
    } catch (error) {
      if (init.signal?.aborted) throw error
      throw new Error('Could not reach the dataset API. Check your connection and try again.')
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      throw new Error(typeof body?.error === 'string'
        ? body.error : 'The dataset service returned ' + response.status + '.')
    }
    return (response.status === 204 ? undefined : await response.json()) as T
  }
  const body = (data: object) => ({
    body: JSON.stringify(data), headers: { 'Content-Type': 'application/json' },
  })
  return {
    list: (cursor?: string, signal?: AbortSignal) => request<DatasetPage>(
      '/datasets' + (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''), { signal },
    ),
    detail: (id: string, signal?: AbortSignal) =>
      request<Detail>('/datasets/' + encodeURIComponent(id), { signal }),
    rename: (id: string, name: string) => request<Dataset>(
      '/datasets/' + encodeURIComponent(id), { method: 'PATCH', ...body({ name }) },
    ),
    remove: (id: string) =>
      request<void>('/datasets/' + encodeURIComponent(id), { method: 'DELETE' }),
    create: (file: File) => request<Created>('/datasets', {
      method: 'POST', ...body({
        name: file.name.slice(0, -4).trim().slice(0, 100) || 'Untitled dataset',
        filename: file.name, size_bytes: file.size,
      }),
    }),
    async send(upload: Created['upload'], file: File) {
      const signedUrl = new URL(upload.url)
      if (signedUrl.protocol !== 'https:') throw new Error('The upload address must use HTTPS.')
      let response: Response
      try {
        response = await fetch(signedUrl, {
          method: 'PUT', body: file, headers: upload.headers, credentials: 'omit', redirect: 'error',
          signal: AbortSignal.timeout(upload.expires_in * 1000),
        })
      } catch {
        throw new Error('Could not reach file storage or the upload expired.')
      }
      if (!response.ok) throw new Error('Storage rejected the file. Retry with a new upload.')
    },
  }
}

export type Api = ReturnType<typeof createApi>
