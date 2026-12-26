'use strict';
// DOM helpers shared by the page scripts. Classic script: everything hangs off window.LTG.
(() => {
  const LTG = (window.LTG = window.LTG || {});
  const byId = (id) => document.getElementById(id);
  function element(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (className) el.className = className;
    return el;
  }
  // Update live-region text only when it changes, so repeated renders do not re-announce it.
  function setText(el, text) {
    if (el.textContent !== text) el.textContent = text;
  }
  // An error banner: shows the message, or hides the banner when the message is empty.
  function showMessage(id, message = '') {
    setText(byId(id), message);
    byId(id).hidden = !message;
  }
  // The recorded/live switch every lesson page shows: pressed state, badge and description.
  function renderModeBanner(ids, live, description) {
    byId(ids.recorded).setAttribute('aria-pressed', String(!live));
    byId(ids.live).setAttribute('aria-pressed', String(live));
    byId(ids.label).textContent = live ? 'LIVE LOCAL REGTEST' : 'RECORDED REGTEST DEMO';
    byId(ids.description).textContent = description;
  }
  LTG.dom = {byId, element, setText, showMessage, renderModeBanner};
})();
