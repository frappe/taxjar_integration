<script setup lang="ts">
// The cases of an exemption check, as cards with an icon and the result.
// kind="customer": the customer exemption check; kind="product": the product
// exemption check. Icons: Lucide (ISC license), in the text colour, so they
// work in the light and the dark theme.
const props = defineProps<{ kind: 'customer' | 'product' }>()

const shirt = [
	'M20.38 3.46 16 2a4 4 0 0 1-8 0L3.62 3.46a2 2 0 0 0-1.34 2.23l.58 3.47a1 1 0 0 0 .99.84H6v10c0 1.1.9 2 2 2h8a2 2 0 0 0 2-2V10h2.15a1 1 0 0 0 .99-.84l.58-3.47a2 2 0 0 0-1.34-2.23z',
]

const product = [
	{ label: 'Clothing in California', result: 'Tax charged', taxed: true, paths: shirt },
	{ label: 'Clothing in New Jersey', result: 'No tax', taxed: false, paths: shirt },
]

const customer = [
	{
		label: 'Taxable customer',
		result: 'Tax charged',
		taxed: true,
		paths: ['M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2', 'M12 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8'],
	},
	{
		label: 'Exempt customer',
		result: 'No tax',
		taxed: false,
		paths: ['M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2', 'M9 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8', 'm16 11 2 2 4-4'],
	},
	{
		label: 'Exempt sale',
		result: 'No tax',
		taxed: false,
		paths: ['M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z', 'm9 11 2 2 4-4'],
	},
]

const cards = props.kind === 'product' ? product : customer
</script>

<template>
	<ul class="exemption-cards" :style="{ gridTemplateColumns: `repeat(${cards.length}, 1fr)` }">
		<li v-for="card in cards" :key="card.label" class="exemption-card">
			<span class="exemption-icon" aria-hidden="true">
				<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
					<path v-for="(d, i) in card.paths" :key="i" :d="d" />
				</svg>
			</span>
			<span class="exemption-label">{{ card.label }}</span>
			<span class="exemption-result" :class="{ taxed: card.taxed }">{{ card.result }}</span>
		</li>
	</ul>
</template>

<style scoped>
.exemption-cards {
	display: grid;
	grid-template-columns: repeat(3, 1fr);
	gap: 12px;
	margin: 16px 0;
	padding: 0;
	list-style: none;
}

.exemption-card {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 10px;
	margin: 0;
	padding: 16px 12px;
	border: 1px solid var(--vp-c-divider);
	border-radius: 12px;
	background: var(--vp-c-bg-soft);
	text-align: center;
}

.exemption-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 44px;
	height: 44px;
	border-radius: 50%;
	background: var(--vp-c-bg);
	color: var(--vp-c-text-1);
}

.exemption-icon svg {
	width: 22px;
	height: 22px;
}

.exemption-label {
	flex: 1;
	font-size: 13px;
	line-height: 1.4;
	color: var(--vp-c-text-1);
}

.exemption-result {
	padding: 2px 10px;
	border-radius: 10px;
	font-size: 12px;
	font-weight: 500;
	background: var(--vp-c-default-soft);
	color: var(--vp-c-text-2);
}

.exemption-result.taxed {
	background: var(--vp-c-brand-soft);
	color: var(--vp-c-brand-1);
}

@media (max-width: 640px) {
	.exemption-cards {
		grid-template-columns: 1fr !important;
	}
}
</style>
