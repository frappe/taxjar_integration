import type MarkdownIt from 'markdown-it'

// The docs of each branch link to the files of that branch: the live site is
// built from version-16, and a pull request preview from the base branch of the
// pull request. The workflows set DOCS_REPO_BRANCH. A local build uses develop.
export const repoBranch = process.env.DOCS_REPO_BRANCH || 'develop'

const repoUrl = 'https://github.com/frappe/taxjar_integration'

// The GitHub page of a file in the repository, on the branch of this build.
export function repoFileUrl(file: string): string {
	return `${repoUrl}/blob/${repoBranch}/${file}`
}

// A Markdown link written as [text](repo:AGENTS.md#section) becomes the GitHub
// page of that file on the branch of this build.
export function repoLinks(md: MarkdownIt) {
	md.core.ruler.after('inline', 'repo-links', (state) => {
		for (const block of state.tokens) {
			for (const token of block.children || []) {
				if (token.type !== 'link_open') continue
				const href = token.attrGet('href')
				if (href?.startsWith('repo:')) token.attrSet('href', repoFileUrl(href.slice('repo:'.length)))
			}
		}
	})
}
