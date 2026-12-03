<script setup>
import { Deck, OrthographicView } from '@deck.gl/core'
import { ScatterplotLayer, TextLayer } from '@deck.gl/layers'
import { computed, inject, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import FilterChips from '../components/FilterChips.vue'
import FilterPanel from '../components/FilterPanel.vue'
import { DATE, fetchJson, formatDate, formatNumber, humanize } from '../api.js'
import { scheme } from '../charts.js'
import { useFetch } from '../composables/useFetch.js'
import { useQueryState } from '../composables/useQueryState.js'

const { filters: facets, hasAi } = inject('facets')

const DEFAULT_CLUSTERS = 32
const RADIUS_PX = 1.5
const FONT = "'IBM Plex Sans', system-ui, sans-serif"

const state = useQueryState({
	kw: 'one', from: 'one', to: 'one', ai: 'one', min_confidence: 'one', is_public: 'one',
	clusters: 'one', cluster: 'one', wave: 'list', category: 'list', org_type: 'list',
})
const { filters, set, setSoon, toggle, clear } = state

// The number of clusters and the picked cluster change the drawing, not which
// releases match, so they are kept out of the request.
const request = computed(() => {
	const { clusters: _clusters, cluster: _cluster, ...rest } = filters.value
	return JSON.stringify(rest)
})
const { data: snapshot, error: snapshotError } = useFetch('/api/needmap')
const { data: match, loading, error, reload } = useFetch('/api/needmap/match', () => JSON.parse(request.value))

function decode(b64, Type) {
	const s = atob(b64)
	const bytes = new Uint8Array(s.length)
	for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i)
	return new Type(bytes.buffer)
}

const points = computed(() => {
	const d = snapshot.value
	if (!d) return null
	return {
		n: d.n, xy: decode(d.xy, Float32Array), row: decode(d.row, Uint32Array), k: decode(d.k, Uint8Array),
		levels: d.levels.map((l) => ({ k: l.k, clusters: l.clusters, of: decode(l.of, Uint16Array) })),
	}
})
const levelIndex = computed(() => {
	const levels = points.value?.levels || []
	const chosen = levels.findIndex((l) => String(l.k) === filters.value.clusters)
	return chosen >= 0 ? chosen : Math.max(0, levels.findIndex((l) => l.k === DEFAULT_CLUSTERS))
})
const level = computed(() => points.value?.levels[levelIndex.value])
const picked = computed(() => (filters.value.cluster === null ? -1 : Number(filters.value.cluster)))
// Bit `row % 8` of byte `row // 8` is set for each matching release.
const mask = computed(() => (match.value ? decode(match.value.mask, Uint8Array) : null))

const colors = computed(() => {
	scheme.value  // re-read the tokens on a light/dark switch
	const style = getComputedStyle(document.documentElement)
	const rgb = (name) => style.getPropertyValue(name).trim().match(/[0-9a-f]{2}/gi).map((h) => parseInt(h, 16))
	return {
		cluster: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => rgb(`--cluster-${i}`)),
		off: rgb('--point-off'), ink: rgb('--ink'), surface: rgb('--surface'), accent: rgb('--accent'),
	}
})

const showColors = ref(true)

// Per need statement: on (its release matches, and it is in the picked cluster
// if one is picked) or greyed. Greyed points are drawn first, under the rest.
const drawn = computed(() => {
	const p = points.value
	const lv = level.value
	if (!p || !lv) return null
	const m = mask.value
	const pick = picked.value
	const c = colors.value
	const on = new Uint8Array(p.n)
	const tally = lv.clusters.map(() => [0, 0])
	let nOn = 0
	for (let i = 0; i < p.n; i++) {
		const r = p.row[i]
		const matched = !m || (m[r >> 3] >> (r & 7)) & 1
		tally[lv.of[i]][1]++
		if (matched) tally[lv.of[i]][0]++
		on[i] = matched && (pick < 0 || lv.of[i] === pick) ? 1 : 0
		nOn += on[i]
	}
	const index = new Uint32Array(p.n)
	const pos = new Float32Array(2 * p.n)
	const col = new Uint8Array(4 * p.n)
	let j = 0
	for (const pass of [0, 1]) {
		for (let i = 0; i < p.n; i++) {
			if (on[i] !== pass) continue
			index[j] = i
			pos[2 * j] = p.xy[2 * i]
			pos[2 * j + 1] = p.xy[2 * i + 1]
			const rgb = !pass ? c.off : showColors.value ? c.cluster[lv.clusters[lv.of[i]][4]] : c.accent
			col[4 * j] = rgb[0]
			col[4 * j + 1] = rgb[1]
			col[4 * j + 2] = rgb[2]
			col[4 * j + 3] = pass ? 210 : 110
			j++
		}
	}
	return {
		index, tally, nOn,
		data: { length: p.n, attributes: { getPosition: { value: pos, size: 2 }, getFillColor: { value: col, size: 4 } } },
	}
})

