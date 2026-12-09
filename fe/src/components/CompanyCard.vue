<script setup>
import { computed, inject, ref } from 'vue'

import Badge from './Badge.vue'
import { DATE, formatDate, formatNumber, humanize, setBlacklisted } from '../api.js'

const props = defineProps({
	company: { type: Object, required: true },
	hasAi: Boolean,
})
// The company has left the read model; the list should reload.
const emit = defineEmits(['blacklisted'])

const { canLabel } = inject('facets')
const saving = ref(false)
const failed = ref(null)

async function blacklist() {
	const reason = window.prompt(
		`Blacklist ${props.company.name}? All of its releases will be removed from the explorer.\nReason (optional):`, '')
	if (reason === null) return
	saving.value = true
	failed.value = null
	try {
		await setBlacklisted(props.company._id, true, reason)
		emit('blacklisted')
	} catch (failure) {
		failed.value = failure.message
	} finally {
		saving.value = false
	}
}

const PRN = 'https://www.prnewswire.com'

// Public / Private / Unknown, and Unknown is an answer rather than a gap: the
// sender's releases carried no concentrated ticker and no registry matched it.
const PUBLIC = {
	true: { label: 'Public', tone: 'yes' },
	false: { label: 'Private', tone: 'neutral' },
	null: { label: 'Public status unknown', tone: 'unknown' },
}
const status = computed(() => PUBLIC[String(props.company.is_public ?? null)])

const location = computed(() => {
	const c = props.company
	// Enriched location first; the modal dateline is the fallback the rollup
	// mined from the releases themselves.
	const parts = c.hq_city || c.country
		? [c.hq_city, c.region, c.country]
		: [(c.hq || {}).city, (c.hq || {}).region]
	return parts.filter(Boolean).join(', ')
})

const categories = computed(() =>
	Object.entries(props.company.product_categories || {})
		.sort((a, b) => b[1] - a[1])
		.slice(0, 4))

const revenue = computed(() => {
	const { revenue: value, revenue_unit: unit, revenue_year: year } = props.company
	if (!value) return null
	// A bare number is meaningless — Toyota reports in JPY — so the unit and the
	// year travel with it or it is not shown.
	const scaled = value >= 1e9 ? `${(value / 1e9).toFixed(1)}bn`
		: value >= 1e6 ? `${(value / 1e6).toFixed(1)}m`
		: formatNumber(value)
	return [scaled, unit, year && `(${year})`].filter(Boolean).join(' ')
})

const identifiers = computed(() => {
	const c = props.company
	return [
		c.wikidata_id && { label: 'Wikidata', href: `https://www.wikidata.org/wiki/${c.wikidata_id}` },
		c.cik && { label: 'SEC EDGAR', href: `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}` },
		c.lei && { label: 'GLEIF', href: `https://search.gleif.org/#/record/${c.lei}` },
		c.ror_id && { label: 'ROR', href: c.ror_id },
	].filter(Boolean)
})

const facts = computed(() => {
	const c = props.company
	return [
		c.founded_year && { label: 'Founded', value: c.founded_year },
		c.employees && { label: 'Employees', value: formatNumber(c.employees) },
		revenue.value && { label: 'Revenue', value: revenue.value },
		c.sic_desc && { label: 'Industry', value: c.sic_desc },
		c.legal_form && { label: 'Legal form', value: c.legal_form },
		c.parent_name && { label: 'Parent', value: c.parent_name },
	].filter(Boolean)
})

const expanded = ref(false)
</script>

