// SPDX-License-Identifier: AGPL-3.0-only
// Presentation only. All probe, state and message results were computed in Python.
(() => {
  'use strict';
  const root = document.documentElement;
  const scenarios = [...document.querySelectorAll('[data-scenario-panel]')];
  const links = [...document.querySelectorAll('[data-select-scenario]')];
  const back = document.querySelector('#previous');
  const next = document.querySelector('#next');
  const play = document.querySelector('#play');
  const reset = document.querySelector('#reset');
  const language = document.querySelector('#language');
  const announcement = document.querySelector('#announcement');
  let scenarioIndex = 0;
  let stepIndex = 0;
  let timer = null;
  const english = () => root.lang === 'en';
  const label = (zh, en) => english() ? en : zh;
  const steps = () => [...scenarios[scenarioIndex].querySelectorAll('[data-step]')];
  const stop = () => { if (timer !== null) clearInterval(timer); timer = null; };
  function render() {
    scenarios.forEach((panel, index) => panel.classList.toggle('is-active', index === scenarioIndex));
    links.forEach((link, index) => {
      link.classList.toggle('is-active', index === scenarioIndex);
      if (index === scenarioIndex) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    });
    const currentSteps = steps();
    currentSteps.forEach((step, index) => step.classList.toggle('is-active', index === stepIndex));
    scenarios[scenarioIndex].querySelectorAll('[data-select-step]').forEach((button, index) => {
      button.classList.toggle('is-active', index === stepIndex);
      button.setAttribute('aria-pressed', String(index === stepIndex));
    });
    back.disabled = stepIndex === 0;
    next.disabled = stepIndex === currentSteps.length - 1;
    play.disabled = next.disabled && timer === null;
    play.textContent = timer === null ? label('播放', 'Play') : label('暂停', 'Pause');
    play.setAttribute('aria-pressed', String(timer !== null));
    language.textContent = english() ? '简体中文' : 'English';
    document.querySelector('#docs-link').href = 'https://docs.cbnv.me/astrbot-resource-monitor/' + (english() ? 'en/docs/' : 'docs/');
    announcement.textContent = label('样例步骤 ', 'Sample step ') + (stepIndex + 1) + ' / ' + currentSteps.length
      + (timer === null ? label(' · 已暂停', ' · Paused') : label(' · 回放中', ' · Playing'));
    root.dataset.scenario = scenarios[scenarioIndex].dataset.scenarioPanel;
    root.dataset.step = String(stepIndex);
    root.dataset.playing = String(timer !== null);
  }
  links.forEach((link, index) => link.addEventListener('click', event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    stop(); scenarioIndex = index; stepIndex = 0; render();
  }));
  scenarios.forEach((panel, index) => {
    panel.querySelectorAll('[data-select-step]').forEach((button, step) => button.addEventListener('click', () => {
      stop(); scenarioIndex = index; stepIndex = step; render();
    }));
  });
  back.addEventListener('click', () => { stop(); stepIndex = Math.max(0, stepIndex - 1); render(); });
  next.addEventListener('click', () => { stop(); stepIndex = Math.min(steps().length - 1, stepIndex + 1); render(); });
  reset.addEventListener('click', () => { stop(); stepIndex = 0; render(); });
  play.addEventListener('click', () => {
    if (timer !== null) stop();
    else if (stepIndex < steps().length - 1) timer = setInterval(() => {
      stepIndex += 1;
      if (stepIndex === steps().length - 1) stop();
      render();
    }, 1400);
    render();
  });
  language.addEventListener('click', () => {
    root.lang = english() ? 'zh-CN' : 'en';
    render();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) { stop(); render(); } });
  window.addEventListener('pagehide', stop);
  root.classList.add('js');
  render();
})();