const clusterRows = computed(() => {
	const lv = level.value
	const d = drawn.value
	if (!lv || !d) return []
	return lv.clusters
		.map(([name, , , , color], j) => ({ j, name, color, matching: d.tally[j][0], all: d.tally[j][1] }))
		.sort((a, b) => b.matching - a.matching)
})

const container = ref(null)
const showLabels = ref(true)
const hover = shallowRef(null)
const cards = new Map()
const card = shallowRef(null)
let deck = null
let viewState = null
let frame = 0
const measure = document.createElement('canvas').getContext('2d')

// Placed largest cluster first; a name that would overlap one already placed
// waits for more zoom.
function labelData() {
	const lv = level.value
	if (!showLabels.value || !viewState || !lv) return []
	const size = lv.k <= 16 ? 14 : 12
	measure.font = `600 ${size}px ${FONT}`
	const px = 2 ** viewState.zoom
	const w = container.value.clientWidth
	const h = container.value.clientHeight
	const boxes = []
	const out = []
	for (const [name, x, y] of lv.clusters) {
		// Long names break into two lines of similar length.
		let text = name
		let best = Infinity
		const words = name.split(' ')
		if (name.length > 22) {
			for (let j = 1; j < words.length; j++) {
				const a = words.slice(0, j).join(' ')
				const b = words.slice(j).join(' ')
				if (Math.abs(a.length - b.length) < best) {
					best = Math.abs(a.length - b.length)
					text = `${a}\n${b}`
				}
			}
		}
		const lines = text.split('\n')
		const bw = Math.max(...lines.map((t) => measure.measureText(t).width)) + 10
		const bh = lines.length * size * 1.2 + 6
		const sx = (x - viewState.target[0]) * px + w / 2
		const sy = (y - viewState.target[1]) * px + h / 2
		const box = [sx - bw / 2, sy - bh / 2, sx + bw / 2, sy + bh / 2]
		if (box[2] < 0 || box[0] > w || box[3] < 0 || box[1] > h) continue
		if (boxes.some((o) => box[0] < o[2] && o[0] < box[2] && box[1] < o[3] && o[1] < box[3])) continue
		boxes.push(box)
		out.push({ text, position: [x, y], size })
	}
	return out
}

async function loadCard(row) {
	if (!cards.has(row)) {
		cards.set(row, null)
		try {
			cards.set(row, await fetchJson(`/api/needmap/releases/${row}`))
		} catch {
			cards.set(row, { missing: true })
		}
	}
	if (hover.value && points.value.row[hover.value.i] === row) card.value = cards.get(row)
}

function draw() {
	if (!deck || !drawn.value) return
	const c = colors.value
	const labels = labelData()
	deck.setProps({ layers: [
		new ScatterplotLayer({
			id: 'needs', data: drawn.value.data, radiusUnits: 'pixels', getRadius: RADIUS_PX,
			pickable: true, autoHighlight: true, highlightColor: [...c.ink, 255],
			onHover: ({ index, x, y }) => {
				if (index < 0) {
					hover.value = null
					return
				}
				const i = drawn.value.index[index]
				hover.value = { i, x, y }
				card.value = cards.get(points.value.row[i]) || null
				loadCard(points.value.row[i])
			},
			onClick: ({ index }) => {
				const release = index >= 0 && cards.get(points.value.row[drawn.value.index[index]])
				if (release?.url) window.open(release.url, '_blank', 'noopener')
			},
		}),
		labels.length && new TextLayer({
			id: 'labels', data: labels, getPosition: (l) => l.position, getText: (l) => l.text,
			getSize: labels[0].size, fontFamily: FONT, fontWeight: 600, characterSet: 'auto', lineHeight: 1.2,
			getColor: [...c.ink, 255], background: true, getBackgroundColor: [...c.surface, 215], backgroundPadding: [4, 2],
		}),
	] })
}

