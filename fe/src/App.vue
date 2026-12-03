<script setup>
import { computed, provide } from 'vue'

import { useFetch } from './composables/useFetch.js'
import { formatDate, formatNumber } from './api.js'

// The facet lists and the served model versions are the same for every view and
// change only when the read model is rebuilt, so they are fetched once here and
// handed down rather than re-requested per tab.
const { data: filters, loading, error, reload } = useFetch('/api/filters')

provide('facets', {
	filters,
	loading,
	// Every AI affordance in the app is conditional on this: with no `ai` run
	// served there is no badge, no filter and no tile, because `is_ai` is null
	// rather than false and a "not AI" answer would be an invention.
	hasAi: computed(() => Boolean(filters.value?.models?.ai)),
	// Set by the server's EXPLORER_LABELER; the API refuses the write without it.
	canLabel: computed(() => Boolean(filters.value?.labeling)),
})
</script>

<template>
	<a class="skip" href="#main">Skip to content</a>

	<header class="masthead">
		<div class="masthead__inner">
			<div class="masthead__top">
				<div class="brand">
					<h1>Product Release Explorer</h1>
					<p class="masthead__sub">
						A research dataset of product announcements, extracted from circulated press releases
						by a classifier and joined to company records.
					</p>
				</div>
				<nav class="links" aria-label="Contact">
					<a href="https://github.com/demirev/product-data" title="Source on GitHub" aria-label="Source on GitHub">
						<svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"/></svg>
					</a>
					<a href="mailto:georgi.demirev@kellogg.northwestern.edu" title="Email" aria-label="Email georgi.demirev@kellogg.northwestern.edu">
						<svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M1.75 2h12.5c.966 0 1.75.784 1.75 1.75v8.5A1.75 1.75 0 0 1 14.25 14H1.75A1.75 1.75 0 0 1 0 12.25v-8.5C0 2.784.784 2 1.75 2ZM1.5 12.251c0 .138.112.25.25.25h12.5a.25.25 0 0 0 .25-.25V5.809L8.38 9.397a.75.75 0 0 1-.76 0L1.5 5.809v6.442Zm13-8.181v-.32a.25.25 0 0 0-.25-.25H1.75a.25.25 0 0 0-.25.25v.32L8 7.88Z"/></svg>
					</a>
				</nav>
			</div>
			<nav class="tabs" aria-label="Sections">
				<RouterLink to="/">Overview</RouterLink>
				<RouterLink to="/products">Products</RouterLink>
				<RouterLink to="/companies">Companies</RouterLink>
				<RouterLink to="/map">Map</RouterLink>
				<RouterLink to="/needs">Needs</RouterLink>
				<RouterLink v-if="filters?.labeling" to="/blacklist">Blacklist</RouterLink>
			</nav>
		</div>
	</header>

	<main id="main">
		<p v-if="error" class="masthead__error panel" role="alert">
			Could not load the dataset description: {{ error }}
			<button class="button" type="button" @click="reload">Retry</button>
		</p>
		<RouterView />
	</main>

	<footer class="colophon muted">
		<span v-if="filters?.built_at">
			{{ formatNumber(filters.n_releases) }} product releases from
			{{ formatNumber(filters.n_companies) }} companies · read model built
			{{ formatDate(filters.built_at) }}
		</span>
		<span v-if="filters?.models?.launch">
			· served run {{ filters.models.launch.version }}
			<template v-if="filters.models.ai"> and {{ filters.models.ai.version }}</template>
		</span>
	</footer>
</template>

<style scoped>
.skip {
	position: absolute;
	left: -999px;
}
.skip:focus {
	left: var(--space-4);
	top: var(--space-4);
	z-index: 10;
	padding: var(--space-2) var(--space-4);
	background: var(--surface);
	border: 1px solid var(--border-strong);
	border-radius: var(--radius);
}

/* A dark instrument bar: brand on the first row, folder tabs on the second,
   the active one opening into the page below. */
.masthead {
	background: var(--chrome);
	color: var(--chrome-ink);
}
.masthead__inner {
	max-width: 1240px;
	margin: 0 auto;
	padding: 14px var(--space-5) 0;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.masthead__top {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: var(--space-4);
}
.links {
	display: flex;
	gap: 4px;
}
.links a {
	display: flex;
	padding: 5px;
	border-radius: var(--radius);
	color: var(--chrome-muted);
}
.links a:hover { color: var(--chrome-ink); background: rgba(255, 255, 255, 0.06); }
.brand {
	display: flex;
	flex-wrap: wrap;
	align-items: baseline;
	gap: 6px 14px;
	padding-bottom: var(--space-3);
}
.brand h1 {
	display: flex;
	align-items: center;
	gap: 9px;
	font-size: 16px;
	letter-spacing: 0.01em;
}
.brand h1::before {
	content: "";
	width: 10px;
	height: 10px;
	background: var(--series-1);
}
.masthead__sub {
	margin: 0;
	max-width: 70ch;
	color: var(--chrome-muted);
	font-size: 12.5px;
}
.masthead__error {
	margin: 0 0 var(--space-4);
	padding: var(--space-3) var(--space-4);
	display: flex;
	gap: var(--space-4);
	align-items: center;
	justify-content: space-between;
}

.tabs {
	display: flex;
	flex-wrap: wrap;
	gap: 2px;
}
.tabs a {
	padding: 8px 14px 9px;
	border-top: 2px solid transparent;
	border-radius: var(--radius) var(--radius) 0 0;
	color: var(--chrome-muted);
	font-family: var(--mono);
	font-size: 12.5px;
	text-decoration: none;
}
.tabs a:hover { color: var(--chrome-ink); background: rgba(255, 255, 255, 0.06); }
.tabs a.router-link-active {
	background: var(--plane);
	color: var(--ink);
	border-top-color: var(--series-1);
}
.tabs a:focus-visible { outline-offset: -2px; }

main {
	max-width: 1240px;
	margin: 0 auto;
	padding: var(--space-5);
}

.colophon {
	max-width: 1240px;
	margin: 0 auto;
	padding: 0 var(--space-5) var(--space-6);
	font-family: var(--mono);
	font-size: var(--text-xs);
	overflow-wrap: anywhere;
}

@media (max-width: 640px) {
	.masthead__inner { padding: var(--space-3) var(--space-4) 0; }
	main, .colophon { padding-left: var(--space-4); padding-right: var(--space-4); }
	.tabs a { padding: 7px 9px 8px; }
}
</style>
