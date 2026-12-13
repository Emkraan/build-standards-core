// What a run on the Builds page is called when the server named it differently from its pipeline. A run on the default branch can carry
// another name than the same workflow on a branch (a production apply against a trial), so the page shows the name only when it differs.
// A missing or blank label, or one equal to the pipeline's, shows nothing and never an invented name.

export function runLabelText(runLabel: string | null | undefined, pipelineLabel: string): string | null {
  const l = typeof runLabel === 'string' ? runLabel.trim() : ''
  return l && l !== pipelineLabel ? l : null
}
