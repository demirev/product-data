<script setup>
import { computed, inject, ref, watch } from 'vue'

import Badge from './Badge.vue'
import { DATE, formatDate, humanize, setBlacklisted } from '../api.js'

const props = defineProps({
	release: { type: Object, required: true },
})
// The sender's releases have left the read model; the list should reload.
const emit = defineEmits(['blacklisted'])

// The need extraction's product and description, else the headline and lede.
const extracted = computed(() => Boolean(props.release.need?.product))

// English names of the languages on the card, by ISO 639-1 code.
const DISPLAY = new Intl.DisplayNames(['en'], { type: 'language' })
const languages = computed(() => Object.fromEntries(
	[props.release.lang, ...(props.release.translations || []).map((t) => t.lang)].filter(Boolean).map((code) => {
		try { return [code, DISPLAY.of(code)] } catch { return [code, code] }
	})))

const dateline = computed(() => {
	const { city, region } = props.release.dateline || {}
	return [city, region].filter(Boolean).join(', ')
})

// The classifier's own probability for the positive class. Shown as a meter
// because the useful reading is "how sure, roughly" — the exact figure is in
// the CSV, and four significant digits on a card invite false precision.
const confidence = computed(() => Math.round((props.release.confidence || 0) * 100))

const { canLabel } = inject('facets')

// `launch_class` of the labeler's three negative decisions.
const FALSE_POSITIVES = [
	{ value: 3, label: 'Feature release' },
	{ value: 2, label: 'Product info, no launch' },
	{ value: 0, label: 'Irrelevant' },
]

const label = ref(props.release.label)
watch(() => props.release, (release) => { label.value = release.label })
const saving = ref(false)
const failed = ref(null)

const marked = computed(() => {
	const value = label.value?.launch_class
	return FALSE_POSITIVES.some((option) => option.value === value) ? value : ''
})

// `launchClass: null` clears the label.
async function mark(launchClass, select) {
	saving.value = true
	failed.value = null
	try {
		const response = await fetch('/api/labels', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ article_id: props.release._id, launch_class: launchClass }),
		})
		if (!response.ok) throw new Error(`Could not save (${response.status})`)
		label.value = (await response.json()).label
	} catch (failure) {
		failed.value = failure.message
		if (select) select.value = marked.value  // the control moved, the label did not
	} finally {
		saving.value = false
	}
}

async function blacklist() {
	const reason = window.prompt(
		`Blacklist ${props.release.company_name}? All of its releases will be removed from the explorer.\nReason (optional):`, '')
	if (reason === null) return
	saving.value = true
	failed.value = null
	try {
		await setBlacklisted(props.release.company_id, true, reason)
		emit('blacklisted')
	} catch (failure) {
		failed.value = failure.message
	} finally {
		saving.value = false
	}
}
</script>

<template>
	<article class="card panel" :class="{ 'card--rejected': marked !== '', 'card--labels': canLabel }">
		<time class="card__date tabular" :class="{ 'card__date--alone': !dateline }"
			:datetime="release.published_at">{{ formatDate(release.published_at, DATE) }}</time>
		<span v-if="dateline" class="card__place" :title="dateline">{{ dateline }}</span>

		<h3 class="card__title" :class="{ 'card--fallback': !extracted }">
			<a :href="release.url" target="_blank" rel="noopener noreferrer"
				:title="extracted ? (release.need.headline_en || release.title) : 'Headline; no product was extracted'">{{ extracted ? release.need.product : release.title }}</a>
		</h3>

		<RouterLink v-if="release.company_id" class="card__company small"
			:to="{ path: '/companies', query: { company: release.company_id } }">
			{{ release.company_name }}
		</RouterLink>
		<span v-else class="card__company small muted">Unknown sender</span>

		<p class="card__summary" :class="{ 'card--fallback': !release.need?.what_it_is }">
			{{ release.need?.what_it_is || release.summary }}
		</p>

		<details v-if="release.need" class="card__needs small">
			<summary>Needs ({{ release.need.needs.length }})</summary>
			<dl>
				<dt>Users</dt><dd>{{ release.need.users }}</dd>
			</dl>
			<ul v-if="release.need.needs.length">
				<li v-for="(need, k) in release.need.needs" :key="k">{{ need }}</li>
			</ul>
			<p v-else class="muted">The extraction found no needs.</p>
		</details>

		<div class="card__tags">
			<Badge v-if="release.category">{{ humanize(release.category) }}</Badge>
			<Badge v-if="release.lang && release.lang !== 'en'" :title="`Written in ${languages[release.lang]}`">
				{{ release.lang.toUpperCase() }}
			</Badge>
			<Badge v-if="release.is_ai" tone="ai">Generative AI</Badge>
			<Badge v-for="ticker in release.tickers" :key="`${ticker.exchange}:${ticker.symbol}`">
				{{ ticker.exchange }}:{{ ticker.symbol }}
			</Badge>
			<span v-if="release.translations?.length" class="card__also small">
				Also in
				<a v-for="t in release.translations" :key="t._id" :href="t.url" target="_blank" rel="noopener noreferrer"
					:title="languages[t.lang]">{{ (t.lang || '?').toUpperCase() }}</a>
			</span>
		</div>

		<div class="meter" role="img"
			:aria-label="`Launch confidence ${confidence} percent`"
			:title="`Launch confidence ${confidence}%`">
			<span class="meter__track"><span class="meter__fill" :style="{ width: `${confidence}%` }" /></span>
			<span class="meter__value tabular">{{ confidence }}%</span>
		</div>

		<div v-if="canLabel" class="card__label">
			<label class="sr-only" :for="`label-${release._id}`">Mark as a false positive</label>
			<select :id="`label-${release._id}`" class="input" :value="marked" :disabled="saving"
				@change="mark(Number($event.target.value), $event.target)">
				<option value="" disabled>False positive…</option>
				<option v-for="option in FALSE_POSITIVES" :key="option.value" :value="option.value">
					{{ option.label }}
				</option>
			</select>
			<button v-if="label?.source === 'explorer'" class="button" type="button"
				:disabled="saving" @click="mark(null)">Undo</button>
			<button v-if="release.company_id" class="button" type="button"
				:disabled="saving" @click="blacklist">Blacklist sender</button>
			<span v-if="failed" class="small" role="alert">{{ failed }}</span>
		</div>
	</article>