<template>
	<article class="card panel">
		<div class="card__strip">
			<span class="card__span">
				{{ formatDate(company.first_product_release, DATE) }} –
				{{ formatDate(company.last_product_release, DATE) }}
			</span>
			<span v-if="location" class="card__location" :title="location">{{ location }}</span>
		</div>

		<div class="card__body">
			<header class="card__head">
				<h3>
					<a :href="PRN + company._id" target="_blank" rel="noopener noreferrer">{{ company.name }}</a>
				</h3>
				<a v-if="company.domain" class="small card__domain"
					:href="`https://${company.domain}`" target="_blank" rel="noopener noreferrer">
					{{ company.domain }}
				</a>
			</header>

			<div class="card__badges">
				<Badge :tone="status.tone"
					:title="[company.is_public_method && `method: ${company.is_public_method}`,
						company.is_public_confidence && `confidence: ${company.is_public_confidence}`]
						.filter(Boolean).join(' · ') || undefined">
					{{ status.label }}
				</Badge>
				<Badge v-if="company.ticker" tone="yes">
					{{ company.ticker.exchange }}:{{ company.ticker.symbol }}
				</Badge>
				<Badge v-if="company.org_type">{{ humanize(company.org_type) }}</Badge>
			</div>
			<!-- The evidence, verbatim: `is_public_method` names the rule that
			     decided it, and humanizing "gleif_no_isin" into prose only makes it
			     look like broken English. -->
			<p v-if="company.is_public_method" class="small muted card__method">
				decided by <code>{{ company.is_public_method }}</code><template
					v-if="company.is_public_confidence">, {{ company.is_public_confidence }} confidence</template>
			</p>

			<dl class="counts">
				<div class="counts__primary">
					<dt>Product releases</dt>
					<dd class="tabular">{{ formatNumber(company.n_product_releases) }}</dd>
				</div>
				<div>
					<dt>Press releases</dt>
					<dd class="tabular">{{ formatNumber(company.n_releases) }}</dd>
				</div>
				<div v-if="hasAi">
					<dt>Shipping AI</dt>
					<dd class="tabular">{{ formatNumber(company.n_ai_releases) }}</dd>
				</div>
			</dl>

			<ul v-if="categories.length" class="mix">
				<li v-for="[slug, n] in categories" :key="slug">
					<Badge>{{ humanize(slug) }} <span class="muted">{{ n }}</span></Badge>
				</li>
			</ul>

			<dl v-if="facts.length" class="facts small">
				<template v-for="fact in facts" :key="fact.label">
					<dt>{{ fact.label }}</dt>
					<dd>{{ fact.value }}</dd>
				</template>
			</dl>

			<p v-if="company.about?.text" class="about small">
				<span :class="{ 'about--clamped': !expanded }">{{ company.about.text }}</span>
				<button class="linkish" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
					{{ expanded ? 'Show less' : 'Show more' }}
				</button>
			</p>
		</div>

		<footer class="card__foot">
			<RouterLink class="button" :to="{ path: '/products', query: { company: company._id } }">
				View releases
			</RouterLink>
			<button v-if="canLabel" class="button" type="button" :disabled="saving"
				@click="blacklist">Blacklist sender</button>
			<span v-if="failed" class="small" role="alert">{{ failed }}</span>
			<ul v-if="identifiers.length" class="ids small">
				<li v-for="id in identifiers" :key="id.label">
					<a :href="id.href" target="_blank" rel="noopener noreferrer">{{ id.label }}</a>
				</li>
			</ul>
		</footer>
	</article>
</template>

<style scoped>
.card {
	display: flex;
	flex-direction: column;
	min-width: 0;
	overflow: hidden;
}
.card:hover { border-color: var(--border-strong); }

.card__strip {
	display: flex;
	gap: var(--space-3);
	justify-content: space-between;
	padding: 6px 14px;
	border-bottom: 1px solid var(--border);
	background: var(--surface-sunk);
	font-family: var(--mono);
	font-size: var(--text-xs);
	white-space: nowrap;
}
.card__span { color: var(--ink-2); }
.card__location { color: var(--ink-muted); overflow: hidden; text-overflow: ellipsis; }
.card__location::before { content: "· "; }

.card__body {
	display: flex;
	flex-direction: column;
	gap: 10px;
	flex: 1;
	padding: var(--space-3) 14px 14px;
}
.card__body > * { margin: 0; }

.card__head { display: flex; flex-wrap: wrap; gap: 2px var(--space-2); align-items: baseline; justify-content: space-between; }
.card__head h3 { font-size: 15px; line-height: 1.3; }
.card__head h3 a { color: var(--ink); text-decoration: none; }
.card__head h3 a:hover { text-decoration: underline; }
.card__domain { font-family: var(--mono); font-size: 12px; word-break: break-all; }

.card__badges { display: flex; flex-wrap: wrap; gap: 6px; }
.card__method { margin-top: -4px; font-size: 12px; }

.counts {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(0, 1fr));
	gap: var(--space-3);
	padding: var(--space-2) 0;
	border-top: 1px dashed var(--border);
	border-bottom: 1px dashed var(--border);
}
.counts dt {
	font-family: var(--mono);
	font-size: 11px;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--ink-muted);
}
.counts > div { display: flex; flex-direction: column; justify-content: space-between; }
.counts dd { margin: 2px 0 0; font-size: var(--text-md); }
.counts__primary dd { font-size: 19px; font-weight: 500; letter-spacing: -0.02em; }

.mix { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }

.facts {
	display: grid;
	grid-template-columns: auto 1fr;
	gap: 3px var(--space-4);
}
.facts dt { color: var(--ink-muted); }
.facts dd { margin: 0; }

.about { color: var(--ink-2); }
.about--clamped {
	display: -webkit-box;
	-webkit-line-clamp: 3;
	line-clamp: 3;
	-webkit-box-orient: vertical;
	overflow: hidden;
	overflow-wrap: anywhere;
}
.about .linkish { display: block; margin-top: var(--space-1); }

.card__foot {
	display: flex;
	flex-wrap: wrap;
	gap: var(--space-2) var(--space-3);
	align-items: center;
	justify-content: space-between;
	padding: var(--space-2) 14px;
	border-top: 1px solid var(--border);
	background: var(--surface-sunk);
}
.card__foot .button { font-size: 12px; padding: 3px 8px; }
.ids { display: flex; flex-wrap: wrap; gap: var(--space-3); margin: 0; padding: 0; list-style: none; font-size: 12px; }
</style>
