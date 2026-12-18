(() => {
  const root = document.querySelector('#reviews-section');
  if (!root) return;
  const slug = root.dataset.slug;
  const list = document.querySelector('#review-list');
  const message = document.querySelector('#review-message');
  const form = document.querySelector('#review-form');
  const submit = form?.querySelector('button[type=submit]');
  const stars = n => '★'.repeat(n) + '☆'.repeat(5 - n);
  const csrf = () => decodeURIComponent(document.cookie.match(/(?:^|; )csrftoken=([^;]*)/)?.[1] || '');
  const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function render(data) {
    document.querySelector('#review-average').textContent = data.average ?? '—';
    document.querySelector('#review-stars').textContent = data.average ? stars(Math.round(data.average)) : '☆☆☆☆☆';
    document.querySelector('#review-count').textContent = `${data.count} ${data.count === 1 ? 'review' : 'reviews'}`;
    list.innerHTML = data.reviews.map(r => `<article class="review-card"><div class="review-card-top"><b>${escapeHTML(r.customer)}</b><span class="review-stars">${stars(r.rating)}</span></div><small>${new Date(r.updated_at || r.created_at).toLocaleDateString()}</small>${r.comment ? `<p>${escapeHTML(r.comment)}</p>` : ''}</article>`).join('') || '<p class="muted">No reviews yet. Be the first to share your experience.</p>';
    if (data.my_review && form) {
      form.elements.customer_name.value = data.my_review.customer;
      form.elements.customer_name.readOnly = true;
      form.elements.customer_name.setAttribute('aria-description', 'Your review name stays the same when you update your review.');
      form.elements.rating.value = data.my_review.rating;
      form.elements.comment.value = data.my_review.comment;
      submit.textContent = 'Update my review';
    }
  }
  async function load() {
    try {
      const response = await fetch(`/api/shops/${encodeURIComponent(slug)}/reviews/`, {credentials:'same-origin', headers:{Accept:'application/json'}});
      if (!response.ok) throw new Error();
      render(await response.json());
    } catch { document.querySelector('#review-count').textContent = 'Reviews unavailable right now'; }
  }
  if (form) form.addEventListener('submit', async event => {
    event.preventDefault();
    message.textContent = 'Submitting…'; message.classList.remove('error');
    const payload = Object.fromEntries(new FormData(form));
    try {
      const response = await fetch(`/api/shops/${encodeURIComponent(slug)}/reviews/`, {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','Accept':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(payload)});
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || Object.values(result)[0]?.[0] || 'Could not submit review.');
      message.textContent = result.updated ? 'Your review has been updated.' : 'Thanks for your review.';
      form.elements.customer_name.readOnly = true;
      submit.textContent = 'Update my review';
      await load();
    } catch (error) { message.textContent = error.message; message.classList.add('error'); }
  });
  load();
})();
