(() => {
  const gallery = document.querySelector('#shop-gallery');
  if (!gallery) return;
  const main = gallery.querySelector('#gallery-current');
  const count = gallery.querySelector('#gallery-count');
  const tabs = [...gallery.querySelectorAll('[data-photo]')];
  let index = 0;
  const show = next => {
    if (!tabs.length) return;
    index = (next + tabs.length) % tabs.length;
    main.src = tabs[index].dataset.photo;
    count.textContent = `${index + 1} / ${tabs.length}`;
    tabs.forEach((tab, i) => tab.setAttribute('aria-selected', i === index ? 'true' : 'false'));
  };
  tabs.forEach((tab, i) => tab.addEventListener('click', () => show(i)));
  gallery.querySelector('.previous')?.addEventListener('click', () => show(index - 1));
  gallery.querySelector('.next')?.addEventListener('click', () => show(index + 1));
  let touchStart = 0;
  main.addEventListener('touchstart', e => { touchStart = e.changedTouches[0].clientX; }, {passive:true});
  main.addEventListener('touchend', e => {
    const delta = e.changedTouches[0].clientX - touchStart;
    if (Math.abs(delta) > 45) show(index + (delta < 0 ? 1 : -1));
  }, {passive:true});
  main.addEventListener('click', () => {
    const viewer = document.createElement('div');
    viewer.className = 'photo-viewer';
    viewer.innerHTML = '<button class="viewer-close" aria-label="Close photo">×</button><button class="viewer-prev" aria-label="Previous photo">‹</button><img alt="Shop photo"><button class="viewer-next" aria-label="Next photo">›</button><span></span>';
    document.body.append(viewer);
    const large = viewer.querySelector('img');
    const label = viewer.querySelector('span');
    const sync = n => { show(n); large.src = main.src; label.textContent = `${index + 1} / ${tabs.length || 1}`; };
    large.src = main.src; label.textContent = `${index + 1} / ${tabs.length || 1}`;
    viewer.querySelector('.viewer-close').onclick = () => viewer.remove();
    viewer.querySelector('.viewer-prev').onclick = () => sync(index - 1);
    viewer.querySelector('.viewer-next').onclick = () => sync(index + 1);
    viewer.addEventListener('click', e => { if (e.target === viewer) viewer.remove(); });
    const key = e => {
      if (e.key === 'Escape') { viewer.remove(); document.removeEventListener('keydown', key); }
      if (e.key === 'ArrowLeft') sync(index - 1);
      if (e.key === 'ArrowRight') sync(index + 1);
    };
    document.addEventListener('keydown', key);
  });
})();
