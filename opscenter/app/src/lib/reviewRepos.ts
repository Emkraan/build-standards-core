// The repos with their own Reviews tab beside platform and team: whatever the server is configured to list
// (`repo_reviews` in the reviews config), under its own label. Nothing is hardcoded, so a consumer's repos get their tabs.
export interface ReviewRepo {
  slug: string
  label: string
}

const RESERVED = ['platform', 'team', 'repos']

export function reviewRepos(repos?: { slug: string; label?: string }[] | null): ReviewRepo[] {
  return (repos || []).filter((r) => r.slug && !RESERVED.includes(r.slug)).map((r) => ({ slug: r.slug, label: r.label || r.slug }))
}
