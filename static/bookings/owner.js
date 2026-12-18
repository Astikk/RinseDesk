(() => {
  const root = document.querySelector('#owner-app');
  if (!root) return;
  const $ = selector => document.querySelector(selector);
  const toast = $('#owner-message');
  let shop = null;

  function csrfToken() {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return match ? decodeURIComponent(match[1]) : '';
  }
  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  }
  function notify(text, error=false) {
    toast.textContent = text; toast.classList.toggle('error', error); toast.classList.add('show');
    setTimeout(() => toast.classList.remove('show'), 3000);
  }
  async function api(url, options={}) {
    const headers = {'Accept': 'application/json', ...(options.headers || {})};
    if (options.body && !(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
    if (options.method && options.method !== 'GET') headers['X-CSRFToken'] = csrfToken();
    const response = await fetch(url, {...options, headers, credentials: 'same-origin'});
    if (response.status === 204) return null;
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      let detail = data.detail;
      if (!detail) { const first = Object.values(data)[0]; detail = Array.isArray(first) ? first[0] : 'Request failed. Please try again.'; }
      throw new Error(detail);
    }
    return data;
  }
  function formatWait(until) { const minutes=Math.max(1,Math.ceil((new Date(until)-Date.now())/60000)); if(minutes<60)return `${minutes} minute${minutes===1?'':'s'}`; const hours=Math.ceil(minutes/60); return `${hours} hour${hours===1?'':'s'}`; }
  function money(minor) {
    const currency = shop?.currency || 'INR';
    const amount = (Number(minor) || 0) / 100;
    try { return new Intl.NumberFormat(undefined, {style:'currency',currency}).format(amount); }
    catch { return amount.toFixed(2) + ' ' + currency; }
  }
  function showShop() {
    $('#open-title').textContent = shop.full_now ? 'Busy right now' : shop.is_open ? 'Open for bookings' : 'Closed to bookings';
    $('#open-copy').textContent = shop.full_now ? (shop.full_until ? `Online bookings resume in about ${formatWait(shop.full_until)}.` : 'Online bookings stay paused until you reopen them.') : shop.is_open ? 'Customers can see and reserve their open slots.' : 'Customers can still view your page, but they cannot reserve a slot.';
    $('#toggle-open').textContent = shop.is_open ? 'Close online bookings' : 'Reopen online bookings';
    $('#mark-full').textContent = shop.full_now ? 'Resume online bookings now' : 'Mark shop full';
    $('#full-duration').disabled = shop.full_now;
    $('#owner-live').style.color = shop.is_open ? '#78aa57' : '#b87869';
    $('#closed-message').value = shop.closed_message;
    const badge = $('#shop-status-icon');
    if (shop.logo) { badge.innerHTML = `<img src="${esc(shop.logo)}" alt="${esc(shop.name)} logo">`; } else { badge.textContent = shop.name.slice(0,1).toUpperCase(); }
    $('#logo-preview').src = shop.logo || ''; $('#logo-preview').hidden = !shop.logo;
    $('#saved-photos').innerHTML = (shop.photos || []).map(photo => `<div class="saved-photo"><img src="${esc(photo.url)}" alt="Uploaded shop photo"><button type="button" data-delete-photo="${photo.id}" aria-label="Delete photo">×</button></div>`).join('') || '<p class="photo-empty">No shop photos uploaded yet.</p>'; 
    $('#shop-name').value = shop.name; $('#shop-address').value = shop.address; $('#shop-phone').value = shop.phone;
    if (![...$('#shop-timezone').options].some(option => option.value === shop.timezone_name)) {
      const option = document.createElement('option'); option.value = shop.timezone_name; option.textContent = shop.timezone_name; $('#shop-timezone').append(option);
    }
    if (![...$('#shop-currency').options].some(option => option.value === shop.currency)) {
      const option = document.createElement('option'); option.value = shop.currency; option.textContent = shop.currency; $('#shop-currency').append(option);
    }
    $('#shop-timezone').value = shop.timezone_name; $('#shop-currency').value = shop.currency;
    $('#price-label').textContent = `Price (${shop.currency})`;
    $('#opens-at').value = shop.opens_at.slice(0,5); $('#closes-at').value = shop.closes_at.slice(0,5);
    $('#interval-minutes').value = shop.interval_minutes; $('#advance-days').value = shop.advance_booking_days;
    const openDays = shop.open_days?.length ? shop.open_days : [0,1,2,3,4,5,6];
    document.querySelectorAll('#open-days input[name="open_days"]').forEach(input => { input.checked = openDays.includes(Number(input.value)); });
    const expired = !shop.license_active && ['trial','active'].includes(shop.plan_status);
    $('#plan-title').textContent = expired ? 'Expired' : shop.plan_status.replace('_',' ');
    const expiry = new Date(shop.plan_expires_at);
    $('#plan-expiry').textContent = `${expired ? 'Trial expired' : shop.license_active ? 'Access through' : 'Access blocked'} ${expiry.toLocaleDateString(undefined,{year:'numeric',month:'long',day:'numeric'})}`;
  }
  async function loadShop() { shop = await api('/api/owner/shop/'); showShop(); }
  async function loadBays() {
    const bays = await api('/api/owner/bays/');
    $('#bay-list').innerHTML = bays.map(bay => `<div class="manage-row"><span>${esc(bay.name)}<small class="bay-state">${bay.is_active?'Active':'Off'}</small></span><div class="bay-actions"><button class="toggle-link" data-bay="${bay.id}" data-active="${bay.is_active}">${bay.is_active?'Turn off':'Turn on'}</button>${bay.booking_count?(bay.is_active?`<button class="toggle-link remove-bay" data-remove-bay="${bay.id}">Archive</button>`:'<span class="bay-archived">Archived</span>'):`<button class="toggle-link remove-bay" data-remove-bay="${bay.id}">Delete</button>`}</div></div>`).join('') || '<p class="muted">No wash bays yet. Add your first bay below.</p>';
  }
  async function loadServices() {
    const services = await api('/api/owner/services/');
    $('#service-admin-list').innerHTML = services.map(service => `<div class="service-row"><span><b>${esc(service.name)}</b><br><span>${service.duration_minutes} minutes${service.description?' · '+esc(service.description):''}</span></span><span class="price">${money(service.price_minor)}</span><button class="toggle-link" data-service="${service.id}" data-active="${service.is_active}">${service.is_active?'Shown':'Hidden'}</button></div>`).join('') || '<p class="muted">Add a service customers can book.</p>';
  }
  function dateLabel(iso) { return new Date(iso).toLocaleString(undefined,{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}); }
  let recordPage = 1, recordMore = false, unfinishedPage = 1, unfinishedMore = false, canceledPage = 1, canceledMore = false, recordQueryTimer;
  function renderRecord(item) {
    const isOnline = item.type === 'online';
    const identity = [item.customer_name, item.vehicle_plate].filter(Boolean).map(esc).join(' · ') || 'Customer';
    const details = [item.contact, item.service, item.bay && `Bay ${item.bay}`].filter(Boolean).map(esc).join(' · ');
    const status = item.status.replaceAll('_',' ');
    const actions = isOnline && ['booked','in_progress'].includes(item.status)
      ? `<div class="booking-actions record-actions"><button class="toggle-link" data-booking="${item.key.replace('online-','')}" data-status="completed">Done</button><button class="toggle-link" data-booking="${item.key.replace('online-','')}" data-status="canceled">Cancel</button></div>`
      : !isOnline ? `<div class="booking-actions record-actions"><button class="toggle-link" data-walkin-edit="${item.key.replace('offline-','')}" data-name="${esc(item.customer_name)}" data-plate="${esc(item.vehicle_plate)}" data-amount="${(item.amount_minor/100).toFixed(2)}">Edit</button><button class="toggle-link" data-walkin-delete="${item.key.replace('offline-','')}">Delete</button></div>` : '<span class="record-actions-empty"></span>';
    return `<article class="record-row"><div class="record-who"><b>${identity}</b><span>${details || (isOnline?'Online appointment':'Walk-in')}</span></div><span class="record-kind ${item.type}">${isOnline?'Online':'Walk-in'}</span><div class="record-when"><b>${dateLabel(item.date)}</b><span>${esc(status)}</span></div><strong class="record-amount">${money(item.amount_minor)}</strong>${actions}</article>`;
  }
  async function loadRecords(reset=true) {
    if (reset) recordPage = 1;
    const params = new URLSearchParams({section:'diary',page:String(recordPage),type:$('#record-type').value,period:$('#record-period').value,q:$('#record-search').value.trim()});
    let data;
    try { data = await api(`/api/owner/records/?${params}`); }
    catch (error) {
      $('#records-total').textContent = '—';
      $('#records-count').textContent = 'Records could not be loaded';
      $('#records-list').innerHTML = `<p class="records-error">Could not load appointments and wash records. ${esc(error.message)} Use Refresh to try again.</p>`;
      throw error;
    }
    $('#records-total').textContent = money(data.total_amount_minor);
    $('#records-count').textContent = `${data.total_count} record${data.total_count===1?'':'s'} in results`;
    const rows = data.items.map(renderRecord).join('');
    if (reset) $('#records-list').innerHTML = rows || '<p class="muted records-empty">No records match these filters.</p>';
    else $('#records-list').insertAdjacentHTML('beforeend', rows);
    recordMore = data.has_more;
    $('#load-more-records').hidden = !recordMore;
  }
  async function loadUnfinished(reset=true) {
    if (reset) unfinishedPage = 1;
    const params = new URLSearchParams({section:'unfinished',page:String(unfinishedPage),type:$('#record-type').value,period:$('#record-period').value,q:$('#record-search').value.trim()});
    try {
      const data = await api(`/api/owner/records/?${params}`);
      $('#unfinished-count').textContent = `${data.total_count} unfinished`;
      const rows = data.items.map(renderRecord).join('');
      if (reset) $('#unfinished-list').innerHTML = rows || '<p class="muted records-empty">No unfinished appointments match these filters.</p>';
      else $('#unfinished-list').insertAdjacentHTML('beforeend', rows);
      unfinishedMore = data.has_more;
      $('#load-more-unfinished').hidden = !unfinishedMore;
    } catch (error) {
      $('#unfinished-count').textContent = 'Could not load appointments';
      $('#unfinished-list').innerHTML = `<p class="records-error">Could not load unfinished appointments. ${esc(error.message)} Use Refresh to try again.</p>`;
      throw error;
    }
  }
  async function loadCanceled(reset=true) {
    if (reset) canceledPage = 1;
    const params = new URLSearchParams({section:'canceled',page:String(canceledPage),type:$('#record-type').value,period:$('#record-period').value,q:$('#record-search').value.trim()});
    const data = await api(`/api/owner/records/?${params}`);
    $('#canceled-count').textContent = `${data.total_count} canceled`;
    const rows = data.items.map(renderRecord).join('');
    if (reset) $('#canceled-list').innerHTML = rows || '<p class="muted records-empty">No canceled appointments match these filters.</p>';
    else $('#canceled-list').insertAdjacentHTML('beforeend', rows);
    canceledMore = data.has_more;
    $('#load-more-canceled').hidden = !canceledMore;
  }
  async function refreshRecords() { await Promise.all([loadRecords(), loadUnfinished(), loadCanceled()]); }
  async function openRecordsView() {
    window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}#records`);
    $('#owner-main-view').hidden = true;
    $('#records-view').hidden = false;
    $('#canceled-section').hidden = false;
    $('#show-records-view').hidden = true;
    $('#back-to-dashboard').hidden = false;
    try { await refreshRecords(); } catch (error) { notify(error.message,true); }
    window.scrollTo({top:0,behavior:'smooth'});
  }
  function closeRecordsView() {
    window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`);
    $('#records-view').hidden = true;
    $('#canceled-section').hidden = true;
    $('#owner-main-view').hidden = false;
    $('#show-records-view').hidden = false;
    $('#back-to-dashboard').hidden = true;
    window.scrollTo({top:0,behavior:'smooth'});
  }
  async function reloadAll() {
    try { await loadShop(); await Promise.all([loadBays(), loadServices()]); }
    catch (error) { notify(error.message, true); }
    if (window.location.hash === '#records') await openRecordsView();
  }
  $('#toggle-open').addEventListener('click', async () => {
    try { shop = await api('/api/owner/shop/', {method:'PATCH',body:JSON.stringify({is_open:!shop.is_open,closed_message:$('#closed-message').value})}); showShop(); notify(shop.is_open?'Online bookings are open.':'Online bookings are closed.'); }
    catch (error) { notify(error.message,true); }
  });
  $('#mark-full').addEventListener('click', async () => {
    try {
      const isAlreadyFull = shop.full_now;
      let fullUntil = null;
      if (!isAlreadyFull) {
        const duration = $('#full-duration').value;
        if (duration !== 'manual') fullUntil = new Date(Date.now() + (duration === '480' ? 8 * 60 : Number(duration)) * 60000).toISOString();
      }
      shop = await api('/api/owner/shop/', {method:'PATCH',body:JSON.stringify({is_full:!isAlreadyFull,full_until:fullUntil})});
      showShop(); notify(shop.full_now ? 'Online bookings paused while the shop is full.' : 'Online bookings resumed.');
    } catch(error) { notify(error.message,true); }
  });
  $('#closed-message').addEventListener('change', async () => {
    try { shop = await api('/api/owner/shop/', {method:'PATCH',body:JSON.stringify({closed_message:$('#closed-message').value})}); }
    catch (error) { notify(error.message,true); }
  });
  $('#hours-form').addEventListener('submit', async event => {
    event.preventDefault();
    const openDays = [...document.querySelectorAll('#open-days input[name="open_days"]:checked')].map(input=>Number(input.value));
    if (!openDays.length) { notify('Select at least one open day. To close bookings temporarily, use Shop Status above.', true); return; }
    try {
      shop = await api('/api/owner/shop/', {method:'PATCH',body:JSON.stringify({opens_at:$('#opens-at').value,closes_at:$('#closes-at').value,open_days:openDays,interval_minutes:Number($('#interval-minutes').value),advance_booking_days:Number($('#advance-days').value)})});
      showShop(); notify('Opening hours and booking window saved.');
    } catch (error) { notify(error.message,true); }
  });
  $('#profile-form').addEventListener('submit', async event => {
    event.preventDefault();
    try {
      const logoFile = $('#shop-logo').files[0];
      const values = {name:$('#shop-name').value,address:$('#shop-address').value,phone:$('#shop-phone').value,timezone_name:$('#shop-timezone').value,currency:$('#shop-currency').value};
      if (logoFile) {
        if (logoFile.size > 5 * 1024 * 1024) throw new Error('Logo must be 5 MB or smaller.');
        const data = new FormData(); Object.entries(values).forEach(([key,value]) => data.append(key,value));
        data.append('logo',logoFile);
        shop = await api('/api/owner/shop/', {method:'PATCH',body:data});
      } else { shop = await api('/api/owner/shop/', {method:'PATCH',body:JSON.stringify(values)}); }
      showShop(); $('#shop-logo').value=''; notify('Shop details saved.'); await loadServices();
    } catch (error) { notify(error.message,true); }
  });
  const publicLink = `${window.location.origin}${$('#public-shop-link').dataset.shopPath}`;
  $('#public-shop-link').value = publicLink;
  $('#copy-shop-link').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(publicLink); notify('Booking link copied.'); }
    catch { $('#public-shop-link').select(); document.execCommand('copy'); notify('Booking link copied.'); }
  });
  $('#share-shop-link').addEventListener('click', async () => {
    const shareData = {title: shop?.name || 'Book a car wash', text: `Book your wash at ${shop?.name || 'our shop'}`, url: publicLink};
    if (navigator.share) { try { await navigator.share(shareData); } catch (error) { if (error.name !== 'AbortError') notify('Could not open sharing options.', true); } }
    else { window.open(`https://wa.me/?text=${encodeURIComponent(`${shareData.text}: ${publicLink}`)}`, '_blank', 'noopener'); }
  });
  $('#toggle-shop-qr').addEventListener('click', event => {
    const wrap=$('#shop-qr-wrap'), open=wrap.hidden; wrap.hidden=!open;
    event.currentTarget.textContent=open?'Hide QR code':'Show QR code'; event.currentTarget.setAttribute('aria-expanded',String(open));
  });
  $('#shop-currency').addEventListener('change', () => { $('#price-label').textContent = `Price (${$('#shop-currency').value})`; });
  $('#shop-logo').addEventListener('change', () => { const file=$('#shop-logo').files[0]; if(file){ $('#logo-preview').src=URL.createObjectURL(file); $('#logo-preview').hidden=false; } });
  $('#shop-photos').addEventListener('change', () => { $('#photos-preview').innerHTML=[...$('#shop-photos').files].map(file=>`<img class="image-preview" src="${URL.createObjectURL(file)}" alt="Selected shop photo">`).join(''); });
  $('#save-photos').addEventListener('click', async () => {
    const files=[...$('#shop-photos').files]; if(!files.length){notify('Choose one or more photos first.',true);return;}
    if(files.some(file=>file.size>5*1024*1024)){notify('Each photo must be 5 MB or smaller.',true);return;}
    if(files.length>12){notify('Upload up to 12 photos at a time.',true);return;}
    try { const data=new FormData(); files.forEach(file=>data.append('photos',file)); shop=await api('/api/owner/shop/',{method:'PATCH',body:data}); showShop(); $('#shop-photos').value=''; $('#photos-preview').innerHTML=''; notify('Shop photos uploaded.'); }
    catch(error){notify(error.message,true);}
  });
  $('#saved-photos').addEventListener('click', async event => { const button=event.target.closest('[data-delete-photo]'); if(!button)return; try { await api(`/api/owner/shop/photos/${button.dataset.deletePhoto}/`,{method:'DELETE'}); shop=await api('/api/owner/shop/'); showShop(); notify('Shop photo deleted.'); } catch(error){notify(error.message,true);} });
    $('#add-bay-form').addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const name = new FormData(form).get('name');
    try {
      await api('/api/owner/bays/', {method:'POST',body:JSON.stringify({name})});
      form.reset(); await loadBays(); notify('Wash bay added.');
    } catch (error) { notify(error.message,true); }
  });
  $('#bay-list').addEventListener('click', async event => {
    const toggle = event.target.closest('[data-bay]'); if (!toggle) return;
    try {
      await api(`/api/owner/bays/${toggle.dataset.bay}/`, {method:'PATCH',body:JSON.stringify({is_active:toggle.dataset.active!=='true'})});
      await loadBays(); notify('Bay availability updated.');
    } catch (error) { notify(error.message,true); }
  });
  $('#bay-list').addEventListener('click', async event => {
    const button = event.target.closest('[data-remove-bay]'); if (!button) return;
    try {
      const result = await api(`/api/owner/bays/${button.dataset.removeBay}/`, {method:'DELETE'});
      await loadBays(); notify(result?.detail || 'Wash bay deleted.');
    } catch (error) { notify(error.message,true); }
  });
  $('#add-service-form').addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget, values = Object.fromEntries(new FormData(form).entries());
    values.duration_minutes = Number(values.duration_minutes); values.price_minor = Math.round(Number(values.price_minor)*100);
    try { await api('/api/owner/services/', {method:'POST',body:JSON.stringify(values)}); form.reset(); form.elements.duration_minutes.value=30; await loadServices(); notify('Service added to your customer page.'); }
    catch (error) { notify(error.message,true); }
  });
  $('#service-admin-list').addEventListener('click', async event => {
    const button = event.target.closest('[data-service]'); if (!button) return;
    try { await api(`/api/owner/services/${button.dataset.service}/`, {method:'PATCH',body:JSON.stringify({is_active:button.dataset.active!=='true'})}); await loadServices(); notify('Service visibility updated.'); }
    catch (error) { notify(error.message,true); }
  });
  $('#records-list').addEventListener('click', async event => {
    const button = event.target.closest('[data-booking], [data-walkin-edit], [data-walkin-delete]'); if (!button) return;
    try {
      if (button.dataset.booking) { await api(`/api/owner/bookings/${button.dataset.booking}/`, {method:'PATCH',body:JSON.stringify({status:button.dataset.status})}); notify('Appointment updated.'); }
      else if (button.dataset.walkinDelete) { if (!window.confirm('Delete this walk-in record?')) return; await api(`/api/owner/walk-ins/${button.dataset.walkinDelete}/`, {method:'DELETE'}); notify('Walk-in record deleted.'); }
      else {
        const form=$('#walkin-form'); form.dataset.saleId=button.dataset.walkinEdit; form.elements.customer_name.value=button.dataset.name; form.elements.vehicle_plate.value=button.dataset.plate; form.elements.amount.value=button.dataset.amount; form.hidden=false; $('#toggle-walkin-form').textContent='Editing walk-in record'; $('#cancel-walkin-edit').hidden=false; form.scrollIntoView({behavior:'smooth',block:'center'});
      }
      await refreshRecords();
    } catch (error) { notify(error.message,true); }
  });
  $('#unfinished-list').addEventListener('click', async event => {
    const button = event.target.closest('[data-booking]'); if (!button) return;
    try { await api(`/api/owner/bookings/${button.dataset.booking}/`, {method:'PATCH',body:JSON.stringify({status:button.dataset.status})}); await refreshRecords(); notify(button.dataset.status==='completed'?'Appointment marked done and added to the shop diary.':'Appointment updated.'); }
    catch (error) { notify(error.message,true); }
  });
  $('#walkin-form').addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form).entries());
    values.amount = Number(values.amount);
    try {
      const editing = form.dataset.saleId;
      await api(editing ? `/api/owner/walk-ins/${editing}/` : '/api/owner/walk-ins/', {method:editing?'PATCH':'POST',body:JSON.stringify(values)});
      form.reset(); delete form.dataset.saleId; await refreshRecords(); form.hidden=true; $('#toggle-walkin-form').textContent='Record a walk-in wash'; $('#cancel-walkin-edit').hidden=true; notify(editing?'Walk-in record updated.':'Walk-in wash recorded.');
    } catch (error) { notify(error.message,true); }
  });
  $('#record-search').addEventListener('input', () => { clearTimeout(recordQueryTimer); recordQueryTimer=setTimeout(()=>refreshRecords().catch(error=>notify(error.message,true)),300); });
  $('#record-type').addEventListener('change', () => refreshRecords().catch(error=>notify(error.message,true)));
  $('#record-period').addEventListener('change', () => refreshRecords().catch(error=>notify(error.message,true)));
  $('#load-more-records').addEventListener('click', () => { if(!recordMore)return; recordPage++; loadRecords(false).catch(error=>notify(error.message,true)); });
  $('#load-more-unfinished').addEventListener('click', () => { if(!unfinishedMore)return; unfinishedPage++; loadUnfinished(false).catch(error=>notify(error.message,true)); });
  $('#load-more-canceled').addEventListener('click', () => { if(!canceledMore)return; canceledPage++; loadCanceled(false).catch(error=>notify(error.message,true)); });
  $('#refresh-records').addEventListener('click', async event => {
    event.preventDefault(); event.stopPropagation();
    try { await refreshRecords(); }
    catch (error) { notify(error.message,true); }
    finally {
      $('#owner-main-view').hidden = true;
      $('#records-view').hidden = false;
      $('#show-records-view').hidden = true;
      $('#back-to-dashboard').hidden = false;
    }
  });
  $('#show-records-view').addEventListener('click', openRecordsView);
  $('#back-to-dashboard').addEventListener('click', closeRecordsView);
  $('#toggle-walkin-form').addEventListener('click', event => { const form=$('#walkin-form'); form.hidden=!form.hidden; event.currentTarget.textContent=form.hidden?'Record a walk-in wash':'Close walk-in form'; if(!form.hidden)form.querySelector('input').focus(); });
  $('#cancel-walkin-edit').addEventListener('click', () => { const form=$('#walkin-form'); form.reset(); delete form.dataset.saleId; form.hidden=true; $('#cancel-walkin-edit').hidden=true; $('#toggle-walkin-form').textContent='Record a walk-in wash'; });
  setInterval(() => { if (document.visibilityState === 'visible' && !$('#records-view').hidden) refreshRecords().catch(() => {}); }, 60000);
  reloadAll();
})();
