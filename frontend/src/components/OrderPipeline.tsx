import { useMemo } from 'react';
import { Tag, Tooltip, Typography } from 'antd';
import {
  InboxOutlined,
  CheckCircleOutlined,
  FileAddOutlined,
  ToolOutlined,
  PrinterOutlined,
  HighlightOutlined,
  ScissorOutlined,
  SafetyCertificateOutlined,
  GiftOutlined,
  CarOutlined,
  HomeOutlined,
  CheckOutlined,
  LoadingOutlined,
  CloseOutlined,
} from '@ant-design/icons';
import type { Order, PrintJob } from '../types';

interface Props {
  order: Order;
  job?: PrintJob | null;
}

interface Stage {
  key: string;
  label: string;
  sublabel?: string;
  icon: React.ReactNode;
}

const STAGES: Stage[] = [
  { key: 'received', label: 'Order Received', sublabel: 'Order entered into the system', icon: <InboxOutlined /> },
  { key: 'confirmed', label: 'Order Confirmed', sublabel: 'Approved and queued for production', icon: <CheckCircleOutlined /> },
  { key: 'job_created', label: 'Job Card Created', sublabel: 'Production scheduled', icon: <FileAddOutlined /> },
  { key: 'pre_press', label: 'Pre-Press', sublabel: 'CTP / Plate making', icon: <ToolOutlined /> },
  { key: 'printing', label: 'Printing', sublabel: 'Press run in progress', icon: <PrinterOutlined /> },
  { key: 'post_press', label: 'Post-Press', sublabel: 'UV / Coating / Lamination', icon: <HighlightOutlined /> },
  { key: 'cutting', label: 'Cutting / Punching', sublabel: 'Final size and shape', icon: <ScissorOutlined /> },
  { key: 'qc', label: 'Quality Check', sublabel: 'Inspection and approval', icon: <SafetyCertificateOutlined /> },
  { key: 'packing', label: 'Packing', sublabel: 'Boxed for dispatch', icon: <GiftOutlined /> },
  { key: 'dispatched', label: 'Dispatched', sublabel: 'Out for delivery', icon: <CarOutlined /> },
  { key: 'delivered', label: 'Delivered', sublabel: 'Order completed', icon: <HomeOutlined /> },
];

function deriveCurrentIndex(order: Order, job?: PrintJob | null): number {
  if (order.status === 'cancelled') return -1;
  if (order.status === 'completed') return STAGES.length - 1;

  if (job) {
    // Overall job status takes precedence over per-section flags. Without
    // this, a stale section marked 'in_progress' on a printed/delivered job
    // would freeze the pipeline mid-flow.
    if (job.status === 'delivered') return 10;
    if (job.status === 'printed') return 9;
    if (job.status === 'cancelled') return -1;

    // Pipeline stage indices: 4=printing, 5=post_press(uv/coating), 6=cutting(punching/final),
    // 7=qc, 8=packing, 9=dispatched, 10=delivered.
    type StatusKey =
      | 'printing_status'
      | 'uv_status'
      | 'lamination_status'
      | 'aqua_status'
      | 'coating_status'
      | 'punching_status'
      | 'pasting_status'
      | 'slitting_status'
      | 'final_cutting_status'
      | 'packing_status'
      | 'transport_status';
    const sectionToIdx: { key: StatusKey; idx: number }[] = [
      { key: 'transport_status', idx: 9 },
      { key: 'packing_status', idx: 8 },
      { key: 'final_cutting_status', idx: 6 },
      { key: 'pasting_status', idx: 6 },
      { key: 'punching_status', idx: 6 },
      { key: 'coating_status', idx: 5 },
      { key: 'slitting_status', idx: 5 },
      { key: 'aqua_status', idx: 5 },
      { key: 'lamination_status', idx: 5 },
      { key: 'uv_status', idx: 5 },
      { key: 'printing_status', idx: 4 },
    ];
    const j = job as unknown as Record<string, string | undefined>;
    const inProgress = sectionToIdx.find((s) => j[s.key] === 'in_progress');
    if (inProgress) return inProgress.idx;
    // No section in progress — fall back to highest completed section + 1 lookahead.
    const lastCompleted = [...sectionToIdx]
      .reverse()
      .find((s) => j[s.key] === 'completed');
    if (lastCompleted) {
      // 'Delivered' (idx 10) only triggers when job.status === 'delivered'
      // (handled above). Cap at 'Dispatched' (idx 9).
      return Math.min(lastCompleted.idx + 1, 9);
    }

    if (job.status === 'in_production') {
      if (job.final_qty) return 6;
      if (job.coating_qty || job.uv_qty) return 5;
      if (job.printing_net_qty) return 4;
      if (job.plate_quantity || job.ctp_plate_type) return 3;
      return 2;
    }
    if (job.status === 'created') return 2;
  }

  if (order.status === 'confirmed') return 1;
  return 0;
}

