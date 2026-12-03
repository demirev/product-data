// Renders the same Overview and Products screens for every option page from
// window.SAMPLE. The markup mirrors the class names of the Vue components so
// each option's stylesheet maps onto the real app; option pages differ in CSS.

const D = window.SAMPLE
const num = (v) => v.toLocaleString('en-US')
const day = (v) => new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(v))
const month = (v) => new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(v))
const human = (v) => (v || '').replace(/[-_]/g, ' ').replace(/(^|\s)\w/g, (c) => c.toUpperCase())
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])

const TABS = ['Overview', 'Products', 'Companies', 'Map', 'Needs', 'Blacklist']

function masthead(view) {
	return `
	<header class="masthead"><div class="masthead__inner">
		<div class="brand">
			<h1>Product Release Explorer</h1>
			<p class="masthead__sub small">New product and service launches, extracted from PR Newswire press releases by a classifier and joined to company records.</p>
		</div>
		<nav class="tabs" aria-label="Sections">
			${TABS.map((t, i) => `<a href="#${t.toLowerCase()}" class="${t.toLowerCase() === view ? 'router-link-active' : ''}"><span class="tabs__n">${String(i + 1).padStart(2, '0')}</span>${t}</a>`).join('')}
		</nav>
	</div></header>`
}

function tile(label, value, hint) {
	return `<div class="tile panel"><div class="tile__label">${label}</div><div class="tile__value tabular">${value}</div><div class="tile__hint small muted">${hint}</div></div>`
}

function lineChart() {
	const s = D.series, W = 1000, H = 260, max = 2500
	const x = (i) => (i / (s.length - 1)) * W
	const y = (v) => H - (v / max) * H
	const path = (key) => s.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join('')
	const grid = [0, 500, 1000, 1500, 2000, 2500].map((v) =>
		`<line class="chart__grid" x1="0" x2="${W}" y1="${y(v)}" y2="${y(v)}"/>`).join('')
	const yLabels = [0, 500, 1000, 1500, 2000, 2500].map((v) =>
		`<span style="top:${(y(v) / H) * 100}%">${num(v)}</span>`).join('')
	const xLabels = s.map((p, i) => p.month.endsWith('-01') && +p.month.slice(0, 4) % 2 === 0
		? `<span style="left:${(i / (s.length - 1)) * 100}%">${p.month.slice(0, 4)}</span>` : '').join('')
	return `
	<section class="panel chart section">
		<div class="chart__head">
			<div><h2>Releases over time</h2><p class="chart__caption small muted">Product releases by publication date.</p></div>
			<div class="segmented" role="group"><button class="is-on">Month</button><button>Quarter</button><button>Year</button></div>
		</div>
		<ul class="legend small"><li><i style="background:var(--series-1)"></i>Product releases</li><li><i style="background:var(--series-2)"></i>Shipping generative AI</li></ul>
		<div class="plot">
			<div class="plot__y">${yLabels}</div>
			<div class="plot__area">
				<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${grid}
					<path d="${path('n')}" class="chart__line" style="stroke:var(--series-1)"/>
					<path d="${path('n_ai')}" class="chart__line" style="stroke:var(--series-2)"/>
				</svg>
				<div class="plot__cross"></div>
				<div class="plot__tip small"></div>
				<div class="plot__x">${xLabels}</div>
			</div>
		</div>
		<details class="numbers small"><summary>Show the numbers</summary></details>
	</section>`
}

function bars(title, caption, items) {
	const max = Math.max(...items.map((i) => i.n))
	return `
	<section class="panel bars">
		<h2>${title}</h2><p class="chart__caption small muted">${caption}</p>
		<ul class="bars__list">${items.map((i) => `
			<li><span class="bars__label small">${i.label}</span>
				<span class="bars__track"><span class="bars__fill" style="width:${Math.max(0.4, (i.n / max) * 100)}%"></span></span>
				<span class="bars__value small tabular">${num(i.n)}</span></li>`).join('')}
		</ul>
	</section>`
}

