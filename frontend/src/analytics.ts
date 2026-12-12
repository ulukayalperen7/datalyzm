type AnalyticsWindow = Window & { dataLayer?: IArguments[] }
const analyticsWindow: AnalyticsWindow = window
let initializedId = ''

// The Google tag reads the arguments object from this stub.
// eslint-disable-next-line @typescript-eslint/no-unused-vars
function command(..._args: unknown[]) {
  analyticsWindow.dataLayer ??= []
  // eslint-disable-next-line prefer-rest-params
  analyticsWindow.dataLayer.push(arguments)
}

export function recordCompletion(measurementId: string, debug: boolean) {
  if (!/^G-[A-Z0-9]+$/.test(measurementId)) return
  try {
    if (!initializedId) {
      initializedId = measurementId
      const script = document.createElement('script')
      script.async = true
      script.referrerPolicy = 'no-referrer'
      script.src = 'https://www.googletagmanager.com/gtag/js?id=' + measurementId
      command('js', new Date())
      command('config', measurementId, {
        send_page_view: false, allow_google_signals: false, allow_ad_personalization_signals: false,
        page_location: window.location.origin + '/', page_referrer: '', page_title: 'Datalyzm',
      })
      document.head.append(script)
    }
    command('event', 'dataset_analysis_completed', {
      send_to: measurementId, ...(debug ? { debug_mode: true } : {}),
    })
  } catch {
    // Analytics delivery must never affect an analysis result.
  }
}
