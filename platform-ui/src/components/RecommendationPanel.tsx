import { actionLabelKey } from '../lib/incident'
import type { JudgedDetail } from '../types'
import type { Labeler } from '../types'
import type { RecommendationStep } from '../types'
import { CheckCircle2 } from 'lucide-react'
import { Clipboard } from 'lucide-react'
import { Sparkles } from 'lucide-react'

export function RecommendationPanel({ labels, judged, steps }: { labels: Labeler; judged: JudgedDetail | null; steps: RecommendationStep[] }) {
  const reason = typeof judged?.reason === 'string' && judged.reason.trim() ? judged.reason : labels.text('incident.aiNoReason')

  return (
    <section className="recommendation-panel" aria-label={labels.text('incident.recommendedHandling')}>
      <div className="recommendation-heading">
        <span className="section-kicker">{labels.node('incident.recommendedHandling')}</span>
        <div className="assessment-score compact">
          <Sparkles size={18} />
          <strong>{judged ? labels.node(actionLabelKey(judged.action)) : labels.node('incident.recommendationNoJudgment')}</strong>
        </div>
      </div>
      <div className="recommendation-body">
        <div>
          <strong>{labels.node('incident.recommendedReason')}</strong>
          <p>{judged ? reason : labels.node('incident.aiNoJudgment')}</p>
        </div>
        <div>
          <strong>{labels.node('incident.nextSteps')}</strong>
          <ul>
            {steps.map((step) => (
              <li key={step.text}>
                <CheckCircle2 size={15} />
                <div>
                  <span>{step.text}</span>
                  {step.commands.length > 0 ? (
                    <div className="recommendation-commands">
                      {step.commands.map((command) => (
                        <div className="command-row" key={command}>
                          <code>{command}</code>
                          <button
                            className="icon-button mini"
                            type="button"
                            aria-label={labels.text('incident.copyCommand')}
                            title={labels.text('incident.copyCommand')}
                            onClick={() => void navigator.clipboard?.writeText(command)}
                          >
                            <Clipboard size={14} />
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