function companies() {
	return `
	<section class="panel list">
		<h2>Most active companies</h2>
		<table><thead><tr><th>Company</th><th>Type</th><th class="num">Releases</th><th>Latest</th></tr></thead>
		<tbody>${D.top_companies.map((c) => `<tr><th scope="row"><a href="#products">${esc(c.name)}</a></th><td class="muted">${human(c.org_type)}</td><td class="num tabular">${num(c.n_product_releases)}</td><td class="muted">${day(c.last_product_release)}</td></tr>`).join('')}</tbody></table>
	</section>`
}

function overview() {
	return `
	<section class="tiles" aria-label="Dataset at a glance">
		${tile('Product releases', num(D.n_releases), 'Releases the launch classifier called relevant')}
		${tile('Companies', num(D.n_companies), 'Senders with at least one product release')}
		${tile('Covered period', `${month(D.published_from)} – ${month(D.published_to)}`, 'By publication date')}
		${tile('Shipping generative AI', `${Math.round((D.n_ai_releases / D.n_releases) * 100)}%`, `${num(D.n_ai_releases)} of ${num(D.n_releases)} releases`)}
	</section>
	${lineChart()}
	<div class="section split">
		${bars('Releases by sender type', 'Most senders are operating companies; the tail is the interesting part.', D.by_org_type.map((o) => ({ label: human(o.key) || 'Unclassified', n: o.n })))}
		${companies()}
	</div>`
}

const checks = (legend, opts, scroll) => `
	<fieldset class="group"><legend class="field-label">${legend}</legend>
		<div class="${scroll ? 'group__scroll' : ''}">${opts.map((o, i) => `<label class="check"><input type="checkbox" ${o.on ? 'checked' : ''}><span>${o.label || o}</span></label>`).join('')}</div>
	</fieldset>`

function filters() {
	return `
	<aside class="filters panel">
		<div class="filters__head"><h2>Filters</h2></div>
		<div class="filters__body">
			<div class="filters__field"><label class="field-label">Search</label><input class="input" type="search" placeholder="Headline or summary text"></div>
			<div class="filters__field"><label class="field-label">Keywords</label><input class="input" type="search" placeholder="drone, lidar, solid-state battery"><p class="hint small muted">Separate keywords with commas</p></div>
			<div class="filters__field">${checks('Technology', ['Mobile apps', 'Cloud, broad terms', { label: 'Cloud', on: true }, 'SaaS', 'Big data', 'Internet of things', '3D printing'], true)}</div>
			<div class="filters__field"><span class="field-label">Published</span><div class="row"><input class="input" type="text" value="2025-01-01"><span class="muted small">to</span><input class="input" type="text" placeholder="yyyy-mm-dd"></div></div>
			<div class="filters__field">${checks('PRN category', ['Automotive Transportation', 'Business Technology', 'Consumer Products Retail', 'Consumer Technology', 'Energy'], true)}</div>
			<div class="filters__field"><label class="check check--standalone"><input type="checkbox"><span>Only releases shipping generative AI</span></label></div>
			<div class="filters__field"><label class="field-label">Minimum launch confidence <span class="tabular">60%</span></label><input type="range" class="slider" min="0" max="0.99" step="0.01" value="0.6"></div>
		</div>
	</aside>`
}

function card(r) {
	const place = [r.dateline?.city, r.dateline?.region].filter(Boolean).join(', ')
	const conf = Math.round((r.confidence || 0) * 100)
	const need = r.need ? `
		<details class="card__needs small"><summary>Needs (${r.need.needs.length})</summary>
			<dl><dt>Product</dt><dd>${esc(r.need.product)}</dd><dt>Users</dt><dd>${esc(r.need.users)}</dd></dl>
			<ul>${r.need.needs.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></details>` : ''
	return `
	<article class="card panel">
		<time class="card__date small">${day(r.published_at)}</time>
		${place ? `<span class="card__place small">${esc(place)}</span>` : ''}
		<h3 class="card__title"><a href="${r.url}" target="_blank" rel="noopener">${esc(r.title)}</a></h3>
		<a class="card__company small" href="#products">${esc(r.company_name)}</a>
		<p class="card__summary">${esc(r.summary)}</p>
		${need}
		<div class="card__tags">
			${r.category ? `<span class="badge">${human(r.category)}</span>` : ''}
			${r.is_ai ? '<span class="badge badge--ai">Generative AI</span>' : ''}
			${(r.tickers || []).map((t) => `<span class="badge">${t.exchange}:${t.symbol}</span>`).join('')}
		</div>
		<div class="meter" title="Launch confidence ${conf}%"><span class="meter__track"><span class="meter__fill" style="width:${conf}%"></span></span><span class="meter__value tabular">${conf}%</span></div>
		<div class="card__label">
			<select class="input"><option>False positive…</option></select>
			<button class="button" type="button">Blacklist sender</button>
		</div>
	</article>`
}

