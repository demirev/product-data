<script setup>
defineProps({
	label: String,
	value: [String, Number],
	hint: String,
	loading: Boolean,
})
</script>

<template>
	<div class="tile">
		<div class="tile__label">{{ label }}</div>
		<div v-if="loading" class="skeleton tile__skeleton" />
		<div v-else class="tile__value tabular">{{ value }}</div>
		<div v-if="hint && !loading" class="tile__hint small muted">{{ hint }}</div>
	</div>
</template>

<style scoped>
/* A cell of the readout strip the parent draws; dividers come from its gap. */
.tile {
	padding: var(--space-3) var(--space-4);
	min-width: 0;
	background: var(--surface);
}
.tile__label {
	font-family: var(--mono);
	font-size: 11px;
	font-weight: 500;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--ink-muted);
}
.tile__value {
	margin: var(--space-1) 0 2px;
	font-size: var(--text-2xl);
	font-weight: 500;
	letter-spacing: -0.02em;
	line-height: 1.2;
	overflow-wrap: anywhere;
}
.tile__hint { font-size: 12px; }
.tile__skeleton { margin-top: var(--space-1); height: 32px; width: 70%; }
</style>
