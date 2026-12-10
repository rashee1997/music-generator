// api.js - the only file that knows the API's URLs. Base: ?api=<url>, else window.MIXER_API (config.js), else same origin.
const base = (new URLSearchParams(location.search).get('api') || window.MIXER_API || '').replace(/\/$/, '');

async function call(method, path, body) {
  const res = await fetch(base + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch { /* binary or empty */ }
  if (!res.ok) throw new Error((data && data.error) || `${res.status} ${res.statusText}`);
  return data;
}

export const api = {
  base,
  url: (path) => base + path,
  projects: () => call('GET', '/api/projects'),
  open: (path) => call('POST', '/api/open', { path }),
  forget: (id) => call('POST', `/api/project/${id}/forget`, {}),
  session: (id, score) => call('GET', `/api/project/${id}${score ? `?score=${encodeURIComponent(score)}` : ''}`),
  layouts: (id) => call('GET', `/api/layouts${id ? `?project=${id}` : ''}`),
  fxLibrary: () => call('GET', '/api/fx-library'),
  telemetry: (id) => call('GET', `/api/project/${id}/telemetry`),
  computeTelemetry: (id) => call('POST', `/api/project/${id}/telemetry`, {}),
  save: (id, payload) => call('POST', `/api/project/${id}/save`, payload),
  render: (id, opts) => call('POST', `/api/project/${id}/render`, opts || {}),
  job: (jobId) => call('GET', `/api/jobs/${jobId}`),
};
