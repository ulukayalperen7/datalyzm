import type { Analysis, Column } from './api'

const amount = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 6 })
export const formatNumber = (value: number | null) => value === null ? '—' : amount.format(value)

export function AnalysisView({ analysis }: { analysis: Analysis }) {
  const missing = analysis.profiles.reduce((sum, column) => sum + column.missing, 0)
  const numeric = analysis.profiles.filter((column) => column.kind === 'numeric')
  const categorical = analysis.profiles.filter((column) => column.kind === 'categorical')
  return (
    <div className="analysis">
      <dl className="metrics">
        <div><dt>Rows</dt><dd>{formatNumber(analysis.rows)}</dd></div>
        <div><dt>Columns</dt><dd>{formatNumber(analysis.columns)}</dd></div>
        <div><dt>Missing values</dt><dd>{formatNumber(missing)}</dd></div>
      </dl>
      <section className="analysis-section">
        <h3>Data completeness</h3>
        <div className="chart">
          {analysis.profiles.map((column) => (
            <div className="chart-row" key={column.name}>
              <span title={column.name}>{column.name}</span>
              <meter min={0} max={analysis.rows} value={analysis.rows - column.missing}
                aria-label={column.name + ' nonempty rows'} />
              <span>{Math.round(100 * (analysis.rows - column.missing) / analysis.rows)}%</span>
            </div>
          ))}
        </div>
      </section>
      {numeric.length > 0 && <section className="analysis-section">
        <h3>Numeric distributions</h3>
        <div className="table-wrap" role="region" aria-label="Scrollable numeric summary" tabIndex={0}><table>
          <thead><tr>{['Column', 'Count', 'Min', 'Mean', 'Median', 'Max'].map((heading) =>
            <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
          <tbody>{numeric.map(({ name, numeric: stats }) => stats && <tr key={name}>
            <th scope="row">{name}</th>
            {[stats.count, stats.min, stats.mean, stats.median, stats.max].map((value, index) =>
              <td key={index}>{formatNumber(value)}</td>)}
          </tr>)}</tbody>
        </table></div>
      </section>}
      {categorical.length > 0 && <section className="analysis-section">
        <h3>Category frequencies</h3>
        <div className="categories">
          {categorical.map((column) => <CategoryChart key={column.name} column={column} rows={analysis.rows} />)}
        </div>
      </section>}
    </div>
  )
}

function CategoryChart({ column, rows }: { column: Column; rows: number }) {
  const frequencies = column.categories ?? []
  const nonempty = rows - column.missing
  return <div className="category-card">
    <h4>{column.name}</h4>
    <p>{formatNumber(column.distinct)} distinct</p>
    {frequencies.length ? <div className="chart">
      {frequencies.map(({ value, count }, index) => <div className="chart-row" key={index}>
        <span title={value}>{value}</span>
        <meter min={0} max={nonempty} value={count} aria-label={value + ' frequency'} />
        <span>{formatNumber(count)}</span>
      </div>)}
      {Boolean(column.other_count) && <p>Other values · {formatNumber(column.other_count)}</p>}
    </div> : <p>All values are missing.</p>}
  </div>
}
