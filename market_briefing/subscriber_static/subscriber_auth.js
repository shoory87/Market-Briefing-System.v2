(() => {
  const form = document.querySelector('#invite');
  if (!form) return;
  let token = new URLSearchParams(location.hash.slice(1)).get('t');
  history.replaceState(null, '', location.pathname + location.search);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    data.set('token', token);
    token = null;
    const response = await fetch(form.action, { method: 'POST', body: data, credentials: 'same-origin' });
    const destination = new URL(response.url, location.href);
    if (response.ok && response.redirected && destination.origin === location.origin && destination.pathname === '/app' && !destination.search && !destination.hash) {
      location.replace('/app');
    }
  });
})();