export default function OrderPipeline({ order, job }: Props) {
  const currentIndex = useMemo(() => deriveCurrentIndex(order, job), [order, job]);
  const cancelled = order.status === 'cancelled';
  // When fully delivered, ALL stages (including the final "Delivered" one)
  // must render as done — not as "in progress".
  const fullyDelivered =
    !cancelled && (order.status === 'completed' || job?.status === 'delivered');

  return (
    <div className="bv-pipeline-v">
      <style>{`
        @keyframes bv-soft-pulse {
          0%, 100% { box-shadow: 0 0 0 0 rgba(24, 144, 255, 0.35); }
          50%      { box-shadow: 0 0 0 10px rgba(24, 144, 255, 0); }
        }
        @keyframes bv-flow-down {
          0%   { background-position: 0 0; }
          100% { background-position: 0 24px; }
        }
        .bv-pipeline-v { padding: 8px 4px 4px; }
        .bv-pipeline-header {
          display: flex; align-items: center; gap: 10px;
          margin-bottom: 18px;
        }
        .bv-pipeline-row {
          display: grid;
          grid-template-columns: 56px 1fr;
          align-items: stretch;
          column-gap: 14px;
        }
        .bv-pipeline-rail {
          position: relative;
          display: flex;
          flex-direction: column;
          align-items: center;
        }
        .bv-pipeline-rail .bv-icon {
          position: relative;
          z-index: 2;
          width: 36px; height: 36px;
          border-radius: 50%;
          display: flex; align-items: center; justify-content: center;
          font-size: 15px;
          background: #ffffff;
          color: #bfbfbf;
          border: 1.5px solid #e4e4e4;
          transition: all 0.3s ease;
          flex-shrink: 0;
        }
        .bv-pipeline-rail .bv-connector {
          width: 2px;
          flex: 1 1 auto;
          min-height: 22px;
          margin-top: 2px;
          margin-bottom: 2px;
          background: #ececec;
          border-radius: 1px;
        }
        .bv-pipeline-row.done .bv-icon {
          background: #f6ffed;
          color: #389e0d;
          border-color: #95de64;
        }
        .bv-pipeline-row.done .bv-connector { background: #95de64; }
        .bv-pipeline-row.current .bv-icon {
          background: #ffffff;
          color: #1890ff;
          border-color: #1890ff;
          animation: bv-soft-pulse 2.4s ease-in-out infinite;
        }
        .bv-pipeline-row.current .bv-connector {
          background: repeating-linear-gradient(
            to bottom,
            #1890ff 0,
            #1890ff 6px,
            transparent 6px,
            transparent 12px
          );
          background-size: 2px 24px;
          animation: bv-flow-down 1.4s linear infinite;
        }
        .bv-pipeline-row.cancelled .bv-icon {
          background: #fff1f0;
          color: #ff4d4f;
          border-color: #ff4d4f;
        }
        .bv-pipeline-row.last .bv-connector { display: none; }
        .bv-pipeline-content { padding: 4px 0 18px; min-width: 0; }
        .bv-pipeline-row.last .bv-pipeline-content { padding-bottom: 0; }
        .bv-pipeline-label {
          font-size: 14px;
          font-weight: 600;
          color: #262626;
          line-height: 1.3;
          display: flex; align-items: center; gap: 8px;
          flex-wrap: wrap;
        }
        .bv-pipeline-row.done .bv-pipeline-label { color: #389e0d; }
        .bv-pipeline-row.current .bv-pipeline-label { color: #1890ff; }
        .bv-pipeline-row.pending .bv-pipeline-label { color: #8c8c8c; font-weight: 500; }
        .bv-pipeline-sub {
          font-size: 12px;
          color: #8c8c8c;
          margin-top: 2px;
          line-height: 1.4;
        }
        .bv-status-chip {
          font-size: 11px;
          padding: 1px 8px;
          border-radius: 10px;
          font-weight: 500;
        }
        .bv-status-chip.done { background: #f6ffed; color: #389e0d; border: 1px solid #b7eb8f; }
        .bv-status-chip.current { background: #e6f7ff; color: #1890ff; border: 1px solid #91d5ff; }
        .bv-status-chip.pending { background: #fafafa; color: #8c8c8c; border: 1px solid #ececec; }
      `}</style>

      <div className="bv-pipeline-header">
        <Typography.Text strong style={{ fontSize: 15 }}>Order Progress</Typography.Text>
        {cancelled ? (
          <Tag color="red">Cancelled</Tag>
        ) : currentIndex === STAGES.length - 1 ? (
          <Tag color="green">Delivered</Tag>
        ) : (
          <Tag color="blue">{STAGES[Math.max(0, currentIndex)].label}</Tag>
        )}
      </div>

      {STAGES.map((stage, idx) => {
        const isLast = idx === STAGES.length - 1;
        const isDone = !cancelled && (fullyDelivered ? true : idx < currentIndex);
        const isCurrent = !cancelled && !fullyDelivered && idx === currentIndex;
        const isPending = !cancelled && !fullyDelivered && idx > currentIndex;
        const isCancelledRow = cancelled && idx === 0;
        const stateClass = isCancelledRow
          ? 'cancelled'
          : isCurrent
          ? 'current'
          : isDone
          ? 'done'
          : 'pending';

        const chip = isDone ? (
          <span className="bv-status-chip done">
            <CheckOutlined style={{ fontSize: 10, marginRight: 4 }} />
            Completed
          </span>
        ) : isCurrent ? (
          <span className="bv-status-chip current">
            <LoadingOutlined style={{ fontSize: 10, marginRight: 4 }} spin />
            In progress
          </span>
        ) : isCancelledRow ? (
          <span className="bv-status-chip" style={{ background: '#fff1f0', color: '#ff4d4f', border: '1px solid #ffa39e' }}>
            <CloseOutlined style={{ fontSize: 10, marginRight: 4 }} />
            Cancelled
          </span>
        ) : (
          <span className="bv-status-chip pending">Pending</span>
        );

        return (
          <Tooltip
            key={stage.key}
            placement="right"
            title={
              <div>
                <div style={{ fontWeight: 600 }}>{stage.label}</div>
                {stage.sublabel && <div style={{ fontSize: 12 }}>{stage.sublabel}</div>}
              </div>
            }
          >
            <div className={`bv-pipeline-row ${stateClass} ${isLast ? 'last' : ''} ${isPending ? 'pending' : ''}`}>
              <div className="bv-pipeline-rail">
                <div className="bv-icon">{stage.icon}</div>
                {!isLast && <div className="bv-connector" />}
              </div>
              <div className="bv-pipeline-content">
                <div className="bv-pipeline-label">
                  <span>{stage.label}</span>
                  {chip}
                </div>
                {stage.sublabel && <div className="bv-pipeline-sub">{stage.sublabel}</div>}
              </div>
            </div>
          </Tooltip>
        );
      })}

      {!job && order.status !== 'cancelled' && order.status !== 'completed' && (
        <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 8 }}>
          A job card has not yet been created for this order.
        </Typography.Text>
      )}
    </div>
  );
}
