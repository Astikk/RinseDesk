(() => {
  const form = document.querySelector('#manage-booking-form');
  const result = document.querySelector('#manage-booking-result');
  if (!form || !result) return;
  const csrf = () => decodeURIComponent(document.cookie.match(/(?:^|; )csrftoken=([^;]*)/)?.[1] || '');
  let lastLookup = null;
  async function request(action) {
    const response = await fetch('/api/bookings/manage/', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json','Accept':'application/json','X-CSRFToken':csrf()}, body:JSON.stringify({...lastLookup, action})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not find the booking.');
    return data;
  }
  function show(data) {
    result.replaceChildren();
    const info = document.createElement('p');
    info.textContent = `${data.service} at ${data.shop} · ${new Date(data.starts_at).toLocaleString()} · ${data.status.replaceAll('_',' ')}`;
    result.append(info);
    if (data.can_cancel) {
      const button = document.createElement('button'); button.type='button'; button.className='button button-light'; button.textContent='Cancel this booking';
      button.addEventListener('click', async () => {
        if (!window.confirm('Cancel this appointment?')) return;
        button.disabled=true;
        try { show(await request('cancel')); }
        catch(error) { result.textContent=error.message; }
      });
      result.append(button);
    }
  }
  form.addEventListener('submit', async event => {
    event.preventDefault(); result.textContent='Looking up your booking…';
    lastLookup=Object.fromEntries(new FormData(form));
    try { show(await request('lookup')); }
    catch(error) { result.textContent=error.message; }
  });
})();
