'use strict';
// Number and name formatting shared by the page scripts.
(() => {
  const LTG = (window.LTG = window.LTG || {});
  const nodeNames = {alice: 'Alice', router: 'Router', bob: 'Bob'};
  const number = (value) => Number(value).toLocaleString('en-US');
  LTG.format = {
    nodeNames,
    nodeName: (id) => nodeNames[id] || id,
    number,
    sat: (value) => number(value) + ' sat',
    msat: (value) => number(value) + ' msat',
  };
})();
