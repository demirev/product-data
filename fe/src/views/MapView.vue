<script setup>
import { Deck, MapView as WebMercatorView } from '@deck.gl/core'
import { GeoJsonLayer, PathLayer, ScatterplotLayer } from '@deck.gl/layers'
import { feature, mesh } from 'topojson-client'
import usStates from 'us-atlas/states-10m.json'
import world from 'world-atlas/countries-50m.json'
import { computed, inject, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import FilterChips from '../components/FilterChips.vue'
import FilterPanel from '../components/FilterPanel.vue'
import { formatNumber, humanize } from '../api.js'
import { scheme } from '../charts.js'
import { useFetch } from '../composables/useFetch.js'
import { useQueryState } from '../composables/useQueryState.js'

const { filters: facets, hasAi } = inject('facets')
const router = useRouter()

// Circle area is proportional to the count; the largest place gets this radius
// at the opening zoom, and circles grow at half the rate the map does.
const MAX_RADIUS_PX = 26
const MIN_RADIUS_PX = 2
const INITIAL = { longitude: -40, latitude: 30, zoom: 1.6 }
// A city's share is shrunk towards the overall share by this many releases, so
// 2 matching out of 3 does not read as twenty times the norm.
const PRIOR = 5
// The over-representation ranking only lists places with this many matches.
const RANK_MIN = 10
const RANK_ROWS = 12

const LAND = feature(world, world.objects.countries)
const BORDERS = [
	...mesh(world, world.objects.countries, (a, b) => a !== b).coordinates,
	...mesh(usStates, usStates.objects.states, (a, b) => a !== b).coordinates,
]

const state = useQueryState({
	kw: 'one', from: 'one', to: 'one', ai: 'one', min_confidence: 'one', is_public: 'one', show: 'one',
	wave: 'list', category: 'list', org_type: 'list',
})
const { filters, query, set, setSoon, toggle, clear } = state

// `show` only changes how the map is drawn, so it is kept out of the request:
// toggling it repaints without a refetch.
const request = computed(() => {
	const { show: _show, ...rest } = filters.value
	return JSON.stringify(rest)
})
const { data, loading, error, reload } = useFetch('/api/map', () => JSON.parse(request.value))

const canShare = computed(() => data.value?.base != null)
const shareMode = computed(() => filters.value.show === 'share' && canShare.value)
// Among placed releases only, since only those are on the map.
const overall = computed(() => {
	const d = data.value
	if (!canShare.value || d.base === d.base_unplaced) return null
	return (d.n - d.n_unplaced) / (d.base - d.base_unplaced)
})

const points = computed(() => {
	const share = shareMode.value
	const out = []
	for (const [id, lon, lat, label, n, base] of data.value?.places || []) {
		const e = base === null ? null : base * (overall.value ?? 0)
		// A place with no matches is drawn only when some were expected there.
		if (share ? n > 0 || e >= 1 : n > 0) {
			out.push({ id, position: [lon, lat], label, n, base, e, size: share ? base : n,
				ratio: e === null ? null : (n + PRIOR) / (e + PRIOR) })
		}
	}
	const largest = Math.max(1, ...out.map((d) => d.size))
	for (const d of out) d.r = Math.max(MIN_RADIUS_PX, MAX_RADIUS_PX * Math.sqrt(d.size / largest))
	// Small circles on top of large ones.
	return out.sort((a, b) => b.r - a.r)
})

const ranked = computed(() => {
	if (shareMode.value) {
		return points.value.filter((d) => d.n >= RANK_MIN).sort((a, b) => b.ratio - a.ratio).slice(0, RANK_ROWS)
	}
	return [...points.value].sort((a, b) => b.n - a.n).slice(0, RANK_ROWS)
})

const colors = computed(() => {
	scheme.value  // re-read the tokens on a light/dark switch
	const style = getComputedStyle(document.documentElement)
	const rgb = (name) => style.getPropertyValue(name).trim().match(/[0-9a-f]{2}/gi).map((h) => parseInt(h, 16))
	return {
		land: rgb('--map-land'), line: rgb('--map-line'), under: rgb('--map-under'),
		even: rgb('--map-even'), over: rgb('--map-over'), accent: rgb('--accent'), surface: rgb('--surface'),
	}
})

// Log scale, saturating at a quarter and at four times the overall share.
function ratioColor(ratio) {
	const c = colors.value
	const v = Math.max(-1, Math.min(1, Math.log2(ratio) / 2))
	const to = v < 0 ? c.under : c.over
	return c.even.map((x, i) => Math.round(x + (to[i] - x) * Math.abs(v)))
}

const percent = (x) => `${(100 * x).toFixed(x < 0.1 ? 1 : 0)}%`
const times = (r) => (r >= 1 ? `${r.toFixed(1)}×` : `${r.toFixed(2)}×`)

const container = ref(null)
const zoom = ref(INITIAL.zoom)
const hover = shallowRef(null)
let deck = null

function openPlace(place) {
	const { show: _show, ...rest } = query.value
	router.push({ path: '/products', query: { ...rest, place: place.id } })
}

function draw() {
	if (!deck) return
	const c = colors.value
	const share = shareMode.value
	deck.setProps({ layers: [
		new GeoJsonLayer({ id: 'land', data: LAND, stroked: false, filled: true, wrapLongitude: true, getFillColor: c.land }),
		new PathLayer({ id: 'borders', data: BORDERS, getPath: (d) => d, getColor: c.line, widthUnits: 'pixels', getWidth: 0.8 }),
		new ScatterplotLayer({
			id: 'places', data: points.value, pickable: true, stroked: true,
			radiusUnits: 'pixels', radiusScale: 2 ** ((zoom.value - INITIAL.zoom) / 2),
			getPosition: (d) => d.position, getRadius: (d) => d.r,
			getFillColor: (d) => (share ? [...ratioColor(d.ratio), 225] : [...c.accent, 165]),
			getLineColor: [...c.surface, 210], lineWidthMinPixels: 1,
			updateTriggers: { getFillColor: [share, c] },
			onHover: ({ object, x, y }) => { hover.value = object ? { place: object, x, y } : null },
			onClick: ({ object }) => object && openPlace(object),
		}),
	] })
}

onMounted(() => {
	deck = new Deck({
		parent: container.value,
		width: '100%',
		height: '100%',
		views: new WebMercatorView({ repeat: true }),
		initialViewState: { ...INITIAL, minZoom: 0, maxZoom: 12 },
		controller: true,
		onViewStateChange: ({ viewState }) => { zoom.value = viewState.zoom },
		getCursor: ({ isHovering, isDragging }) => (isHovering ? 'pointer' : isDragging ? 'grabbing' : 'grab'),
	})
	draw()
})
onUnmounted(() => deck?.finalize())
watch([points, colors, zoom, shareMode], draw)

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
	return out
})
</script>

