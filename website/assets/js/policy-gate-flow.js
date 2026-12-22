document.querySelectorAll('.iac-policy-flow').forEach(flow => {
  flow.querySelectorAll('[data-policy-choice]').forEach(button => {
    button.addEventListener('click', () => {
      const choice = button.dataset.policyChoice;
      flow.querySelectorAll('[data-policy-choice]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      flow.querySelectorAll('[data-policy-panel]').forEach(panel => { panel.hidden = panel.dataset.policyPanel !== choice; });
    });
  });
});