</template>

<style scoped>
/* A header strip with date and dateline, the body, then tags beside the
   confidence meter; the labelling controls sit in a footer strip. */
.card {
	display: grid;
	grid-template-columns: auto minmax(0, 1fr) auto;
	grid-template-areas:
		"date    place   place"
		"title   title   title"
		"company company company"
		"summary summary summary"
		"needs   needs   needs"
		"tags    tags    meter";
	grid-template-rows: auto auto auto auto 1fr auto;
	min-width: 0;
	overflow: hidden;
}
.card--labels {
	grid-template-areas:
		"date    place   place"
		"title   title   title"
		"company company company"
		"summary summary summary"
		"needs   needs   needs"
		"tags    tags    meter"
		"label   label   label";
	grid-template-rows: auto auto auto auto 1fr auto auto;
}
.card:hover { border-color: var(--border-strong); }

.card__date, .card__place {
	padding: 6px 0 6px 14px;
	border-bottom: 1px solid var(--border);
	background: var(--surface-sunk);
	font-family: var(--mono);
	font-size: var(--text-xs);
	white-space: nowrap;
}
.card__date { grid-area: date; color: var(--ink-2); }
.card__date--alone { grid-column: 1 / -1; }
.card__place {
	grid-area: place;
	padding-right: 14px;
	color: var(--ink-muted);
	text-align: right;
	overflow: hidden;
	text-overflow: ellipsis;
}
.card__place::before { content: "· "; }

.card__title {
	grid-area: title;
	padding: var(--space-3) 14px 0;
	font-size: 15px;
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.card__title a { color: var(--ink); text-decoration: none; }
.card__title a:hover { text-decoration: underline; }
.card__title.card--fallback { font-weight: 500; }
.card__title.card--fallback a { color: var(--ink-2); }
.card__summary.card--fallback { color: var(--ink-muted); }

.card__company {
	grid-area: company;
	justify-self: start;
	padding: 3px 14px 0;
	font-weight: 500;
	text-decoration: none;
}
a.card__company:hover { text-decoration: underline; }

.card__summary {
	grid-area: summary;
	margin: 0;
	padding: var(--space-2) 14px 0;
	color: var(--ink-2);
	font-size: var(--text-sm);
	/* Three lines, so a grid of cards keeps a common rhythm whatever the lede.
	   PRN summaries carry non-breaking spaces, hence the forced wrap. */
	display: -webkit-box;
	-webkit-line-clamp: 3;
	line-clamp: 3;
	-webkit-box-orient: vertical;
	overflow: hidden;
	overflow-wrap: anywhere;
}

.card__needs { grid-area: needs; padding: var(--space-2) 14px 0; color: var(--ink-2); }
.card__needs summary { cursor: pointer; font-weight: 500; }
.card__needs dl {
	display: grid;
	grid-template-columns: auto 1fr;
	gap: 2px var(--space-2);
	margin: var(--space-2) 0;
}
.card__needs dt { color: var(--ink-muted); }
.card__needs dd { margin: 0; }
.card__needs ul { margin: 0; padding-left: var(--space-4); }
.card__needs p { margin: 0; }

.card__tags {
	grid-area: tags;
	align-self: end;
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
	min-width: 0;
	padding: var(--space-3) 0 var(--space-3) 14px;
}

.card__also { display: inline-flex; align-items: center; gap: 4px; color: var(--ink-muted); }
.card__also a { font-family: var(--mono); font-size: 11px; }

.meter {
	grid-area: meter;
	align-self: end;
	display: flex;
	align-items: center;
	justify-content: flex-end;
	gap: var(--space-2);
	padding: var(--space-3) 14px var(--space-3) var(--space-2);
}
.meter__track {
	display: block;
	width: 40px;
	height: 4px;
	background: var(--grid);
	overflow: hidden;
}
.meter__fill { display: block; height: 100%; background: var(--series-1); }
.meter__value { font-size: var(--text-xs); color: var(--ink-muted); }

.card__label {
	grid-area: label;
	display: flex;
	flex-wrap: wrap;
	gap: var(--space-2);
	align-items: center;
	padding: var(--space-2) 14px;
	border-top: 1px solid var(--border);
	background: var(--surface-sunk);
}
.card__label .input, .card__label .button { font-size: 12px; padding: 3px 8px; }
.card__label .input { flex: 1 1 0; min-width: 0; }
.card__label [role="alert"] { flex-basis: 100%; }
.card--rejected > :not(.card__label) { opacity: 0.45; }
</style>
