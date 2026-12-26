'use strict';
// Requests to recordings and the local lab API, shared by the page scripts.
(() => {
  const LTG = (window.LTG = window.LTG || {});
  // A failure the learner can read; technical detail goes to the console, not the page.
  class LoadError extends Error {}
  async function request(
    path,
    options,
    failure = 'The local lab server did not return a usable response.'
  ) {
    let response, data;
    try {
      response = await fetch(path, {cache: 'no-store', ...options});
      if ((response.headers.get('Content-Type') || '').includes('application/json'))
        data = await response.json();
    } catch (err) {
      console.warn(`${path}: ${err.message}`);
    }
    if (response?.ok && data) return data;
    // The local server's JSON errors are written for learners; anything else is not shown.
    if (data?.error) throw new Error(data.error);
    console.warn(
      `${path}: HTTP ${response?.status ?? 'no response'}, ${response?.headers.get('Content-Type') || 'no content type'}`
    );
    throw new LoadError(failure);
  }
  // A state-changing request: carries the CSRF token header and a fresh request id.
  function postAction(path, token, payload) {
    return request(path, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Lightning-Training-Ground-Token': token,
      },
      body: JSON.stringify({...payload, request_id: crypto.randomUUID()}),
    });
  }
  LTG.api = {
    LoadError,
    request,
    postAction,
    // A static (recorded-only) build marks <html data-static-build>; it must never call the live API.
    staticBuild: document.documentElement.hasAttribute('data-static-build'),
    liveNeedsLab:
      'Live local lab runs only on your own machine: start the local lab (see Setup & help), then open the page it prints. This demo replays verified recordings.',
  };
})();
