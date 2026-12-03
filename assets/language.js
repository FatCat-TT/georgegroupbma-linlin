document.addEventListener('click', event => {
  for (const picker of document.querySelectorAll('.language-picker[open]')) {
    if (!picker.contains(event.target)) picker.open = false;
  }
});

document.addEventListener('keydown', event => {
  const picker = event.target.closest('.language-picker[open]');
  if (event.key === 'Escape' && picker) {
    picker.open = false;
    picker.querySelector('summary').focus();
  }
});

document.addEventListener('focusout', event => {
  const picker = event.target.closest('.language-picker[open]');
  if (picker && !picker.contains(event.relatedTarget)) picker.open = false;
});
