import { Card, Col, Row, Typography, Statistic, Steps, Button, Space, Alert, Tag } from 'antd';
import {
  ShoppingOutlined,
  ExperimentOutlined,
  ShopOutlined,
  ArrowRightOutlined,
  FileAddOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { flowSummaryApi } from '../api.endpoints';
import { useFlowRole, ROLE_LABELS } from '../FlowContext';
import type { FlowRole } from '../types';

export default function FlowHome() {
  const navigate = useNavigate();
  const { role, setRole } = useFlowRole();
  const { data } = useQuery({ queryKey: ['flow-summary'], queryFn: flowSummaryApi.get });

  const go = (r: FlowRole, path: string) => {
    setRole(r);
    navigate(path);
  };

  return (
    <div>
      <Typography.Title level={3} style={{ marginBottom: 4 }}>
        Order Flow <Tag color="purple">Prototype</Tag>
      </Typography.Title>
      <Typography.Paragraph type="secondary">
        A job moves through three departments. Switch the role in the header to see the
        same job from each department's side — you are currently acting as{' '}
        <b>{ROLE_LABELS[role]}</b>.
      </Typography.Paragraph>

      <Card style={{ marginBottom: 24 }}>
        <Steps
          responsive
          current={-1}
          items={[
            {
              title: 'Sales',
              description: 'Captures the enquiry — customer, job, size and quantity.',
              icon: <ShoppingOutlined />,
            },
            {
              title: 'Production Planning',
              description: 'Works out the inventory needed, substitutes what is short, and approves.',
              icon: <ExperimentOutlined />,
            },
            {
              title: 'Purchasing',
              description: 'Sources the shortfalls and reports when they will land.',
              icon: <ShopOutlined />,
            },
            {
              title: 'Print Job',
              description: 'Created once every material is on the shelf.',
              icon: <FileAddOutlined />,
            },
          ]}
        />
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} md={8}>
          <Card
            title={<Space><ShoppingOutlined /> Sales</Space>}
            extra={
              <Button type="link" onClick={() => go('sales', '/flow/sales')}>
                Open <ArrowRightOutlined />
              </Button>
            }
          >
            <Row gutter={8}>
              <Col span={8}><Statistic title="Total" value={data?.sales.total ?? 0} /></Col>
              <Col span={8}><Statistic title="Open" value={data?.sales.submitted ?? 0} valueStyle={{ color: '#1677ff' }} /></Col>
              <Col span={8}><Statistic title="Approved" value={data?.sales.approved ?? 0} valueStyle={{ color: '#389e0d' }} /></Col>
            </Row>
          </Card>
        </Col>

        <Col xs={24} md={8}>
          <Card
            title={<Space><ExperimentOutlined /> Production Planning</Space>}
            extra={
              <Button type="link" onClick={() => go('production_planning', '/flow/planning')}>
                Open <ArrowRightOutlined />
              </Button>
            }
          >
            <Row gutter={8}>
              <Col span={8}><Statistic title="To review" value={data?.production_planning.awaiting_review ?? 0} valueStyle={{ color: '#d46b08' }} /></Col>
              <Col span={8}><Statistic title="Ready" value={data?.production_planning.ready_for_job ?? 0} valueStyle={{ color: '#389e0d' }} /></Col>
              <Col span={8}><Statistic title="Jobs made" value={data?.production_planning.jobs_created ?? 0} /></Col>
            </Row>
          </Card>
        </Col>

        <Col xs={24} md={8}>
          <Card
            title={<Space><ShopOutlined /> Purchasing</Space>}
            extra={
              <Button type="link" onClick={() => go('purchasing', '/flow/purchasing')}>
                Open <ArrowRightOutlined />
              </Button>
            }
          >
            <Row gutter={8}>
              <Col span={8}><Statistic title="Open" value={data?.purchasing.open ?? 0} valueStyle={{ color: '#cf1322' }} /></Col>
              <Col span={8}><Statistic title="Ordered" value={data?.purchasing.ordered ?? 0} valueStyle={{ color: '#08979c' }} /></Col>
              <Col span={8}><Statistic title="Received" value={data?.purchasing.received ?? 0} valueStyle={{ color: '#389e0d' }} /></Col>
            </Row>
          </Card>
        </Col>
      </Row>

      <Alert
        style={{ marginTop: 24 }}
        type="info"
        showIcon
        message="This runs alongside the existing portal"
        description={
          <>
            Enquiries, material requirements and purchase requests live in their own tables, so
            nothing here disturbs the current system. Raw-material stock is the real stock, and
            approving an enquiry creates a genuine Order — the print job it produces shows up in
            the main portal exactly like any other.
          </>
        }
      />
    </div>
  );
}
