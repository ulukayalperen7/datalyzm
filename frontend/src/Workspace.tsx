import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { AnalysisView } from './AnalysisView'
import { recordCompletion } from './analytics'
import { MAX_UPLOAD_BYTES, type Api, type Dataset, type Detail, type Status } from './api'

const statusLabel: Record<Status, string> = {
  pending_upload: 'Waiting for upload', processing: 'Analyzing', completed: 'Completed',
  failed: 'Failed', deleting: 'Deleting',
}
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
const isActive = (status: Status) => status === 'pending_upload' || status === 'processing'
const message = (error: unknown) => error instanceof Error ? error.message : 'Try again.'

const size = (bytes: number) => bytes < 1024 ? bytes + ' B' : (bytes / 1024).toFixed(1) + ' KiB'

function Badge({ status }: { status: Status }) {
  return <span className={'badge ' + status}>{statusLabel[status]}</span>
}

export function Brand() {
  return <a className="brand" href="./" aria-label="Datalyzm home">
    <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>Datalyzm
  </a>
}

interface Props {
  api: Api
  displayName: string
  signOut: () => void
  measurementId: string
  analyticsDebug: boolean
}

export function Workspace({ api, displayName, signOut, measurementId, analyticsDebug }: Props) {
  const [items, setItems] = useState<Dataset[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [listVersion, reloadList] = useState(0)
  const [selected, setSelected] = useState<string>()
  const [detail, setDetail] = useState<Detail>()
  const [detailVersion, reloadDetail] = useState(0)
  const [detailError, setDetailError] = useState('')
  const [pollingPaused, setPollingPaused] = useState(false)
  const [file, setFile] = useState<File>()
  const [uploadConsent, setUploadConsent] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [action, setAction] = useState<'rename' | 'delete'>()
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)
  const optedInUploads = useRef(new Set<string>())

  const saveItem = useCallback((dataset: Dataset) => {
    setItems((previous) => previous.some((item) => item.id === dataset.id)
      ? previous.map((item) => item.id === dataset.id ? dataset : item) : [dataset, ...previous])
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    setListLoading(true)
    setListError('')
    api.list(undefined, controller.signal).then((page) => {
      if (controller.signal.aborted) return
      setItems(page.items)
      setCursor(page.next_cursor)
    }).catch((error) => {
      if (!controller.signal.aborted) setListError(message(error))
    }).finally(() => {
      if (!controller.signal.aborted) setListLoading(false)
    })
    return () => controller.abort()
  }, [api, listVersion])

  useEffect(() => {
    if (!selected) return
    const controller = new AbortController()
    const deadline = window.performance.now() + 120_000
    let timer: number | undefined

    async function refresh(id: string) {
      try {
        const result = await api.detail(id, controller.signal)
        if (controller.signal.aborted) return
        setDetail(result)
        saveItem(result)
        if (result.status === 'completed' && optedInUploads.current.delete(id)) {
          recordCompletion(measurementId, analyticsDebug)
        }
        if (result.status === 'failed' || result.status === 'deleting') optedInUploads.current.delete(id)
        if (isActive(result.status)) {
          if (window.performance.now() < deadline) timer = window.setTimeout(() => void refresh(id), 3000)
          else setPollingPaused(true)
        }
      } catch (error) {
        if (!controller.signal.aborted) setDetailError(message(error))
      }
    }

    void refresh(selected)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [api, selected, detailVersion, measurementId, analyticsDebug, saveItem])

  function select(id: string) {
    if (selected !== id) setDetail(undefined)
    setSelected(id)
    setDetailError('')
    setAction(undefined)
    setActionError('')
    setPollingPaused(false)
    reloadDetail((value) => value + 1)
  }

  async function more() {
    if (!cursor || listLoading) return
    setListLoading(true)
    setListError('')
    try {
      const page = await api.list(cursor)
      setItems((previous) => [...previous, ...page.items.filter((item) =>
        !previous.some((existing) => existing.id === item.id))])
      setCursor(page.next_cursor)
    } catch (error) {
      setListError(message(error))
    } finally {
      setListLoading(false)
    }
  }

  function pick(candidate?: File) {
    setFile(undefined)
    setUploadError('')
    if (!candidate) return
    if (!/\.csv$/i.test(candidate.name) || candidate.name.length > 255 ||
        candidate.size < 1 || candidate.size > MAX_UPLOAD_BYTES) {
      setUploadError('Choose a nonempty CSV of up to 2 MiB with a filename of at most 255 characters.')
      if (fileInput.current) fileInput.current.value = ''
      return
    }
    setFile(candidate)
  }

  async function upload(event: FormEvent) {
    event.preventDefault()
    if (!file || uploading) return
    setUploading(true)
    setUploadError('')
    let created: Dataset | undefined
    try {
      const result = await api.create(file)
      created = result.dataset
      saveItem(created)
      await api.send(result.upload, file)
      if (uploadConsent && measurementId) optedInUploads.current.add(created.id)
      setFile(undefined)
      setUploadConsent(false)
      if (fileInput.current) fileInput.current.value = ''
      select(created.id)
    } catch (error) {
      setUploadError(message(error) + (created ? ' Check the dataset status before retrying.' : ''))
      if (created) select(created.id)
    } finally {
      setUploading(false)
    }
  }

  async function confirmAction(event: FormEvent) {
    event.preventDefault()
    if (!selected || !action || busy) return
    const id = selected
    setBusy(true)
    setActionError('')
    try {
      if (action === 'rename') {
        const renamed = await api.rename(id, name.trim())
        saveItem(renamed)
        select(id)
      } else {
        await api.remove(id)
        setItems((previous) => previous.filter((item) => item.id !== id))
        optedInUploads.current.delete(id)
        setSelected(undefined)
        setDetail(undefined)
      }
      setAction(undefined)
    } catch (error) {
      setActionError(message(error))
    } finally {
      setBusy(false)
    }
  }

  const summary = detail ?? items.find((item) => item.id === selected)
  return <>
    <header className="topbar"><div className="shell topbar-inner">
      <Brand />
      <div className="account"><span>{displayName}</span>
        <button className="button subtle" onClick={signOut}>Sign out</button>
      </div>
    </div></header>
    <main className="shell">
      <div className="page-heading">
        <div><h1>Datasets</h1><p>Upload a CSV to explore distributions, missing values, and summary statistics.</p></div>
        <a className="button subtle" href="./retail.csv" download>Download sample CSV</a>
      </div>
      <div className="workspace">
        <aside className="sidebar">
          <section className="panel upload-panel">
            <h2>Upload a dataset</h2>
            <form onSubmit={upload}>
              <label className="dropzone" onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault()
                  if (!uploading) pick(event.dataTransfer.files[0])
                }}>
                <input ref={fileInput} type="file" accept=".csv,text/csv" disabled={uploading}
                  aria-label="CSV file" onChange={(event) => pick(event.target.files?.[0])} />
                <span className="upload-symbol" aria-hidden="true">↑</span>
                <strong>{file?.name || 'Choose or drop a CSV'}</strong>
                <span>{file ? size(file.size) : 'UTF-8 · Up to 2 MiB'}</span>
              </label>
              {measurementId && <label className="consent"><input type="checkbox"
                checked={uploadConsent} disabled={uploading} onChange={(event) => setUploadConsent(event.target.checked)} />
                Share a completion event with Google Analytics
              </label>}
              {uploadError && <p className="error" role="alert">{uploadError}</p>}
              <button className="button primary wide" type="submit"
                disabled={!file || uploading || busy}>{uploading ? 'Uploading…' : 'Upload and analyze'}</button>
            </form>
          </section>
          <section className="panel library">
            <div className="panel-heading"><h2>Your datasets</h2>
              <button className="button subtle small" disabled={listLoading || busy || uploading}
                onClick={() => reloadList((value) => value + 1)}>Refresh</button>
            </div>
            {listError && <p className="error" role="alert">{listError}</p>}
            {listLoading && !items.length && <p role="status">Loading datasets…</p>}
            {!listLoading && !listError && !items.length && <p>Your uploads will appear here.</p>}
            <ul className="dataset-list">
              {items.map((item) => <li key={item.id}>
                <button className="dataset-item" aria-current={selected === item.id ? 'true' : undefined}
                  disabled={busy || uploading} onClick={() => select(item.id)}>
                  <span className="file-mark" aria-hidden="true">CSV</span>
                  <span className="dataset-text"><strong>{item.name}</strong>
                    <span>{date.format(item.created_at * 1000)} · {size(item.size_bytes)}</span>
                  </span>
                  <Badge status={item.status} />
                </button>
              </li>)}
            </ul>
            {cursor && <button className="button subtle wide" disabled={listLoading || busy || uploading}
              onClick={() => void more()}>Load more</button>}
          </section>
        </aside>
        <section className="panel detail" aria-label="Dataset analysis">
          {!selected ? <div className="empty-detail">
            <span className="empty-mark" aria-hidden="true"><i /><i /><i /></span>
            <h2>Dataset analysis</h2>
            <p>Select a dataset or upload a new CSV to see its profile.</p>
          </div> : <>
            <div className="detail-heading">
              <div><h2>{summary?.name || 'Dataset'}</h2>
                {summary && <div className="metadata"><Badge status={summary.status} />
                  <span>{date.format(summary.created_at * 1000)} · {size(summary.size_bytes)}</span>
                </div>}
              </div>
              <div className="detail-actions">
                <button className="button subtle" disabled={!summary || busy || summary.status === 'deleting'}
                  onClick={() => { setAction('rename'); setName(summary?.name ?? ''); setActionError('') }}>Rename</button>
                <button className="button danger-outline" disabled={!summary || busy}
                  onClick={() => { setAction('delete'); setActionError('') }}>Delete</button>
              </div>
            </div>
            {action && <form className="action-form" onSubmit={confirmAction}>
              {action === 'rename' ? <label>Dataset name
                <input value={name} onChange={(event) => setName(event.target.value)}
                  maxLength={100} required disabled={busy} />
              </label> : <p>Delete the dataset, original CSV, and analysis results permanently?</p>}
              <div className="detail-actions">
                <button type="button" className="button subtle" disabled={busy}
                  onClick={() => setAction(undefined)}>Cancel</button>
                <button className={'button ' + (action === 'delete' ? 'danger' : 'primary')}
                  disabled={busy || (action === 'rename' && !name.trim())}>
                  {busy ? 'Saving…' : action === 'delete' ? 'Delete dataset' : 'Save name'}
                </button>
              </div>
              {actionError && <p className="error" role="alert">{actionError}</p>}
            </form>}
            {detailError && <div className="notice error" role="alert">{detailError}
              <button className="button subtle small" onClick={() => select(selected)}>Retry</button>
            </div>}
            {!detail && !detailError && <p className="notice" role="status">Loading dataset details…</p>}
            {detail && isActive(detail.status) && <div className="notice" role="status">
              {pollingPaused ? 'Analysis is taking longer than expected.' :
                detail.status === 'pending_upload' ? 'Waiting for storage to confirm the upload.' :
                  'Calculating column statistics and category frequencies.'}
              {pollingPaused && <button className="button subtle small"
                onClick={() => select(selected)}>Check status</button>}
            </div>}
            {detail?.status === 'failed' && <p className="notice error" role="alert">
              {detail.failure || 'Analysis failed. Delete this entry and upload again.'}
            </p>}
            {detail?.status === 'deleting' && <p className="notice" role="status">
              If a previous deletion was interrupted, select Delete to finish removing this dataset.
            </p>}
            {detail?.analysis && <AnalysisView analysis={detail.analysis} />}
          </>}
        </section>
      </div>
    </main>
  </>
}
