import { lazy, Suspense, useState } from 'react';
import { useLocation } from 'react-router-dom';
import SectionLink from '../common/components/SectionLink';
import ExplanationPopover from './ExplanationPopover';
import { formatValue } from './format';
import Heatmap from './Heatmap';
import { BalanceBar } from './MetricTable';
import MetricTable from './MetricTable';
import { anchorId, sectionLink } from './timeWindow';
import type { Metric, StatMetric, TableMetric } from './types';

// Recharts is only downloaded when a page has a chart
const MetricChart = lazy(() => import('./MetricChart'));

function Title({ metric }: { metric: Metric }) {
  const anchor = anchorId(metric.id);
  return (
    <h3 className="analytics-metric-title">
      {metric.title}
      <ExplanationPopover title={metric.title} explanation={metric.explanation} />
      {/* The copied link keeps the time window */}
      <SectionLink anchor={anchor} title={metric.title} getUrl={() => sectionLink(anchor)} />
    </h3>
  );
}

export function StatCard({ metric }: { metric: StatMetric }) {
  return (
    <div className="analytics-stat" id={anchorId(metric.id)}>
      <Title metric={metric} />
      <div className="analytics-stat-value">
        {metric.format === 'points' && typeof metric.value === 'number' ? (
          <BalanceBar value={metric.value} />
        ) : (
          formatValue(metric.value, metric.format)
        )}
      </div>
      {metric.note && <div className="analytics-stat-note">{metric.note}</div>}
    </div>
  );
}

// A table hidden behind a "Show" button until it's expanded.
function CollapsedTable({ metric }: { metric: TableMetric }) {
  const { hash } = useLocation();
  // A link to this section opens it
  const [open, setOpen] = useState(hash === `#${anchorId(metric.id)}`);
  const count = metric.rows.length;
  if (count === 0) return <p className="analytics-empty">None in this time window.</p>;
  return (
    <>
      <button
        type="button"
        className="btn-secondary btn-small"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? 'Hide' : `Show all ${count}`}
      </button>
      {open && (
        <MetricTable columns={metric.columns} rows={metric.rows} top={metric.top} label={metric.title} />
      )}
    </>
  );
}

// One metric of any kind except stats, which StatCard shows.
export default function MetricView({ metric }: { metric: Metric }) {
  if (metric.kind === 'stat') return <StatCard metric={metric} />;
  return (
    <section className="analytics-metric" id={anchorId(metric.id)}>
      <Title metric={metric} />
      {metric.kind === 'table' && metric.collapsed && <CollapsedTable metric={metric} />}
      {metric.kind === 'table' && !metric.collapsed && (
        <MetricTable columns={metric.columns} rows={metric.rows} top={metric.top} label={metric.title} />
      )}
      {metric.kind === 'series' && (
        <Suspense fallback={<p className="analytics-empty">Loading chart…</p>}>
          <MetricChart metric={metric} />
        </Suspense>
      )}
      {metric.kind === 'heatmap' && <Heatmap metric={metric} />}
    </section>
  );
}
