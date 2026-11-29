import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Card, Steps, Spin, Alert, Tag, Typography, Space, Divider } from 'antd';
import {
  CheckCircleFilled, ClockCircleOutlined, LoadingOutlined,
  CloseCircleFilled, FileTextOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';

const { Title, Text, Paragraph } = Typography;

interface PipelineStep {
  key: string;
  label: string;
  status: 'pending' | 'in_progress' | 'completed' | 'cancelled' | string;
}

interface TrackPayload {
  order_number: number;
  customer_name: string | null;
  status: string;
  deliver_by_date: string | null;
  job_name: string | null;
  pipeline: PipelineStep[];
}

const statusToStep = (s: string): 'wait' | 'process' | 'finish' | 'error' => {
  switch (s) {
    case 'completed': return 'finish';
    case 'in_progress': return 'process';
    case 'cancelled': return 'error';
    default: return 'wait';
  }
};

const statusIcon = (s: string) => {
  switch (s) {
    case 'completed': return <CheckCircleFilled style={{ color: '#52c41a' }} />;
    case 'in_progress': return <LoadingOutlined style={{ color: '#1677ff' }} />;
    case 'cancelled': return <CloseCircleFilled style={{ color: '#ff4d4f' }} />;
    default: return <ClockCircleOutlined style={{ color: '#bfbfbf' }} />;
  }
};

const statusBadge = (status: string) => {
  const map: Record<string, { color: string; text: string }> = {
    draft: { color: 'default', text: 'Draft' },
    confirmed: { color: 'processing', text: 'In Production' },
    completed: { color: 'success', text: 'Delivered' },
    cancelled: { color: 'error', text: 'Cancelled' },
  };
  const m = map[status] || { color: 'default', text: status };
  return <Tag color={m.color} style={{ fontSize: 13, padding: '4px 12px', borderRadius: 12 }}>{m.text}</Tag>;
};

export default function OrderTrack() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<TrackPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const apiBase = (import.meta as any).env.VITE_API_URL || '/api';
        const res = await axios.get<TrackPayload>(`${apiBase}/public/track/${token}`);
        if (!cancelled) setData(res.data);
      } catch (e: any) {
        if (!cancelled) setError(e?.response?.data?.detail || 'Tracking link not found.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [token]);

  return (
    <div style={{
      minHeight: '100vh',
      background: 'linear-gradient(180deg, #f5f7fb 0%, #ffffff 100%)',
      padding: '24px 12px',
    }}>
      <div style={{ maxWidth: 640, margin: '0 auto' }}>
        {/* Header / brand */}
        <div style={{ textAlign: 'center', marginBottom: 20 }}>
          <Title level={3} style={{ margin: 0, color: '#1f2d3d' }}>Mrunal Printers</Title>
          <Text type="secondary" style={{ fontSize: 13 }}>Order Tracking</Text>
        </div>

        {loading && (
          <div style={{ textAlign: 'center', padding: 60 }}><Spin size="large" /></div>
        )}

        {!loading && error && (
          <Alert type="error" showIcon message="Unable to load order" description={error} />
        )}

        {!loading && data && (
          <>
            {/* Greeting */}
            <Card
              bordered={false}
              style={{
                borderRadius: 12,
                marginBottom: 16,
                background: 'linear-gradient(135deg, #1677ff 0%, #4096ff 100%)',
                color: '#fff',
              }}
              bodyStyle={{ padding: 20 }}
            >
              <Title level={4} style={{ color: '#fff', margin: 0 }}>
                Hello {data.customer_name || 'Customer'}!
              </Title>
              <Paragraph style={{ color: 'rgba(255,255,255,0.92)', marginTop: 8, marginBottom: 0, fontSize: 14 }}>
                Please find the status of your order <b>#{data.order_number}</b> below.
              </Paragraph>
            </Card>

            {/* Order summary */}
            <Card
              bordered={false}
              style={{ borderRadius: 12, marginBottom: 16, boxShadow: '0 1px 4px rgba(0,0,0,0.05)' }}
              bodyStyle={{ padding: 16 }}
            >
              <Space direction="vertical" size={6} style={{ width: '100%' }}>
                <Space style={{ justifyContent: 'space-between', width: '100%' }} wrap>
                  <Space>
                    <FileTextOutlined style={{ color: '#1677ff' }} />
                    <Text strong>Order #{data.order_number}</Text>
                  </Space>
                  {statusBadge(data.status)}
                </Space>
                {data.job_name && (
                  <Text type="secondary" style={{ fontSize: 13 }}>Job: {data.job_name}</Text>
                )}
                {data.deliver_by_date && (
                  <Text type="secondary" style={{ fontSize: 13 }}>
                    Expected delivery: {dayjs(data.deliver_by_date).format('DD MMM YYYY')}
                  </Text>
                )}
              </Space>
            </Card>

            {/* Pipeline */}
            <Card
              title={<Text strong>Order Progress</Text>}
              bordered={false}
              style={{ borderRadius: 12, boxShadow: '0 1px 4px rgba(0,0,0,0.05)' }}
              bodyStyle={{ padding: 16 }}
            >
              <Steps
                direction="vertical"
                size="small"
                current={data.pipeline.findIndex((s) => s.status === 'in_progress')}
                items={data.pipeline.map((s) => ({
                  title: s.label,
                  status: statusToStep(s.status),
                  icon: statusIcon(s.status),
                  description:
                    s.status === 'completed' ? <Text type="success">Done</Text>
                    : s.status === 'in_progress' ? <Text style={{ color: '#1677ff' }}>In Progress</Text>
                    : s.status === 'cancelled' ? <Text type="danger">Cancelled</Text>
                    : <Text type="secondary">Pending</Text>,
                }))}
              />
            </Card>

            <Divider />
            <div style={{ textAlign: 'center', color: '#8c8c8c', fontSize: 12 }}>
              For any queries, please contact Mrunal Printers.
            </div>
          </>
        )}
      </div>
    </div>
  );
}
