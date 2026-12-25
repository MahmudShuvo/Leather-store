/* Storefront. Products, prices, stock, delivery and orders come from Django: see shop/views.py. */
{
  /* ============ 1. DATA FROM THE SERVER ============ */
  const $ = (i) => document.getElementById(i),
    esc = (s) => String(s).replace(/[&<>"']/g, (m) => '&#' + m.charCodeAt() + ';'),
    tk = (n) => 'Tk ' + n.toLocaleString('en-IN'),
    by = (id) => P.find((p) => p.id === id);
  let P, CAT, BACK, SHIP, FREE, PROMO, TOP;
  const load = (d) => {
    P = d.products;
    COL = d.colours;
    CAT = {};
    BACK = {};
    d.categories.forEach((c) => {
      CAT[c.slug] = c.name;
      BACK[c.slug] = c.back;
    });
    SHIP = d.zones;
    FREE = d.free;
    PROMO = d.promo;
    TOP = Math.ceil(Math.max(1000, ...P.map((p) => p.price)) / 1000) * 1000;
  };
  load(JSON.parse($('data').textContent));
  const left = (p, c, s) => p?.stock[c]?.[s] || 0;
  const api = async (url, body) => {
    let r, d;
    try {
      r = await fetch(
        '/api/' + url,
        body
          ? {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': document.cookie.match(/csrftoken=([^;]+)/)?.[1] || '',
              },
              body: JSON.stringify(body),
            }
          : {},
      );
    } catch {
      throw { error: 'The store could not be reached. Check your connection, then try again.' };
    }
    try {
      d = await r.json();
    } catch {
      throw { error: 'Something went wrong in the store. Reload the page and try again.' };
    }
    if (!r.ok) throw d;
    return d;
  };
  const fresh = async () => {
    try {
      load(await api('store'));
      tidy();
    } catch {}
  };

  const pic = (p, col, lab) =>
    p.photo
      ? `<img src="${esc(p.photo)}" alt="${esc(p.name)}">`
      : `<svg viewBox="0 0 400 400" style="${pal(col)}" ${lab ? `role="img" aria-label="${esc(p.name)} in ${esc(col)}"` : 'aria-hidden="true"'}><rect width="400" height="400" fill="${BACK[p.cat]}"/><path d="M0 268H400V400H0Z" fill="#5a0f1c" opacity=".07"/>${art(p.art)}</svg>`;

  /* ============ 2. STATE ============ */
  let S = { cart: [], wish: [], last: null, code: '', pct: 0, area: 0 };
  try {
    Object.assign(S, JSON.parse(localStorage.getItem('phor-store') || '{}'));
  } catch {}
  /* Drop anything no longer sold. */
  const tidy = () => {
    S.cart = S.cart.filter((i) => by(i.id)?.stock[i.c]?.[i.s] !== undefined);
    S.wish = S.wish.filter(by);
    if (!SHIP.some((z) => z.id === S.area)) S.area = SHIP[0]?.id || 0;
  };
  tidy();
  const zone = () => SHIP.find((z) => z.id === S.area) || { name: '', time: '', price: 0 };
  const F0 = () => ({ who: '', col: '', max: TOP, sort: 'best', q: '' });
  let F = F0(),
    sel = {},
    draft = {},
    route = '',
    done = null;
  const save = () => {
    try {
      localStorage.setItem('phor-store', JSON.stringify(S));
    } catch {}
    count();
  };
  const count = () => {
    const n = S.cart.reduce((a, i) => a + i.q, 0);
    $('cn').textContent = n;
    $('cn').hidden = !n;
    $('cb').setAttribute('aria-label', `Open cart, ${n} item${n === 1 ? '' : 's'}`);
    $('wn').textContent = S.wish.length;
    $('wn').hidden = !S.wish.length;
  };
  let tt;
  const toast = (m) => {
    $('toast').textContent = m;
    $('toast').classList.add('on');
    clearTimeout(tt);
    tt = setTimeout(() => $('toast').classList.remove('on'), 2200);
  };
  const tot = () => {
    const sub = S.cart.reduce((a, i) => a + by(i.id).price * i.q, 0),
      off = Math.round((sub * (S.code ? S.pct : 0)) / 100),
      ship = !sub || sub - off >= FREE ? 0 : zone().price;
    return { sub, off, ship, all: sub - off + ship };
  };
  const sum = (t, area) =>
    `<dl class="sum"><div><dt>Subtotal</dt><dd>${tk(t.sub)}</dd></div>${t.off ? `<div><dt>Discount</dt><dd>&minus;${tk(t.off)}</dd></div>` : ''}<div><dt>Delivery, ${esc(area)}</dt><dd>${t.ship ? tk(t.ship) : 'Free'}</dd></div><div class="t"><dt>Total</dt><dd>${tk(t.all)}</dd></div></dl>`;

  /* ============ 3. VIEWS ============ */
  const heart = (p) =>
    `<button class="heart" data-wish="${p.id}" aria-pressed="${S.wish.includes(p.id)}" aria-label="Save ${esc(p.name)}"><svg viewBox="0 0 24 24"><path d="M12 20S3.500 15 3.500 8.800A4.600 4.600 0 0 1 12 6.400a4.600 4.600 0 0 1 8.500 2.400C20.500 15 12 20 12 20Z"/></svg></button>`;
  const gone = (p) => p.cols.every((c) => p.sizes.every((s) => !left(p, c, s)));
  const card = (p, col) =>
    `<article class="card"><div class="pic">${pic(p, col && p.cols.includes(col) ? col : p.cols[0])}</div>${gone(p) ? '<span class="tag">Sold out</span>' : p.was ? `<span class="tag">Save ${tk(p.was - p.price)}</span>` : p.tag === 'new' ? '<span class="tag">New</span>' : ''}${heart(p)}<h3><a href="#p-${p.id}">${esc(p.name)}</a></h3><div class="price">${tk(p.price)}${p.was ? `<s>${tk(p.was)}</s>` : ''}</div><div class="dots" role="img" aria-label="Colours: ${esc(p.cols.join(', '))}">${p.cols.map((k) => `<i style="--c:${COL[k]}"></i>`).join('')}</div></article>`;
  const found = (cat) => {
    const ws = F.q.toLowerCase().split(/\s+/).filter(Boolean);
    const r = P.filter(
      (p) =>
        (!cat || p.cat === cat) &&
        (!F.who || p.who === F.who || p.who === 'Unisex') &&
        (!F.col || p.cols.includes(F.col)) &&
        p.price <= F.max &&
        ws.every((w) => {
          w = w.length > 3 ? w.replace(/s$/, '') : w;
          return [p.name, CAT[p.cat], p.who, p.text, ...p.cols].join(' ').toLowerCase().includes(w);
        }),
    );
    const o = {
      best: (a, b) => (b.tag === 'best') - (a.tag === 'best'),
      low: (a, b) => a.price - b.price,
      high: (a, b) => b.price - a.price,
      new: (a, b) => (b.tag === 'new') - (a.tag === 'new'),
    };
    return r.sort(o[F.sort]);
  };
  const results = () => {
    const cat = CAT[route] ? route : '',
      r = found(cat);
    $('num').textContent = `${r.length} product${r.length === 1 ? '' : 's'}`;
    $('mx').textContent = tk(F.max);
    $('res').innerHTML = r.length
      ? `<div class="grid">${r.map((p) => card(p, F.col)).join('')}</div>`
      : `<div class="empty"><h2>Nothing matches those filters</h2><p>Try another colour or raise the price limit.</p><button class="btn" data-clear>Clear filters</button></div>`;
    document.querySelectorAll('[data-who]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.who === F.who));
    document.querySelectorAll('[data-col]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.col === F.col));
  };
  const shop = () => {
    const cat = CAT[route] || '';
    $('view').innerHTML =
      `<div class="head"><div><h1>${F.q ? `Results for “${esc(F.q)}”` : esc(cat || 'All products')}</h1><p id="num" style="margin-top:8px" role="status"></p></div><label>Sort by <select id="sort"><option value="best">Featured</option><option value="new">Newest</option><option value="low">Price, low to high</option><option value="high">Price, high to low</option></select></label></div>
<div class="two"><aside><details class="fil" ${innerWidth > 860 ? 'open' : ''}><summary>Filters</summary><fieldset><legend>For</legend><div class="opts">${['', 'Men', 'Women'].map((w) => `<button class="chip" data-who="${w}">${w || 'Everyone'}</button>`).join('')}</div></fieldset><fieldset><legend>Colour</legend><div class="opts">${Object.keys(
        COL,
      )
        .map(
          (k) =>
            `<button class="sw" data-col="${esc(k)}" style="--c:${COL[k]}" aria-label="${esc(k)}" title="${esc(k)}"></button>`,
        )
        .join(
          '',
        )}</div></fieldset><fieldset><legend><label for="max">Up to <span id="mx"></span></label></legend><input id="max" type="range" min="500" max="${TOP}" step="500" value="${F.max}"></fieldset><button class="link" data-clear>Clear filters</button></details></aside><div id="res"></div></div>`;
    $('sort').value = F.sort;
    results();
  };
  const care = `<ul><li>Wipe with a dry cloth after wearing.</li><li>Let wet leather dry in the shade, never by a heater.</li><li>Condition every two to three months.</li></ul>`;
  const mm = {
    36: '22.5',
    37: '23.5',
    38: '24',
    39: '25',
    40: '25.5',
    41: '26',
    42: '26.5',
    43: '27.5',
    44: '28',
    45: '29',
  };
  const sz = `<table><thead><tr><th>EU size</th><th>Foot length, about</th></tr></thead><tbody>${Object.entries(mm)
    .map(([a, b]) => `<tr><td>${a}</td><td>${b} cm</td></tr>`)
    .join('')}</tbody></table>`;
  const picks = (p) => {
    const n = left(p, sel.c, sel.s),
      one = p.sizes.length === 1;
    $('szs').innerHTML =
      (one
        ? ''
        : `<div class="opts">${p.sizes.map((s) => `<button class="chip" data-ps="${esc(s)}" aria-pressed="${s === sel.s}" ${left(p, sel.c, s) ? '' : `disabled aria-label="${esc(s)}, sold out"`}>${esc(s)}</button>`).join('')}</div>`) +
      (n && n < 4 ? `<p class="few">Only ${n} left in this ${one ? 'colour' : 'size'}.</p>` : '');
    const out = p.sizes.every((s) => !left(p, sel.c, s));
    $('add').disabled = out;
    $('add').textContent = out ? 'Sold out in this colour' : 'Add to cart';
    sel.q = Math.max(1, Math.min(sel.q, n || 10, 10));
    $('pq').textContent = sel.q;
  };
  const product = (p) => {
    const one = p.sizes.length === 1;
    if (sel.id !== p.id || !p.cols.includes(sel.c))
      sel = {
        id: p.id,
        c: p.cols.find((c) => p.sizes.some((s) => left(p, c, s))) || p.cols[0],
        s: one ? p.sizes[0] : '',
        q: 1,
      };
    if (!one && !left(p, sel.c, sel.s)) sel.s = '';
    const w = S.wish.includes(p.id);
    $('view').innerHTML =
      `<div class="crumb"><a href="#shop">All products</a> / <a href="#${p.cat}">${esc(CAT[p.cat])}</a></div><div class="pd"><div class="pic" id="pp">${pic(p, sel.c, 1)}</div><div><h1>${esc(p.name)}</h1><div class="price">${tk(p.price)}${p.was ? `<s>${tk(p.was)}</s>` : ''}</div><p>${esc(p.text)}</p>
<div class="lab">Colour <span id="cl">${esc(sel.c)}</span></div><div class="opts">${p.cols.map((k) => `<button class="sw" data-pc="${esc(k)}" style="--c:${COL[k]}" aria-label="${esc(k)}" aria-pressed="${k === sel.c}"></button>`).join('')}</div>
<div class="lab">${p.cat === 'belts' ? 'Waist, inches' : 'Size'} ${one ? `<span>${esc(p.sizes[0])}</span>` : p.cat === 'shoes' ? '<a href="#sizing">Size guide</a>' : ''}</div><div id="szs"></div>
<div class="buy"><div class="qty"><button data-pq="-1" aria-label="One fewer">&minus;</button><b id="pq">${sel.q}</b><button data-pq="1" aria-label="One more">+</button></div><button class="btn" id="add" data-add>Add to cart</button><button class="btn alt" data-wish="${p.id}" data-t aria-pressed="${w}">${w ? 'Saved' : 'Save'}</button></div><p class="err" id="pe" role="alert"></p>
<div style="margin-top:18px"><details class="acc" open><summary>Delivery and returns</summary><div>${SHIP.map((z) => `${esc(z.name)}: ${esc(z.time)}, ${tk(z.price)}.`).join(' ')} Free from ${tk(FREE)}. Unworn items can be exchanged or returned within 7 days.</div></details><details class="acc"><summary>Looking after it</summary><div>${care}</div></details></div></div></div>
<div class="head" style="margin-top:clamp(44px,6vw,80px)"><h2>Goes well with</h2></div><div class="grid">${P.filter(
        (x) =>
          x.cat !== p.cat &&
          (x.cols.includes(sel.c) || x.tag === 'best') &&
          (p.who === 'Unisex' || x.who === 'Unisex' || x.who === p.who),
      )
        .slice(0, 4)
        .map((x) => card(x, sel.c))
        .join('')}</div>`;
    picks(p);
  };
  const line = (i, n, ctl) => {
    const p = by(i.id);
    return `<div class="li"><div class="pic">${pic(p, i.c)}</div><b><a href="#p-${p.id}">${esc(p.name)}</a><small>${esc(i.c)}, ${esc(i.s)}${ctl ? '' : `, quantity ${i.q}`}${left(p, i.c, i.s) < i.q ? `<br><span class="err">${left(p, i.c, i.s) ? `Only ${left(p, i.c, i.s)} left` : 'Sold out'}</span>` : ''}</small></b><span class="price">${tk(p.price * i.q)}</span>${ctl ? `<div class="ctl"><div class="qty"><button data-cq="${n},-1" aria-label="One fewer ${esc(p.name)}">&minus;</button><b>${i.q}</b><button data-cq="${n},1" aria-label="One more ${esc(p.name)}">+</button></div><button class="link" data-rm="${n}">Remove</button></div>` : ''}</div>`;
  };
  const cart = () => {
    const t = tot(),
      need = FREE - (t.sub - t.off);
    $('ci').innerHTML = S.cart.length
      ? S.cart.map((i, n) => line(i, n, 1)).join('')
      : `<div class="empty" style="margin:24px 0"><h2>Your cart is empty</h2><p>Shoes are a good place to start.</p><a class="btn" href="#shoes">Shop shoes</a></div>`;
    $('cs').innerHTML = S.cart.length
      ? `<p style="padding-top:12px;font-weight:600">${need > 0 ? `Add ${tk(need)} more for free delivery.` : 'You have free delivery.'}</p>${sum(t, zone().name)}<a class="btn" href="#checkout">Go to checkout</a>`
      : '';
  };
  const side = () => {
    $('side').innerHTML =
      `<h2>Your order</h2>${S.cart.map((i, n) => line(i, n)).join('')}<form class="promo" id="pf"><input id="code" placeholder="Discount code" aria-label="Discount code" value="${esc(S.code)}"><button class="btn alt">Apply</button></form><p id="cm" role="status" style="font-size:15px;font-weight:600"></p>${sum(tot(), zone().name)}`;
  };
  const fld = (id, lab, ex = '', cls = '') =>
    `<label class="f ${cls}"><span>${lab}</span><input id="${id}" name="${id}" value="${esc(draft[id] || '')}" ${ex}><i class="err" id="e-${id}" style="font-style:normal"></i></label>`;
  const checkout = () => {
    if (!S.cart.length) {
      $('view').innerHTML =
        `<div class="empty"><h1>Your cart is empty</h1><p>Add something to it, then come back to check out.</p><a class="btn" href="#shop">Shop all products</a></div>`;
      return;
    }
    const r = (n, v, on, b, t, e = '') =>
      `<label class="pick"><input type="radio" name="${n}" value="${v}" ${on ? 'checked' : ''}><span><b>${b}</b>${t}</span>${e ? `<em>${e}</em>` : ''}</label>`;
    $('view').innerHTML =
      `<h1>Checkout</h1><div class="co"><form id="cf" novalidate><h2>Contact</h2><div class="fs">${fld('name', 'Full name', 'autocomplete="name"')}${fld('phone', 'Mobile number', 'type="tel" inputmode="tel" autocomplete="tel" placeholder="01XXXXXXXXX"')}${fld('email', 'Email (optional)', 'type="email" autocomplete="email"', 'wide')}</div>
<h2>Delivery</h2>${SHIP.map((z) => r('area', z.id, z.id === S.area, esc(z.name), esc(z.time), tk(z.price))).join('')}<div class="fs" style="margin-top:16px">${fld('addr', 'Street address', 'autocomplete="street-address" placeholder="House, road, area"', 'wide')}${fld('city', 'City or district', 'autocomplete="address-level2"')}${fld('note', 'Delivery note (optional)', 'maxlength="200"')}</div>
<h2>Payment</h2><div class="pick" style="cursor:default"><span><b>Cash on delivery</b>Pay the rider when your parcel arrives.</span></div>
<p id="stop" class="stop err" role="alert"></p><button class="btn" id="place" style="width:100%;margin-top:14px">Place order</button></form><aside id="side"></aside></div>`;
    side();
  };
  const STEPS = [
    ['placed', 'Order placed'],
    ['packed', 'Packed'],
    ['courier', 'With courier'],
    ['delivered', 'Delivered'],
  ];
  const oline = (i) => {
    const p = by(i.id);
    return `<div class="li"><div class="pic">${p ? pic(p, p.cols.includes(i.c) ? i.c : p.cols[0]) : ''}</div><b>${esc(i.name)}<small>${esc(i.c)}, ${esc(i.s)}, quantity ${i.q}</small></b><span class="price">${tk(i.price * i.q)}</span></div>`;
  };
  const order = (o) =>
    `${o.status === 'cancelled' ? '<div class="empty" style="margin:26px 0"><h2>This order was cancelled</h2></div>' : `<ol class="steps">${STEPS.map((x, n) => `<li class="${n <= STEPS.findIndex((y) => y[0] === o.status) ? 'on' : ''}">${x[1]}</li>`).join('')}</ol>`}<div class="co" style="margin-top:0"><div>${o.items.map(oline).join('')}</div><aside><h2>${esc(o.no)}</h2><p>${esc(o.when)}<br>${esc(o.name)}, ${esc(o.phone)}<br>${esc(o.addr)}, ${esc(o.city)}<br>Cash on delivery</p>${sum(o.t, o.zone)}</aside></div>`;
  const orders = async () => {
    $('view').innerHTML =
      `<h1>Track an order</h1><p style="margin-top:12px">Enter the order number from your confirmation and the mobile number you used.</p><form id="tf" class="fs" style="max-width:640px;margin:22px 0;align-items:end">${fld('tno', 'Order number', 'placeholder="PH-12345678"')}${fld('tph', 'Mobile number', 'type="tel"')}<button class="btn wide">Find order</button></form><div id="to" role="status"></div>`;
    if (S.last)
      try {
        const o = await api('track', S.last);
        if ($('to') && !$('to').innerHTML)
          $('to').innerHTML = `<h2 style="margin-top:36px">Your latest order</h2>${order(o)}`;
      } catch {}
  };
  const PAGES = {
    delivery: () =>
      `<h1>Delivery and returns</h1><div class="cols"><section><h2>Delivery</h2><table><tbody>${SHIP.map((z) => `<tr><th>${esc(z.name)}</th><td>${esc(z.time)}</td><td>${tk(z.price)}</td></tr>`).join('')}<tr><th>Orders from ${tk(FREE)}</th><td>Anywhere</td><td>Free</td></tr></tbody></table></section><section><h2>Exchanges and returns</h2><p>You have 7 days from delivery. Items must be unworn, with the box and tags.</p><p>The first size exchange is free. For a refund, return delivery is at your cost unless the item is faulty.</p></section><section><h2>Faults</h2><p>If stitching, a sole or a buckle fails in normal use within 6 months, we repair or replace it.</p></section></div>`,
    sizing: () =>
      `<h1>Size guide</h1><div class="cols"><section><h2>Shoes</h2>${sz}</section><section><h2>Measure your foot</h2><p>Stand on a sheet of paper with your heel against a wall. Mark your longest toe and measure from the wall to the mark.</p><p>Measure both feet in the evening and use the longer one. Between sizes, take the larger for boots and the smaller for loafers, which stretch.</p><h2 style="margin-top:28px">Belts</h2><p>Measure a belt you already wear, from the buckle bar to the hole you use. Choose that number in inches.</p></section><section><h2>Jackets</h2><table><thead><tr><th>Size</th><th>Chest</th></tr></thead><tbody>${[
        ['S', '36 to 38 in'],
        ['M', '38 to 40 in'],
        ['L', '40 to 42 in'],
        ['XL', '42 to 44 in'],
        ['XXL', '44 to 46 in'],
      ]
        .map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`)
        .join('')}</tbody></table></section></div>`,
    care: () =>
      `<h1>Leather care</h1><div class="cols"><section><h2>After each wear</h2><p>Brush or wipe off dust. Put cedar trees or crumpled paper in shoes so they keep their shape.</p><p>Leave a day between wears so sweat can dry out.</p></section><section><h2>When it gets wet</h2><p>Blot with a cloth. Dry at room temperature, away from sun and heaters, then condition.</p></section><section><h2>In the monsoon</h2><p>Mould grows on damp, dark, still leather. Store bags and jackets in cloth, not plastic, with silica gel, and air them weekly.</p></section><section><h2>Every two to three months</h2><p>Work in a small amount of leather conditioner with a soft cloth. Test a hidden spot first, because it can darken light colours.</p></section></div>`,
  };
  const saved = () => {
    const w = S.wish.map(by);
    $('view').innerHTML =
      `<h1 style="margin-bottom:26px">Saved items</h1>${w.length ? `<div class="grid">${w.map((p) => card(p)).join('')}</div>` : `<div class="empty"><h2>Nothing saved yet</h2><p>Tap the heart on any product to keep it here.</p><a class="btn" href="#shop">Shop all products</a></div>`}`;
  };

  const go = (keep) => {
    const h = location.hash.slice(1) || 'home',
      p = h.startsWith('p-') && by(h.slice(2));
    if ((CAT[h] || h === 'shop') && h !== route && !keep) F = { ...F0(), q: h === 'shop' ? F.q : '' };
    if (h !== 'shop') F.q = '';
    route = h;
    const known = p || CAT[h] || PAGES[h] || ['shop', 'saved', 'checkout', 'orders', 'thanks'].includes(h),
      home = !known;
    $('hm').hidden = !home;
    $('view').hidden = home;
    if (p) product(p);
    else if (h === 'shop' || CAT[h]) shop();
    else if (h === 'saved') saved();
    else if (h === 'checkout') checkout();
    else if (h === 'orders') orders();
    else if (PAGES[h]) $('view').innerHTML = PAGES[h]();
    else if (h === 'thanks' && done)
      $('view').innerHTML =
        `<h1>Order placed</h1><p style="margin-top:12px">Your order number is <b>${esc(done.no)}</b>. Keep it, because you need it to track the parcel. Have ${tk(done.t.all)} in cash ready for the rider.</p>${order(done)}<a class="btn" style="margin-top:28px" href="#shop">Keep shopping</a>`;
    else if (!home) orders();
    document
      .querySelectorAll('#nav a')
      .forEach((a) =>
        a.getAttribute('href') === '#' + (p ? p.cat : h)
          ? a.setAttribute('aria-current', 'page')
          : a.removeAttribute('aria-current'),
      );
    if ($('cart').open) $('cart').close();
    if (!keep) scrollTo(0, 0);
  };

  /* ============ 4. EVENTS ============ */
  addEventListener('hashchange', () => go());
  $('sb').onclick = () => {
    const f = $('sf');
    f.hidden = !f.hidden;
    $('sb').setAttribute('aria-expanded', !f.hidden);
    if (!f.hidden) $('q').focus();
  };
  $('cb').onclick = () => {
    cart();
    $('cart').showModal();
  };
  $('cx').onclick = () => $('cart').close();
  $('copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText(PROMO.code);
      toast('Code copied');
    } catch {
      toast(`Type ${PROMO.code} at checkout`);
    }
  };
  document.addEventListener('click', (e) => {
    if (e.target === $('cart')) return $('cart').close();
    const b = e.target.closest('button,a');
    if (!b) return;
    const D = b.dataset;
    if (b.tagName === 'A' && b.getAttribute('href') === location.hash) {
      $('cart').open && $('cart').close();
      if (b.hash === '#shop' && F.q) {
        F = F0();
        shop();
      }
      return;
    }
    if (D.wish) {
      const on = !S.wish.includes(D.wish);
      S.wish = on ? [...S.wish, D.wish] : S.wish.filter((x) => x !== D.wish);
      save();
      toast(on ? 'Saved' : 'Removed from saved items');
      if (route === 'saved') saved();
      else
        document.querySelectorAll(`[data-wish="${D.wish}"]`).forEach((x) => {
          x.setAttribute('aria-pressed', on);
          if ('t' in x.dataset) x.textContent = on ? 'Saved' : 'Save';
        });
    } else if ('who' in D) {
      F.who = D.who;
      results();
    } else if (D.col) {
      F.col = F.col === D.col ? '' : D.col;
      results();
    } else if ('clear' in D) {
      F = { ...F0(), sort: F.sort };
      shop();
    } else if (D.pc) {
      sel.c = D.pc;
      $('pp').innerHTML = pic(by(sel.id), sel.c, 1);
      $('cl').textContent = sel.c;
      document.querySelectorAll('[data-pc]').forEach((x) => x.setAttribute('aria-pressed', x === b));
      const p = by(sel.id);
      if (p.sizes.length > 1 && !left(p, sel.c, sel.s)) sel.s = '';
      picks(p);
    } else if (D.ps) {
      sel.s = D.ps;
      $('pe').textContent = '';
      picks(by(sel.id));
      [...document.querySelectorAll('[data-ps]')].find((x) => x.dataset.ps === sel.s)?.focus();
    } else if (D.pq) {
      sel.q = Math.min(10, left(by(sel.id), sel.c, sel.s) || 10, Math.max(1, sel.q + +D.pq));
      $('pq').textContent = sel.q;
    } else if ('add' in D) {
      if (!sel.s) {
        $('pe').textContent = 'Choose a size first.';
        return;
      }
      const x = S.cart.find((i) => i.id === sel.id && i.c === sel.c && i.s === sel.s);
      x
        ? (x.q = Math.min(10, left(by(sel.id), sel.c, sel.s), x.q + sel.q))
        : S.cart.push({ id: sel.id, c: sel.c, s: sel.s, q: sel.q });
      save();
      cart();
      $('cart').showModal();
    } else if (D.cq) {
      const [n, k] = D.cq.split(',').map(Number);
      const i = S.cart[n],
        m = Math.min(10, left(by(i.id), i.c, i.s));
      i.q = k < 0 ? Math.min(i.q - 1, Math.max(m, i.q > m ? m : 0)) : Math.min(Math.max(m, 1), i.q + 1);
      if (S.cart[n].q < 1) S.cart.splice(n, 1);
      save();
      cart();
      if (route === 'checkout') checkout();
    } else if (D.rm) {
      S.cart.splice(+D.rm, 1);
      save();
      cart();
      if (route === 'checkout') checkout();
    }
  });
  document.addEventListener('input', (e) => {
    const t = e.target;
    if (t.id === 'max') {
      F.max = +t.value;
      results();
    } else if (t.id === 'sort') {
      F.sort = t.value;
      results();
    } else if (t.name === 'area') {
      S.area = +t.value;
      save();
      side();
    } else if (t.closest('#cf,#tf') && t.name) {
      draft[t.name] = t.value;
      const x = $('e-' + t.name);
      if (x) {
        x.textContent = '';
        t.removeAttribute('aria-invalid');
      }
    }
  });
  document.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = e.target.id;
    if (id === 'sf') {
      const q = $('q').value.trim();
      F = { ...F0(), q };
      $('sf').hidden = true;
      $('sb').setAttribute('aria-expanded', false);
      if (location.hash === '#shop') (go(1), scrollTo(0, 0));
      else location.hash = 'shop';
    }
    if (id === 'pf') {
      const v = $('code').value.trim();
      let m = '';
      S.code = '';
      S.pct = 0;
      if (v)
        try {
          const d = await api('code', { code: v });
          S.code = d.code;
          S.pct = d.percent;
          m = `${d.code} applied: ${d.percent}% off.`;
        } catch (x) {
          m = x.error;
        }
      save();
      if ($('side')) {
        side();
        if (!S.code) $('code').value = v;
        $('cm').textContent = m;
      }
    }
    if (id === 'cf') {
      const v = (i) => $(i).value.trim(),
        btn = $('place');
      if (btn.disabled) return;
      btn.disabled = true;
      btn.textContent = 'Placing order';
      $('stop').textContent = '';
      try {
        done = await api('orders', {
          name: v('name'),
          phone: v('phone'),
          email: v('email'),
          addr: v('addr'),
          city: v('city'),
          note: v('note'),
          area: S.area,
          code: S.code,
          total: tot().all,
          items: S.cart.map(({ id, c, s, q }) => ({ id, c, s, q })),
        });
        S.last = { number: done.no, phone: done.phone };
        S.cart = [];
        S.code = '';
        S.pct = 0;
        draft = {};
        save();
        await fresh();
        location.hash = 'thanks';
      } catch (x) {
        if (x.refresh) {
          await fresh();
          if (S.code)
            try {
              S.pct = (await api('code', { code: S.code })).percent;
            } catch {}
          save();
          if (route === 'checkout') checkout();
        }
        if (!$('place')) return;
        $('place').disabled = false;
        $('place').textContent = 'Place order';
        $('stop').textContent = x.error;
        let first;
        for (const k of ['name', 'phone', 'email', 'addr', 'city', 'note']) {
          const m = x.fields?.[k] || '';
          $('e-' + k).textContent = m;
          m ? $(k).setAttribute('aria-invalid', true) : $(k).removeAttribute('aria-invalid');
          if (m && !first) first = k;
        }
        first ? $(first).focus() : $('stop').scrollIntoView({ block: 'center' });
      }
    }
    if (id === 'tf') {
      try {
        $('to').innerHTML = order(await api('track', { number: $('tno').value, phone: $('tph').value }));
      } catch (x) {
        $('to').innerHTML = `<div class="empty"><h2>No order to show</h2><p>${esc(x.error)}</p></div>`;
      }
    }
  });

  /* ============ 5. START ============ */
  const put = (a, k, x, y, s) =>
    `<svg x="${x}" y="${y}" width="${s}" height="${s}" viewBox="0 0 400 400" style="${pal(k)}">${art(a)}</svg>`;
  $('scene').innerHTML =
    `<circle cx="430" cy="250" r="235" fill="#f6bb3f"/><path d="M0 452H760V560H0Z" fill="#5a0f1c"/><path d="M0 452H760V462H0Z" fill="#7d2433"/>${put('tote', 'Oxblood', 392, 54, 460)}<g><path d="M70 330H420V466H70Z" fill="#fff"/><path d="M350 330H420V466H350Z" fill="#ecd5d1"/><path d="M60 318H430V352H60Z" fill="#fbf3f1"/><path d="M356 318H430V352H356Z" fill="#dfc3be"/><path d="M60 352H430V358H60Z" fill="#5a0f1c" opacity=".18"/><path d="M100 408h70" stroke="#5a0f1c" stroke-width="4" stroke-dasharray="11 7"/><text x="100" y="398" font-family="Hepta Slab,serif" font-weight="700" font-size="26" fill="#5a0f1c">Phor</text></g>${put('loafer', 'Tan', 26, -7, 424)}${put('beltw', 'Black', 290, 304, 250)}${put('bifold', 'Navy', 560, 350, 190)}`;
  $('nav').innerHTML =
    `<a href="#shop">All</a>` +
    Object.entries(CAT)
      .map(([k, v]) => `<a href="#${k}">${esc(v)}</a>`)
      .join('');
  $('fc').innerHTML += Object.entries(CAT)
    .map(([k, v]) => `<a href="#${k}">${esc(v)}</a>`)
    .join('');
  const HERO = {
    shoes: 'cap-toe-oxford',
    belts: 'jeans-belt',
    bags: 'half-moon-crossbody',
    wallets: 'bifold-wallet',
    jackets: 'racer-jacket',
    accessories: 'watch-strap',
  };
  $('cats').innerHTML = Object.keys(CAT)
    .map((k) => {
      const p = by(HERO[k]) || P.find((p) => p.cat === k),
        q = p.cols.find((c) => !['Black', 'Chocolate', 'Oxblood'].includes(c)) || p.cols[0];
      return `<a href="#${k}">${p.photo ? pic(p, q) : `<svg viewBox="0 0 400 400" style="${pal(q)}" aria-hidden="true">${art(p.art)}</svg>`}${esc(CAT[k])}</a>`;
    })
    .join('');
  if (PROMO) {
    $('promo').hidden = false;
    $('ph').textContent = `Get ${PROMO.percent}% off your order`;
    $('pt').textContent = `Use code ${PROMO.code} at checkout.`;
  }
  $('best').innerHTML = P.filter((p) => p.tag === 'best')
    .map((p) => card(p))
    .slice(0, 8)
    .join('');
  $('fresh').innerHTML = P.filter((p) => p.tag === 'new')
    .slice(-4)
    .map((p) => card(p))
    .join('');
  count();
  go(1);
}
