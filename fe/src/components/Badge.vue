<script setup>
// `tone` is a role, not a color: `unknown` has to be visually distinct from
// `no` rather than a paler version of it, because "we could not tell" is a real
// answer here and not a soft negative.
defineProps({ tone: { type: String, default: 'neutral' } })
</script>

<template>
	<span class="badge" :class="`badge--${tone}`"><slot /></span>
</template>

<style scoped>
.badge {
	display: inline-flex;
	align-items: center;
	gap: var(--space-1);
	max-width: 100%;
	padding: 1px 6px;
	border: 1px solid var(--border);
	border-radius: 2px;
	background: var(--surface-sunk);
	color: var(--ink-2);
	font-family: var(--mono);
	font-size: 11px;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}

.badge--ai {
	background: var(--accent-soft);
	border-color: var(--accent);
	color: var(--link);
	font-weight: 500;
}

.badge--yes {
	border-color: var(--border-strong);
	background: var(--surface);
	color: var(--ink);
	font-weight: 600;
}

/* Not a badge at all: no fill, a dashed edge. A reader scanning a grid should
   never mistake "unknown" for a decided "private". */
.badge--unknown {
	background: transparent;
	border-style: dashed;
	border-color: var(--border-strong);
	color: var(--ink-muted);
}
</style>