<template>
	<div class="layout">
		<FilterPanel :fields="fields" :values="filters"
			@update="set" @update-soon="setSoon" @toggle="toggle" />

		<section class="results">
			<div class="toolbar">
				<FilterChips class="toolbar__chips" :chips="chips" :total="data?.n ?? null"
					noun="product release" plural="product releases" :loading="loading"
					@remove="set($event.patch)" @clear="clear" />
				<div class="seg" role="group" aria-label="Colour the map by">
					<button type="button" :aria-pressed="!shareMode" @click="set({ show: null })">Count</button>
					<button type="button" :aria-pressed="shareMode" :disabled="!canShare"
						:title="canShare ? null : 'Filter to a topic, category or kind of sender first'"
						@click="set({ show: 'share' })">Share of the city's releases</button>
				</div>
			</div>

			<div v-if="error" class="panel notice" role="alert">
				<p>Could not load the map: {{ error }}</p>
				<button class="button" type="button" @click="reload">Retry</button>
			</div>

			<div class="map panel" :class="{ 'map--stale': loading }">
				<div ref="container" class="map__canvas" />

				<div v-if="hover" class="map__tip small" :style="{ left: `${hover.x}px`, top: `${hover.y}px` }">
					<strong>{{ hover.place.label }}</strong>
					<span class="tabular">
						{{ formatNumber(hover.place.n) }} {{ hover.place.n === 1 ? 'release' : 'releases' }}
						<template v-if="hover.place.base !== null">
							of {{ formatNumber(hover.place.base) }} there
							({{ percent(hover.place.n / hover.place.base) }})
						</template>
					</span>
					<span v-if="shareMode" class="tabular muted">
						{{ times(hover.place.ratio) }} the overall share of {{ percent(overall) }}
					</span>
					<span class="muted">Click to list them</span>
				</div>

				<div class="map__legend small">
					<template v-if="shareMode">
						<div class="scale" aria-hidden="true" />
						<div class="scale__labels tabular"><span>¼×</span><span>overall {{ percent(overall) }}</span><span>4×</span></div>
						<p>Colour: the city's share of matching releases against the overall share.
							Area: all product releases from the city in the same period.</p>
					</template>
					<p v-else>Area: {{ chips.length ? 'matching' : 'product' }} releases from senders in the city.</p>
				</div>
			</div>

			<p v-if="data" class="small muted note">
				{{ formatNumber(data.n_unplaced) }} of {{ formatNumber(data.n) }} releases come from
				senders with no known city and are not on the map.
				<template v-if="filters.wave.length">Technology tags cover English releases only, and so does the share's baseline.</template>
			</p>

			<div v-if="ranked.length" class="panel ranking">
				<h2 class="small">{{ shareMode ? `Most over-represented places, ${RANK_MIN}+ matching releases` : 'Most releases' }}</h2>
				<table class="small tabular">
					<thead>
						<tr>
							<th scope="col">Place</th>
							<th scope="col">Releases</th>
							<th v-if="canShare" scope="col">Share of the city's</th>
							<th v-if="shareMode" scope="col">Against overall</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="place in ranked" :key="place.id">
							<td><button class="linkish" type="button" @click="openPlace(place)">{{ place.label }}</button></td>
							<td>{{ formatNumber(place.n) }}</td>
							<td v-if="canShare">{{ percent(place.n / place.base) }}</td>
							<td v-if="shareMode">{{ times(place.ratio) }}</td>
						</tr>
					</tbody>
				</table>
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

