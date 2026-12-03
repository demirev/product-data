<script setup>
import { computed } from 'vue'
import { Bar } from 'vue-chartjs'

import { axis, baseOptions, palette, scheme } from '../charts.js'
import { formatNumber } from '../api.js'

// One measure, one series, one color. Shading the bars by their own length
// would spend the color channel on what the bar length already says.
const props = defineProps({
	title: String,
	caption: String,
	// [{label, n}], any order — sorted here, largest first.
	items: { type: Array, default: () => [] },
	unit: { type: String, default: 'Releases' },
	loading: Boolean,
})

const rows = computed(() => [...props.items].sort((a, b) => b.n - a.n))
const colors = computed(() => (scheme.value, palette()))

const data = computed(() => ({
	labels: rows.value.map((row) => row.label),
	datasets: [{
		label: props.unit,
		data: rows.value.map((row) => row.n),
		backgroundColor: colors.value.series[0],
		borderRadius: { topLeft: 0, bottomLeft: 0, topRight: 1, bottomRight: 1 },
		borderSkipped: false,
		barThickness: 10,
	}],
}))

const options = computed(() => ({
	...baseOptions(colors.value),
	indexAxis: 'y',
	interaction: { mode: 'nearest', intersect: true },
	scales: {
		x: axis(colors.value, { title: props.unit, grid: true, ticks: { precision: 0, maxRotation: 0, autoSkipPadding: 12 } }),
		y: axis(colors.value, {
			ticks: { crossAlign: 'far', autoSkip: false, color: colors.value.ink, font: { family: colors.value.font, size: 12 } },
		}),
	},
}))

const height = computed(() => Math.max(160, rows.value.length * 27 + 60))
</script>

<template>
	<figure class="chart panel">
		<figcaption>
			<h2>{{ title }}</h2>
			<p v-if="caption" class="small muted">{{ caption }}</p>
		</figcaption>

		<div class="chart__canvas" :style="{ height: `${height}px` }">
			<div v-if="loading" class="skeleton chart__skeleton" />
			<p v-else-if="!rows.length" class="empty muted">Nothing to plot yet.</p>
			<Bar v-else :data="data" :options="options" :aria-label="`Bar chart: ${title}`" />
		</div>

		<details class="table">
			<summary class="small">Show the numbers</summary>
			<table>
				<thead>
					<tr><th scope="col">Category</th><th scope="col">{{ unit }}</th></tr>
				</thead>
				<tbody>
					<tr v-for="row in rows" :key="row.label">
						<th scope="row">{{ row.label }}</th>
						<td class="tabular">{{ formatNumber(row.n) }}</td>
					</tr>
				</tbody>
			</table>
		</details>
	</figure>
</template>

<style scoped>
.chart {
	margin: 0;
	padding: 14px var(--space-4);
	min-width: 0;
}
.chart figcaption p { margin: 2px 0 0; }
.chart__canvas { margin-top: var(--space-3); position: relative; }
.chart__skeleton { height: 100%; }
.empty { display: grid; place-items: center; height: 100%; }

.table { margin-top: var(--space-3); }
.table summary { cursor: pointer; color: var(--ink-2); font-weight: 500; }
table { width: calc(100% + 2 * var(--space-4)); margin: var(--space-3) calc(-1 * var(--space-4)) 0; border-collapse: collapse; font-size: var(--text-sm); }
th, td { text-align: left; padding: 5px var(--space-4); border-bottom: 1px solid var(--grid); }
td, thead th + th { text-align: right; }
thead th { background: var(--surface-sunk); border-bottom-color: var(--border); }
tbody th { font-weight: 400; }
</style>
