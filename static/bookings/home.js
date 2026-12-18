(() => {
  const list = document.querySelector('#shop-list');
  const search = document.querySelector('#shop-search');
  const empty = document.querySelector('#empty-shops');
  if (!list) return;
  let shops = [], page = 1, hasMore = false, searchTimer;

  function card(shop) {
    const article = document.createElement('article');
    article.className = 'shop-card';
    const top = document.createElement('div');
    top.className = 'shop-card-top';
    const avatar = document.createElement('span');
    avatar.className = 'shop-avatar';
    avatar.textContent = shop.name.trim().charAt(0).toUpperCase();
    const status = document.createElement('span');
    status.className = 'status-pill' + (shop.accepting_bookings ? '' : ' closed');
    status.textContent = shop.accepting_bookings ? 'Taking bookings' : 'Closed';
    top.append(avatar, status);
    const name = document.createElement('h3');
    name.textContent = shop.name;
    const address = document.createElement('p');
    address.className = 'shop-address';
    address.textContent = shop.address || 'Local independent car wash';
    const bottom = document.createElement('div');
    bottom.className = 'shop-card-bottom';
    const services = document.createElement('span');
    services.className = 'shop-services';
    services.textContent = shop.services.length ? shop.services.slice(0, 2).map(s => s.name).join(' · ') : 'Services coming soon';
    const link = document.createElement('a');
    link.className = 'shop-link';
    link.href = '/shop/' + encodeURIComponent(shop.slug) + '/';
    link.textContent = 'View shop →';
    bottom.append(services, link);
    article.append(top, name, address, bottom);
    return article;
  }

  function render() {
    list.replaceChildren(...shops.map(card));
    empty.classList.toggle('hidden', shops.length > 0);
    let more = document.querySelector('#load-more-shops');
    if (!more) { more = document.createElement('button'); more.id = 'load-more-shops'; more.className = 'button button-light'; more.textContent = 'Load more shops'; list.after(more); }
    more.hidden = !hasMore; more.disabled = false; more.textContent = 'Load more shops';
    if (!shops.length) {
      empty.textContent = 'No car wash shops are listed yet. Own a shop? Set up your page to get started.';
      empty.classList.remove('hidden');
    }
  }

  async function load(reset = false) {
    if (reset) { page = 1; shops = []; }
    const params = new URLSearchParams({page:String(page), q:(search.value || '').trim()});
    try {
      const response = await fetch(`/api/shops/?${params}`, {headers:{Accept:'application/json'}});
      if (!response.ok) throw new Error('Unable to load shops');
      const data = await response.json(); shops = reset ? data.results : shops.concat(data.results); hasMore = data.has_more; render();
    } catch { list.innerHTML = '<p class="empty-state">The directory is temporarily unavailable. Please refresh in a moment.</p>'; }
  }
  search.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => load(true), 250); });
  document.addEventListener('click', event => { if (event.target.id === 'load-more-shops') { page++; event.target.disabled = true; load(false); } });
  load(true);
})();
