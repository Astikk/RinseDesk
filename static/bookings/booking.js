(() => {
  const app = document.querySelector('#booking-app');
  if (!app) return;
  const slug = app.dataset.slug;
  const serviceList = document.querySelector('#service-list');
  const dateInput = document.querySelector('#booking-date');
  const slotsEl = document.querySelector('#slot-list');
  const form = document.querySelector('#booking-form');
  const bookButton = document.querySelector('#book-button');
  const message = document.querySelector('#booking-message');
  const status = document.querySelector('#shop-status');
  const advance = Number(app.dataset.advance || 30);
  let shop = null;
  let services = [];
  let selectedService = null;
  let selectedSlot = null;
  let availabilityRequest = 0;

  function csrfToken() {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return match ? decodeURIComponent(match[1]) : '';
  }
  function shopDate(tz) {
    const parts = new Intl.DateTimeFormat('en-CA', {timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(new Date());
    const part = Object.fromEntries(parts.map(p => [p.type, p.value]));
    return `${part.year}-${part.month}-${part.day}`;
  }
  function addDays(iso, days) {
    const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + days);
    return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  }
  function formatWait(until) { const minutes=Math.max(1,Math.ceil((new Date(until)-Date.now())/60000)); if(minutes<60)return `${minutes} minute${minutes===1?'':'s'}`; const hours=Math.ceil(minutes/60); return `${hours} hour${hours===1?'':'s'}`; }
  function money(minor, currency) {
    try { return new Intl.NumberFormat(undefined, {style: 'currency', currency}).format(minor / 100); }
    catch { return (minor / 100).toFixed(2) + ' ' + currency; }
  }
  function say(text, isError=false) { message.textContent = text; message.classList.toggle('error', isError); }
  function requestError(data) {
    if (data.detail) return data.detail;
    const first = Object.values(data)[0];
    return Array.isArray(first) ? first[0] : 'Please check the details and try again.';
  }
  function slotMessage(text) {
    const note = document.createElement('p'); note.className = 'muted'; note.textContent = text;
    slotsEl.replaceChildren(note);
  }

  function renderServices() {
    serviceList.replaceChildren();
    services.forEach((service, index) => {
      const label = document.createElement('label'); label.className = 'service-option' + (index === 0 ? ' active' : '');
      const radio = document.createElement('input'); radio.type = 'radio'; radio.name = 'service'; radio.value = service.id; radio.checked = index === 0;
      const info = document.createElement('span'); info.className = 'service-info';
      const name = document.createElement('b'); name.textContent = service.name;
      const details = document.createElement('span'); details.textContent = (service.description ? service.description + ' · ' : '') + service.duration_minutes + ' min';
      const price = document.createElement('span'); price.className = 'service-price'; price.textContent = money(service.price.amount_minor, service.price.currency);
      info.append(name, details); label.append(radio, info, price);
      label.addEventListener('click', () => {
        selectedService = service;
        document.querySelectorAll('.service-option').forEach(row => row.classList.remove('active'));
        label.classList.add('active'); selectedSlot = null; bookButton.disabled = true; bookButton.innerHTML = 'Choose a time first <span>→</span>'; loadSlots();
      });
      serviceList.append(label);
    });
    selectedService = services[0] || null;
    if (selectedService) loadSlots();
  }

  async function loadSlots() {
    const requestId = ++availabilityRequest;
    const requestedService = selectedService?.id;
    const requestedDate = dateInput.value;
    const previousSelection = selectedSlot;
    bookButton.disabled = true;
    if (!previousSelection) { bookButton.disabled = true; bookButton.innerHTML = 'Choose a time first <span>→</span>'; }
    if (!selectedService || !dateInput.value) { slotMessage('Choose a wash service to see times.'); return; }
    slotMessage('Checking open bays…');
    const url = `/api/shops/${encodeURIComponent(slug)}/availability/?date=${encodeURIComponent(requestedDate)}&service=${requestedService}`;
    try {
      const response = await fetch(url, {headers: {Accept: 'application/json'}});
      const data = await response.json();
      if (requestId !== availabilityRequest || requestedService !== selectedService?.id || requestedDate !== dateInput.value) return;
      if (!response.ok) throw new Error(requestError(data));
      if (!data.slots.length) { selectedSlot = null; bookButton.disabled = true; slotMessage(data.message || 'No times are available for this date.'); return; }
      slotsEl.replaceChildren();
      data.slots.forEach(slot => {
        const button = document.createElement('button'); button.type = 'button'; button.className = 'slot-button';
        button.textContent = slot.open ? slot.local_time : `${slot.local_time}  ×`;
        button.disabled = !slot.open;
        if (slot.booked) button.classList.add('already-booked');
        button.title = slot.booked ? 'Already booked' : (slot.open ? `${slot.available_bays} bay(s) available` : 'No wash bay is available for the full service');
        if (slot.open && previousSelection === slot.starts_at) { button.classList.add('selected'); }
        button.addEventListener('click', () => {
          document.querySelectorAll('.slot-button').forEach(el => el.classList.remove('selected'));
          button.classList.add('selected'); selectedSlot = slot.starts_at; bookButton.disabled = false;
          bookButton.innerHTML = `Book ${slot.local_time} <span>→</span>`; say('');
        });
        slotsEl.append(button);
      });
      if (!data.slots.some(slot => slot.open)) {
        selectedSlot = null; bookButton.disabled = true;
        const note = document.createElement('p'); note.className = 'muted'; note.textContent = data.is_open === false ? (data.message || 'This shop is closed.') : 'All listed times are fully booked.'; slotsEl.prepend(note);
      } else if (previousSelection) {
        const stillOpen = data.slots.some(slot => slot.open && slot.starts_at === previousSelection);
        if (stillOpen) { selectedSlot = previousSelection; bookButton.disabled = false; bookButton.innerHTML = `Book ${data.slots.find(slot => slot.starts_at === previousSelection).local_time} <span>→</span>`; }
        else { selectedSlot = null; bookButton.disabled = true; bookButton.innerHTML = 'Choose a time first <span>→</span>'; say('That time was just booked. Choose another open time.', true); }
      }
    } catch (error) { slotMessage('Could not load times. Please try again.'); }
  }

  dateInput.addEventListener('change', () => { selectedSlot = null; loadSlots(); });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!selectedSlot || !selectedService) return;
    bookButton.disabled = true; say('Confirming your appointment…');
    const values = Object.fromEntries(new FormData(form).entries());
    const payload = {...values, shop: slug, service_id: selectedService.id, starts_at: selectedSlot};
    try {
      const response = await fetch('/api/bookings/', {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRFToken': csrfToken()}, body: JSON.stringify(payload)});
      const data = await response.json();
      if (!response.ok) { if (response.status === 409) selectedSlot = null; throw new Error(requestError(data)); }
      const detail = new Intl.DateTimeFormat(undefined, {timeZone: shop.timezone_name, dateStyle: 'full', timeStyle: 'short'}).format(new Date(data.starts_at));
      document.querySelector('#confirm-detail').textContent = `${data.service} at ${data.shop} · ${detail} · ${data.bay}`;
      document.querySelector('#confirm-ref').textContent = data.reference;
      try {
        const key = `rinsedesk-bookings-${slug}`;
        const saved = JSON.parse(localStorage.getItem(key) || '[]').filter(item => item.reference !== data.reference);
        saved.unshift({reference:data.reference, service:data.service, starts_at:data.starts_at});
        localStorage.setItem(key, JSON.stringify(saved.slice(0,20)));
        window.dispatchEvent(new CustomEvent('rinsedesk-booking-saved', {detail:{slug}}));
      } catch {}
      document.querySelector('#confirmation').classList.remove('hidden');
      await loadSlots();
    } catch (error) { say(error.message || 'We could not confirm that slot. Please choose another time.', true); bookButton.disabled = !selectedSlot; if (!selectedSlot) await loadSlots(); }
  });

  fetch(`/api/shops/${encodeURIComponent(slug)}/`, {headers: {Accept: 'application/json'}})
    .then(response => { if (!response.ok) throw new Error('Shop unavailable'); return response.json(); })
    .then(data => {
      shop = data; services = data.services.filter(s => s.is_active);
      const accepting = data.accepting_bookings && services.length > 0;
      status.textContent = data.full_now ? 'Busy right now' : accepting ? 'Taking bookings' : 'Not taking bookings';
      const statusNote=document.querySelector('#shop-status-note');
      statusNote.classList.toggle('hidden',!data.full_now);
      statusNote.innerHTML=data.full_now ? `<span class="status-note-dot"></span><span>${data.full_until ? `Online bookings resume in about ${formatWait(data.full_until)}.` : 'Online bookings are paused. Please check back soon.'}</span>` : '';
      status.classList.toggle('closed', !accepting);
      document.querySelector('#shop-aside-status').textContent = data.full_now ? (data.full_until ? `Online bookings resume in about ${formatWait(data.full_until)}.` : 'Online bookings are paused. Please check back soon.') : !data.is_open ? (data.closed_message || 'Online bookings are closed') : (!data.accepting_bookings ? 'No active wash bays' : (!services.length ? 'No active services listed' : 'Taking appointments'));
      document.querySelector('#shop-open-days').textContent = data.open_days.length === 7 ? 'Every day' : data.open_days.map(day => ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][day]).join(', ') || 'No days selected';
      const today = shopDate(data.timezone_name); dateInput.min = today; dateInput.max = addDays(today, advance); dateInput.value = today;
      document.querySelector('#date-note').textContent = `Book up to ${advance} days ahead`;
      if (!services.length) { serviceList.innerHTML = '<p class="muted">This shop has no active services listed yet.</p>'; return; }
      renderServices();
    })
    .catch(error => { console.error('Unable to load shop details:', error); serviceList.innerHTML = '<p class="muted">This shop page is temporarily unavailable.</p>'; const days=document.querySelector('#shop-open-days'); if(days && !days.textContent.trim()) days.textContent='Hours unavailable'; });
  setInterval(() => { if (document.visibilityState === 'visible' && selectedService) loadSlots(); }, 90000);
})();
