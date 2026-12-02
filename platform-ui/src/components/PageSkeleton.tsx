

export function PageSkeleton({ panels = 2 }: { panels?: number }) {
  return (
    <div className="page skeleton-page" aria-busy="true" aria-live="polite">
      <div className="skeleton-block skeleton-title" />
      <div className="skeleton-block skeleton-line" />
      <div className="skeleton-grid">
        {Array.from({ length: panels }, (_, index) => (
          <div className="skeleton-block skeleton-panel tall" key={index} />
        ))}
      </div>
    </div>
  )
}