function fit() {
	const { xy } = points.value
	let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity
	for (let i = 0; i < xy.length; i += 2) {
		x0 = Math.min(x0, xy[i]); x1 = Math.max(x1, xy[i])
		y0 = Math.min(y0, xy[i + 1]); y1 = Math.max(y1, xy[i + 1])
	}
	const scale = 0.94 * Math.min(container.value.clientWidth / (x1 - x0), container.value.clientHeight / (y1 - y0))
	viewState = { target: [(x0 + x1) / 2, (y0 + y1) / 2, 0], zoom: Math.log2(scale), minZoom: -10, maxZoom: 20 }
	deck.setProps({ initialViewState: viewState })
}

onMounted(() => {
	deck = new Deck({
		parent: container.value,
		width: '100%',
		height: '100%',
		views: new OrthographicView(),
		controller: true,
		getCursor: ({ isHovering, isDragging }) => (isHovering ? 'pointer' : isDragging ? 'grabbing' : 'grab'),
		onViewStateChange: ({ viewState: next }) => {
			viewState = next
			cancelAnimationFrame(frame)
			frame = requestAnimationFrame(draw)
		},
	})
	if (points.value) fit()
	draw()
})
onUnmounted(() => {
	cancelAnimationFrame(frame)
	deck?.finalize()
})
watch(points, (p) => {
	if (!p || !deck) return
	fit()
	draw()
})
watch([drawn, showLabels], draw)

const hovered = computed(() => {
	if (!hover.value || !points.value) return null
	const { i, x, y } = hover.value
	const lv = level.value
	const w = container.value?.clientWidth || 0
	const h = container.value?.clientHeight || 0
	return {
		cluster: lv.clusters[lv.of[i]][0],
		k: points.value.k[i],
		// Keep the card inside the map: it flips to the other side of the cursor near an edge.
		style: {
			left: `${x}px`, top: `${y}px`,
			transform: `translate(${x > w - 380 ? 'calc(-100% - 12px)' : '12px'}, ${y > h - 280 ? 'calc(-100% - 12px)' : '12px'})`,
		},
	}
})

const fields = computed(() => {
	const values = facets.value || {}
	return [
		{
			kind: 'text', key: 'kw', label: 'Keywords', placeholder: 'drone, lidar, solid-state battery',
			hint: 'Separate keywords with commas',
		},
		...(values.waves?.length ? [{
			kind: 'multi', key: 'wave', label: 'Technology',
			options: values.waves.map((w) => ({ value: w.key, label: w.label })),
		}] : []),
		{
			kind: 'daterange', key: 'dates', label: 'Published',
			min: (values.published_from || '').slice(0, 10),
			max: (values.published_to || '').slice(0, 10),
		},
		{
			kind: 'multi', key: 'category', label: 'PRN category',
			options: (values.categories || []).map((c) => ({ value: c, label: humanize(c) })),
		},
		...(hasAi.value ? [{ kind: 'bool', key: 'ai', label: 'Only releases shipping generative AI' }] : []),
		{ kind: 'slider', key: 'min_confidence', label: 'Minimum launch confidence' },
		{
			kind: 'multi', key: 'org_type', label: 'Sender type',
			options: (values.org_types || []).map((o) => ({ value: o, label: humanize(o) })),
		},
		{
			kind: 'choice', key: 'is_public', label: 'Sender is publicly listed',
			options: [
				{ value: null, label: 'Any' },
				{ value: 'true', label: 'Public' },
				{ value: 'false', label: 'Private' },
				{ value: 'unknown', label: 'Unknown' },
			],
		},
	]
})

const PUBLIC_LABELS = { true: 'Public', false: 'Private', unknown: 'Unknown' }