function products() {
	return `
	<div class="layout">
		${filters()}
		<section class="results">
			<div class="toolbar">
				<div class="chips">
					<p class="chips__count small"><strong class="tabular">${num(D.n_releases)}</strong> product releases</p>
					<button class="chip small" type="button"><span class="chip__key">Technology</span> Cloud <span aria-hidden="true">×</span></button>
					<button class="chip small" type="button"><span class="chip__key">From</span> 1 Jan 2025 <span aria-hidden="true">×</span></button>
					<button class="linkish small" type="button">Clear all</button>
				</div>
				<div class="toolbar__controls">
					<select class="input"><option>Newest first</option></select>
					<a class="button" href="#products">Download CSV (${num(D.n_releases)} rows)</a>
				</div>
			</div>
			<div class="grid">${D.releases.map(card).join('')}</div>
			<nav class="pager small"><button class="button" disabled>Previous</button><span class="muted">Page <strong class="tabular">1</strong> of ${num(Math.ceil(D.n_releases / 24))}</span><button class="button button--primary">Next</button></nav>
		</section>
	</div>`
}

function render() {
	const view = location.hash.slice(1) === 'products' ? 'products' : 'overview'
	document.getElementById('app').innerHTML = `
		${masthead(view)}
		<main id="main">${view === 'products' ? products() : overview()}</main>
		<footer class="colophon small muted">${num(D.n_releases)} product releases from ${num(D.n_companies)} companies · read model built ${day(D.built_at)} · served run <code>${D.models.launch}</code> and <code>${D.models.ai}</code></footer>`
	const area = document.querySelector('.plot__area')
	if (area) hover(area)
}

// Crosshair and tooltip on the time series, styled by each option's tokens.
function hover(area) {
	const cross = area.querySelector('.plot__cross'), tip = area.querySelector('.plot__tip')
	area.addEventListener('mousemove', (e) => {
		const box = area.getBoundingClientRect()
		const i = Math.round(((e.clientX - box.left) / box.width) * (D.series.length - 1))
		const p = D.series[Math.max(0, Math.min(D.series.length - 1, i))]
		const left = (i / (D.series.length - 1)) * 100
		cross.style.left = tip.style.left = `${left}%`
		tip.classList.toggle('plot__tip--flip', left > 70)
		tip.innerHTML = `<strong>${month(p.month + '-01')}</strong><span><i style="background:var(--series-1)"></i>Product releases <b class="tabular">${num(p.n)}</b></span><span><i style="background:var(--series-2)"></i>Generative AI <b class="tabular">${num(p.n_ai)}</b></span>`
		area.classList.add('is-hover')
	})
	area.addEventListener('mouseleave', () => area.classList.remove('is-hover'))
}

// Preview control for the mockup itself, outside the design being shown.
const theme = new URLSearchParams(location.search).get('theme')
	|| (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
document.documentElement.dataset.theme = theme
const toggle = document.createElement('div')
toggle.className = 'mock-toggle'
toggle.innerHTML = '<a href="index.html">All options</a><button type="button">Light / dark</button>'
toggle.querySelector('button').onclick = () => {
	document.documentElement.dataset.theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'
}
document.body.append(toggle)
addEventListener('hashchange', render)
render()
