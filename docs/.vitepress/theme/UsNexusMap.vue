<script setup lang="ts">
// A map of the United States with the states in "nexus" highlighted, to show
// that TaxJar charges tax only where you have nexus. Example states only.
//
// The state shapes come from the US map of Simplemaps.com (Pareto Software,
// LLC), free for commercial use: https://simplemaps.com/resources/svg-license.
// us-states.json holds one SVG path for each state, keyed by its code.
import shapes from './us-states.json'

const props = defineProps<{ nexus: string[] }>()

const states = Object.entries(shapes as Record<string, string>)
const isNexus = (state: string) => props.nexus.includes(state)
</script>

<template>
	<figure class="us-map">
		<svg
			class="us-map-svg"
			viewBox="0 0 1000 589"
			role="img"
			:aria-label="`A map of the United States with nexus in ${nexus.join(', ')}`"
		>
			<path
				v-for="[state, d] in states"
				:key="state"
				:d="d"
				class="us-map-state"
				:class="{ nexus: isNexus(state) }"
			>
				<title>{{ state }}</title>
			</path>
		</svg>
		<figcaption class="us-map-legend">
			<span><i class="us-map-key nexus"></i>Nexus: TaxJar charges tax</span>
			<span><i class="us-map-key"></i>No nexus: no tax</span>
		</figcaption>
	</figure>
</template>

<style scoped>
.us-map {
	margin: 16px 0;
}

.us-map-svg {
	display: block;
	width: 100%;
	max-width: 560px;
	height: auto;
}

.us-map-state {
	fill: var(--vp-c-bg-soft);
	stroke: var(--vp-c-text-3);
	stroke-width: 0.8;
	stroke-linejoin: round;
	fill-rule: evenodd;
}

.us-map-state.nexus {
	fill: var(--vp-c-brand-1);
	stroke: var(--vp-c-brand-1);
}

.us-map-legend {
	display: flex;
	gap: 20px;
	margin-top: 10px;
	font-size: 13px;
	color: var(--vp-c-text-2);
}

.us-map-key {
	display: inline-block;
	width: 10px;
	height: 10px;
	margin-right: 6px;
	border-radius: 2px;
	background: var(--vp-c-bg-soft);
	border: 1px solid var(--vp-c-text-3);
	vertical-align: -1px;
}

.us-map-key.nexus {
	background: var(--vp-c-brand-1);
	border-color: var(--vp-c-brand-1);
}
</style>