const chips = computed(() => {
	const active = filters.value
	const waveLabel = Object.fromEntries((facets.value?.waves || []).map((w) => [w.key, w.label]))
	const out = []
	if (active.kw) out.push({ id: 'kw', label: 'Keywords', value: active.kw, patch: { kw: null } })
	for (const key of active.wave) {
		out.push({ id: `wave:${key}`, label: 'Technology', value: waveLabel[key] || key, patch: { wave: active.wave.filter((w) => w !== key) } })
	}
	if (active.from) out.push({ id: 'from', label: 'From', value: active.from, patch: { from: null } })
	if (active.to) out.push({ id: 'to', label: 'To', value: active.to, patch: { to: null } })
	for (const slug of active.category) {
		out.push({ id: `category:${slug}`, label: 'Category', value: humanize(slug), patch: { category: active.category.filter((c) => c !== slug) } })
	}
	for (const type of active.org_type) {
		out.push({ id: `org:${type}`, label: 'Sender', value: humanize(type), patch: { org_type: active.org_type.filter((o) => o !== type) } })
	}
	if (active.ai) out.push({ id: 'ai', label: 'AI', value: 'Generative AI', patch: { ai: null } })
	if (active.min_confidence) {
		out.push({ id: 'conf', label: 'Confidence', value: `≥ ${Math.round(Number(active.min_confidence) * 100)}%`, patch: { min_confidence: null } })
	}
	if (active.is_public) {
		out.push({ id: 'pub', label: 'Listed', value: PUBLIC_LABELS[active.is_public], patch: { is_public: null } })
	}
	if (picked.value >= 0 && level.value?.clusters[picked.value]) {
		out.push({ id: 'cluster', label: 'Cluster', value: level.value.clusters[picked.value][0], patch: { cluster: null } })
	}
	return out
})
</script>

<template>
	<div class="layout">
		<FilterPanel :fields="fields" :values="filters"
			@update="set" @update-soon="setSoon" @toggle="toggle" />

		<section class="results">
			<div class="toolbar">
				<FilterChips class="toolbar__chips" :chips="chips" :total="match?.n_releases ?? null"
					noun="release" plural="releases" :loading="loading"
					@remove="set($event.patch)" @clear="clear" />
				<div v-if="points" class="toolbar__controls small">
					<label for="clusters">{{ level.k }} clusters</label>
					<input id="clusters" type="range" min="0" :max="points.levels.length - 1" step="1"
						:value="levelIndex"
						@input="set({ clusters: String(points.levels[$event.target.value].k), cluster: null })" />
					<label class="check"><input v-model="showLabels" type="checkbox" /> Names</label>
					<label class="check"><input v-model="showColors" type="checkbox" /> Colors</label>
					<a class="button" href="/api/needmap/clusters.csv">Download cluster hierarchy</a>
				</div>
			</div>

			<div v-if="snapshotError || error" class="panel notice" role="alert">
				<p>Could not load the need map: {{ snapshotError || error }}</p>
				<button v-if="error" class="button" type="button" @click="reload">Retry</button>
			</div>

			<div class="map panel" :class="{ 'map--stale': loading || !points }">
				<div ref="container" class="map__canvas" />

				<div v-if="hovered" class="map__tip small" :style="hovered.style">
					<template v-if="card && !card.missing">
						<strong>{{ card.title }}</strong>
						<span class="muted">{{ formatDate(card.published_at, DATE) }} · {{ card.company_name }}</span>
						<span><span class="muted">Product</span> {{ card.need.product }}</span>
						<span><span class="muted">Users</span> {{ card.need.users }}</span>
						<span><span class="muted">What it is</span> {{ card.need.what_it_is }}</span>
						<span><span class="muted">Cluster</span> {{ hovered.cluster }}</span>
						<ul>
							<li v-for="(need, k) in card.need.needs" :key="k" :class="{ hl: k === hovered.k }">{{ need }}</li>
						</ul>
						<span class="muted">Click to open the release</span>
					</template>
					<template v-else-if="card?.missing">
						<span><span class="muted">Cluster</span> {{ hovered.cluster }}</span>
						<span class="muted">This release is not among the explorer's product releases.</span>
					</template>
					<span v-else class="muted">Loading…</span>
				</div>
			</div>

			<p v-if="drawn && snapshot" class="small muted note">
				Each point is one need statement of one release; identical statements share a position.
				{{ formatNumber(drawn.nOn) }} of {{ formatNumber(points.n) }} shown in colour.
				Snapshot of {{ formatNumber(snapshot.source.n_releases) }} releases: needs extracted with prompt
				<code>{{ snapshot.source.prompt }}</code>, embedded with <code>{{ snapshot.source.embedding }}</code>,
				imported {{ formatDate(snapshot.imported_at, DATE) }}. Releases published since are not on the map.
			</p>

			<div v-if="clusterRows.length" class="panel clusters">
				<h2 class="small">Clusters, by matching need statements</h2>
				<div class="clusters__scroll">
					<table class="small tabular">
						<thead>
							<tr>
								<th scope="col">Cluster</th>
								<th scope="col">Matching</th>
								<th scope="col">All</th>
								<th scope="col">Share</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="row in clusterRows" :key="row.j" :class="{ on: row.j === picked }">
								<td>
									<button class="linkish" type="button" :aria-pressed="row.j === picked"
										@click="set({ cluster: row.j === picked ? null : String(row.j) })">
										<i :style="{ background: `var(--cluster-${row.color + 1})` }" />{{ row.name }}
									</button>
								</td>
								<td>{{ formatNumber(row.matching) }}</td>
								<td>{{ formatNumber(row.all) }}</td>
								<td>{{ row.all ? `${(100 * row.matching / row.all).toFixed(1)}%` : '' }}</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</section>
	</div>