.seg {
	display: inline-flex;
	border: 1px solid var(--border-strong);
	border-radius: var(--radius);
	overflow: hidden;
}
.seg button {
	padding: 4px 10px;
	border: 0;
	background: var(--surface);
	color: var(--ink-2);
	font-family: var(--mono);
	font-size: 12px;
	cursor: pointer;
}
.seg button + button { border-left: 1px solid var(--border-strong); }
.seg button:hover { background: var(--surface-sunk); }
.seg button[aria-pressed="true"] { background: var(--ink); color: var(--surface); }
.seg button[disabled] { opacity: 0.45; cursor: default; }

.map {
	position: relative;
	height: 560px;
	overflow: hidden;
	background: var(--surface);
}
.map__canvas { position: absolute; inset: 0; }
.map--stale .map__canvas { opacity: 0.5; transition: opacity 120ms ease-out; }

.map__tip {
	position: absolute;
	z-index: 2;
	transform: translate(12px, 12px);
	display: flex;
	flex-direction: column;
	gap: 2px;
	max-width: 260px;
	padding: var(--space-2) var(--space-3);
	background: var(--surface);
	border: 1px solid var(--border-strong);
	border-radius: var(--radius);
	box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
	pointer-events: none;
}

.map__legend {
	position: absolute;
	left: var(--space-3);
	bottom: var(--space-3);
	max-width: 300px;
	padding: var(--space-2) var(--space-3);
	background: var(--surface);
	border: 1px solid var(--border);
	border-radius: var(--radius);
	color: var(--ink-2);
}
.map__legend p { margin: 0; }
.scale {
	height: 8px;
	border-radius: 4px;
	background: linear-gradient(90deg, var(--map-under), var(--map-even), var(--map-over));
}
.scale__labels {
	display: flex;
	justify-content: space-between;
	margin: 2px 0 var(--space-2);
}

.note { margin: var(--space-3) 0 var(--space-4); }

.ranking { padding: var(--space-4) var(--space-5); }
.ranking h2 { margin: 0 0 var(--space-3); font-weight: 600; }
.ranking table { width: 100%; border-collapse: collapse; }
.ranking th { text-align: left; font-weight: 500; color: var(--ink-muted); }
.ranking th, .ranking td { padding: var(--space-1) var(--space-2) var(--space-1) 0; border-bottom: 1px solid var(--border); }
.ranking th:not(:first-child), .ranking td:not(:first-child) { text-align: right; }
/* Names in the text face, numbers in mono. */
.ranking td:first-child { font-family: var(--font); }

.notice { padding: var(--space-5); display: flex; flex-wrap: wrap; gap: var(--space-4); align-items: center; margin-bottom: var(--space-4); }
.notice p { margin: 0; }
.linkish {
	border: 0; background: none; padding: 0; font: inherit; text-decoration: none;
	color: var(--link); text-align: left; cursor: pointer;
}
.linkish:hover { text-decoration: underline; }

@media (max-width: 899px) {
	.layout { grid-template-columns: minmax(0, 1fr); }
	.map { height: 420px; }
}
</style>