</template>

<style scoped>
.layout {
	display: grid;
	grid-template-columns: 280px minmax(0, 1fr);
	gap: var(--space-5);
	align-items: start;
}

.toolbar {
	display: flex;
	flex-wrap: wrap;
	gap: var(--space-3);
	align-items: flex-start;
	justify-content: space-between;
	margin-bottom: var(--space-4);
}
.toolbar__chips { flex: 1 1 320px; margin-bottom: 0; }
.toolbar__controls { display: flex; gap: var(--space-3); align-items: center; }
.toolbar__controls label:first-child { min-width: 82px; font-weight: 500; }
.toolbar__controls input[type="range"] { accent-color: var(--accent); }
.check { display: flex; gap: var(--space-1); align-items: center; cursor: pointer; }
.check input { accent-color: var(--accent); margin: 0; }

.map {
	position: relative;
	height: 640px;
	overflow: hidden;
	background: var(--surface);
}
.map__canvas { position: absolute; inset: 0; }
.map--stale .map__canvas { opacity: 0.5; transition: opacity 120ms ease-out; }

.map__tip {
	position: absolute;
	z-index: 2;
	display: flex;
	flex-direction: column;
	gap: 2px;
	width: 360px;
	max-width: calc(100% - 24px);
	padding: var(--space-2) var(--space-3);
	background: var(--surface);
	border: 1px solid var(--border-strong);
	border-radius: var(--radius);
	box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
	pointer-events: none;
}
.map__tip ul { margin: 2px 0; padding-left: var(--space-4); }
.map__tip li.hl { font-weight: 600; color: var(--ink); }

.note { margin: var(--space-3) 0 var(--space-4); }
.note code { font-size: var(--text-xs); }

.clusters { padding: var(--space-4) var(--space-5); }
.clusters h2 { margin: 0 0 var(--space-3); font-weight: 600; }
.clusters__scroll { max-height: 420px; overflow-y: auto; }
.clusters table { width: 100%; border-collapse: collapse; }
.clusters th { position: sticky; top: 0; background: var(--surface); text-align: left; font-weight: 500; color: var(--ink-muted); }
.clusters th, .clusters td { padding: var(--space-1) var(--space-2) var(--space-1) 0; border-bottom: 1px solid var(--border); }
.clusters th:not(:first-child), .clusters td:not(:first-child) { text-align: right; }
/* Names in the text face, numbers in mono. */
.clusters td:first-child { font-family: var(--font); }
.clusters tr.on td { background: var(--accent-soft); }
.clusters i {
	display: inline-block;
	flex: none;
	width: 10px;
	height: 10px;
	margin-right: var(--space-2);
	border-radius: 50%;
	vertical-align: -1px;
}

.notice { padding: var(--space-5); display: flex; flex-wrap: wrap; gap: var(--space-4); align-items: center; margin-bottom: var(--space-4); }
.notice p { margin: 0; }
.linkish {
	border: 0; background: none; padding: 0; font: inherit; text-decoration: none;
	color: var(--ink); text-align: left; cursor: pointer;
}
.linkish:hover { text-decoration: underline; }

@media (max-width: 899px) {
	.layout { grid-template-columns: minmax(0, 1fr); }
	.map { height: 460px; }
}
</style>
