import { useState } from 'react';
import { Card, Table, Button, Typography, Row, Col, Tag, Modal, Form, InputNumber, Input, DatePicker, Select, message, Progress, Statistic } from 'antd';
import { PlusOutlined, ExperimentOutlined, WarningOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { inventoryApi } from '../../api/inventory';
import { useAuth } from '../../context/AuthContext';
import type { Material, MaterialPurchase, MaterialDistribution, StockMovementKind } from '../../types';
import dayjs from 'dayjs';
import { notifyMissingFields } from '../../utils/formValidation';

const MOVEMENT_LABELS: Record<StockMovementKind, string> = {
  opening: 'Opening balance',
  purchase: 'Purchase',
  po_receipt: 'PO received',
  po_reversal: 'PO reversed',
  sale_issue: 'Sales order',
  sale_return: 'Sales order cancelled',
  job_issue: 'Issued to job',
  job_return: 'Returned from job',
  adjustment: 'Adjustment',
};

export default function Inventory() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canManage = can('inventory.manage');
  const showMoney = can('financials.view');
  const canCost = can('financials.manage');
  const [purchaseModal, setPurchaseModal] = useState<Material | null>(null);
  const [adjustModal, setAdjustModal] = useState<Material | null>(null);
  const [detailModal, setDetailModal] = useState<number | null>(null);
  const [addModal, setAddModal] = useState(false);
  const [purchaseForm] = Form.useForm();
  const [adjustForm] = Form.useForm();
  const [addForm] = Form.useForm();

  const { data: materials, isLoading } = useQuery({
    queryKey: ['materials'],
    queryFn: inventoryApi.list,
  });

  const { data: distribution } = useQuery({
    queryKey: ['materials-distribution'],
    queryFn: inventoryApi.distribution,
  });

  const { data: detail } = useQuery({
    queryKey: ['material-detail', detailModal],
    queryFn: () => inventoryApi.get(detailModal!),
    enabled: detailModal !== null,
  });

  const [movementPage, setMovementPage] = useState(1);
  const { data: movements, isFetching: movementsLoading } = useQuery({
    queryKey: ['material-movements', detailModal, movementPage],
    queryFn: () => inventoryApi.movements(detailModal!, { page: movementPage, page_size: 10 }),
    enabled: detailModal !== null,
  });

  const refreshStock = () => {
    queryClient.invalidateQueries({ queryKey: ['materials'] });
    queryClient.invalidateQueries({ queryKey: ['materials-distribution'] });
    queryClient.invalidateQueries({ queryKey: ['material-detail'] });
    queryClient.invalidateQueries({ queryKey: ['material-movements'] });
  };
  const showError = (e: any) => message.error(e.response?.data?.detail || 'Failed');

  const purchaseMut = useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) =>
      inventoryApi.purchase(id, { ...data, purchase_date: data.purchase_date.toISOString() }),
    onSuccess: () => {
      message.success('Purchase recorded');
      setPurchaseModal(null);
      purchaseForm.resetFields();
      refreshStock();
    },
    onError: showError,
  });

  const adjustMut = useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) => inventoryApi.adjust(id, data),
    onSuccess: () => {
      message.success('Stock adjusted');
      setAdjustModal(null);
      adjustForm.resetFields();
      refreshStock();
    },
    onError: showError,
  });

  const addMut = useMutation({
    mutationFn: (data: any) => inventoryApi.create(data),
    onSuccess: () => {
      message.success('Material added');
      setAddModal(false);
      addForm.resetFields();
      refreshStock();
    },
    onError: showError,
  });

  // Distribution summary totals
  const totalAvailable = distribution?.reduce((s, d) => s + d.current_stock, 0) || 0;
  const totalAssigned = distribution?.reduce((s, d) => s + d.assigned, 0) || 0;
  const totalUsed = distribution?.reduce((s, d) => s + d.used, 0) || 0;

  const columns = [
    {
      title: 'Material',
      dataIndex: 'name',
      key: 'name',
      render: (name: string, r: Material) => (
        <Button type="link" onClick={() => { setMovementPage(1); setDetailModal(r.id); }} style={{ padding: 0, fontWeight: 500 }}>
          {name}
        </Button>
      ),
    },
    { title: 'Unit', dataIndex: 'unit', width: 80 },
    {
      title: 'Available',
      dataIndex: 'current_stock',
      width: 140,
      render: (v: number, r: Material) => (
        <span style={{ color: r.is_low_stock ? '#ff4d4f' : '#141414', fontWeight: 600 }}>
          {v.toFixed(2)} {r.unit}
          {r.is_low_stock && <WarningOutlined style={{ color: '#ff4d4f', marginLeft: 4 }} />}
        </span>
      ),
    },
    {
      title: 'Assigned',
      key: 'assigned',
      width: 120,
      render: (_: unknown, r: Material) => {
        const dist = distribution?.find((d) => d.id === r.id);
        const val = dist?.assigned || 0;
        return val > 0 ? <Tag color="blue">{val.toFixed(2)} {r.unit}</Tag> : <span style={{ color: '#bfbfbf' }}>—</span>;
      },
    },
    {
      title: 'Used',
      key: 'used',
      width: 120,
      render: (_: unknown, r: Material) => {
        const dist = distribution?.find((d) => d.id === r.id);
        const val = dist?.used || 0;
        return val > 0 ? <Tag color="green">{val.toFixed(2)} {r.unit}</Tag> : <span style={{ color: '#bfbfbf' }}>—</span>;
      },
    },
    {
      title: 'Stock Level',
      key: 'level',
      width: 200,
      render: (_: unknown, r: Material) => {
        const pct = Math.min(100, (r.current_stock / Math.max(r.low_stock_threshold * 5, 1)) * 100);
        const color = r.is_low_stock ? '#ff4d4f' : pct < 40 ? '#faad14' : '#52c41a';
        return <Progress percent={Math.round(pct)} strokeColor={color} size="small" />;
      },
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 200,
      render: (_: unknown, r: Material) => canManage && (
        <span style={{ display: 'flex', gap: 4 }}>
          <Button size="small" type="primary" icon={<PlusOutlined />} onClick={() => { setPurchaseModal(r); purchaseForm.resetFields(); }}>
            Purchase
          </Button>
          <Button size="small" onClick={() => { setAdjustModal(r); adjustForm.resetFields(); }}>
            Adjust
          </Button>
        </span>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Inventory</Typography.Title>
        {canManage && (
        <Button type="primary" icon={<PlusOutlined />} onClick={() => { setAddModal(true); addForm.resetFields(); }}>
          Add Material
        </Button>
        )}
      </div>

      {/* Distribution Summary */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="Available (Unassigned)" value={totalAvailable} precision={2} valueStyle={{ color: '#52c41a' }} suffix="units" />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="Assigned (In Active Jobs)" value={totalAssigned} precision={2} valueStyle={{ color: '#1677ff' }} suffix="units" />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="Used (Printed Jobs)" value={totalUsed} precision={2} valueStyle={{ color: '#8c8c8c' }} suffix="units" />
          </Card>
        </Col>
      </Row>

      {/* Per-material distribution */}
      {distribution && distribution.length > 0 && (
        <Card title="Material Distribution" style={{ marginBottom: 24 }} bodyStyle={{ padding: '12px 24px' }}>
          {distribution.filter((d) => d.assigned > 0 || d.used > 0 || d.current_stock > 0).map((d) => {
            const total = d.current_stock + d.assigned + d.used;
            if (total === 0) return null;
            const availPct = (d.current_stock / total) * 100;
            const assignedPct = (d.assigned / total) * 100;
            const usedPct = (d.used / total) * 100;
            return (
              <div key={d.id} style={{ marginBottom: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <span style={{ fontWeight: 500 }}>{d.name}</span>
                  <span style={{ color: '#8c8c8c', fontSize: 12 }}>
                    Available: {d.current_stock.toFixed(1)} | Assigned: {d.assigned.toFixed(1)} | Used: {d.used.toFixed(1)} {d.unit}
                  </span>
                </div>
                <div style={{ display: 'flex', height: 12, borderRadius: 6, overflow: 'hidden', background: '#f0f0f0' }}>
                  {availPct > 0 && <div style={{ width: `${availPct}%`, background: '#52c41a' }} />}
                  {assignedPct > 0 && <div style={{ width: `${assignedPct}%`, background: '#1677ff' }} />}
                  {usedPct > 0 && <div style={{ width: `${usedPct}%`, background: '#bfbfbf' }} />}
                </div>
              </div>
            );
          })}
          <div style={{ display: 'flex', gap: 16, marginTop: 8, fontSize: 12, color: '#8c8c8c' }}>
            <span><span style={{ display: 'inline-block', width: 10, height: 10, background: '#52c41a', borderRadius: 2, marginRight: 4 }} />Available</span>
            <span><span style={{ display: 'inline-block', width: 10, height: 10, background: '#1677ff', borderRadius: 2, marginRight: 4 }} />Assigned</span>
            <span><span style={{ display: 'inline-block', width: 10, height: 10, background: '#bfbfbf', borderRadius: 2, marginRight: 4 }} />Used</span>
          </div>
        </Card>
      )}

      {/* Low stock warnings */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        {materials?.filter((m) => m.is_low_stock).map((m) => (
          <Col key={m.id} xs={24} sm={12} md={8} lg={6}>
            <Card style={{ borderColor: '#ff4d4f', borderWidth: 2 }}>
              <Statistic
                title={<span><WarningOutlined style={{ color: '#ff4d4f' }} /> {m.name}</span>}
                value={m.current_stock}
                precision={2}
                suffix={m.unit}
                valueStyle={{ color: '#ff4d4f' }}
              />
              <div style={{ color: '#8c8c8c', fontSize: 12 }}>Threshold: {m.low_stock_threshold} {m.unit}</div>
            </Card>
          </Col>
        )) || []}
      </Row>

      <Card bodyStyle={{ padding: 0 }}>
        <Table
          dataSource={materials || []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          scroll={{ x: 900 }}
          pagination={false}
        />
      </Card>

      {/* Add Material Modal */}
      <Modal
        title="Add New Inventory Item"
        open={addModal}
        onCancel={() => setAddModal(false)}
        onOk={() => addForm.submit()}
        confirmLoading={addMut.isPending}
      >
        <Form form={addForm} layout="vertical" onFinish={(v) => addMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Form.Item name="name" label="Material Name" rules={[{ required: true }]}>
            <Input placeholder="e.g. Duplex, Film, Gum" />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="unit" label="Unit" rules={[{ required: true }]}>
                <Select placeholder="Select unit" options={[
                  { label: 'Kg', value: 'Kg' },
                  { label: 'Litre', value: 'Litre' },
                  { label: 'Sheets', value: 'Sheets' },
                  { label: 'Plates', value: 'Plates' },
                  { label: 'Pcs', value: 'Pcs' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="current_stock" label="Opening Stock">
                <InputNumber min={0} precision={2} style={{ width: '100%' }} placeholder="0" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="low_stock_threshold" label="Low Stock Threshold">
                <InputNumber min={0} precision={2} style={{ width: '100%' }} placeholder="0" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="consumption_rate" label="Yield Rate (sheets/unit)">
                <InputNumber min={0} precision={2} style={{ width: '100%' }} placeholder="Optional" />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      {/* Purchase Modal */}
      <Modal
        title={`Record Purchase — ${purchaseModal?.name}`}
        open={!!purchaseModal}
        onCancel={() => setPurchaseModal(null)}
        onOk={() => purchaseForm.submit()}
        confirmLoading={purchaseMut.isPending}
      >
        <Form
          form={purchaseForm}
          layout="vertical"
          initialValues={{ purchase_date: dayjs() }}
          onFinish={(v) => purchaseMut.mutate({ id: purchaseModal!.id, data: v })} onFinishFailed={notifyMissingFields()}
          onValuesChange={(changed) => {
            if ('quantity' in changed || 'unit_cost' in changed) {
              const qty = purchaseForm.getFieldValue('quantity') || 0;
              const cost = purchaseForm.getFieldValue('unit_cost') || 0;
              purchaseForm.setFieldsValue({ total_cost: parseFloat((qty * cost).toFixed(2)) });
            }
          }}
        >
          <Form.Item name="quantity" label={`Quantity (${purchaseModal?.unit})`} rules={[{ required: true }]}>
            <InputNumber min={0.01} precision={2} style={{ width: '100%' }} />
          </Form.Item>
          {canCost && (
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="unit_cost" label="Unit Cost">
                <InputNumber min={0} precision={2} style={{ width: '100%' }} prefix="₹" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="total_cost" label="Total Cost">
                <InputNumber min={0} precision={2} style={{ width: '100%' }} disabled prefix="₹" />
              </Form.Item>
            </Col>
          </Row>
          )}
          <Form.Item name="supplier_name" label="Supplier">
            <Input placeholder="Supplier name" />
          </Form.Item>
          <Form.Item name="purchase_date" label="Purchase Date" rules={[{ required: true }]}>
            <DatePicker style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Adjust Modal */}
      <Modal
        title={`Adjust Stock — ${adjustModal?.name}`}
        open={!!adjustModal}
        onCancel={() => setAdjustModal(null)}
        onOk={() => adjustForm.submit()}
        confirmLoading={adjustMut.isPending}
      >
        <Form
          form={adjustForm}
          layout="vertical"
          onFinish={(v) => adjustMut.mutate({ id: adjustModal!.id, data: v })} onFinishFailed={notifyMissingFields()}
        >
          <Form.Item name="adjustment_type" label="Type" rules={[{ required: true }]}>
            <Select options={[{ label: 'Add (+)', value: '+' }, { label: 'Remove (-)', value: '-' }]} />
          </Form.Item>
          <Form.Item name="quantity" label={`Quantity (${adjustModal?.unit})`} rules={[{ required: true }]}>
            <InputNumber min={0.01} precision={2} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="reason" label="Reason">
            <Input.TextArea rows={2} placeholder="Reason for adjustment" />
          </Form.Item>
        </Form>
      </Modal>

      {/* Detail Modal */}
      <Modal
        title={`Material Details — ${detail?.name}`}
        open={detailModal !== null}
        onCancel={() => setDetailModal(null)}
        footer={null}
        width={900}
      >
        {detail && (
          <div>
            <Row gutter={16} style={{ marginBottom: 16 }}>
              <Col span={8}><Statistic title="Current Stock" value={detail.current_stock} precision={2} suffix={detail.unit} /></Col>
              <Col span={8}><Statistic title="Total Consumed" value={detail.total_consumed} precision={2} suffix={detail.unit} /></Col>
              <Col span={8}><Statistic title="Yield Rate" value={detail.consumption_rate} suffix={`sheets/${detail.unit}`} /></Col>
            </Row>
            <Typography.Title level={5}>Purchase History</Typography.Title>
            <Table
              dataSource={(detail as any).purchases || []}
              rowKey="id"
              size="small"
              pagination={{ pageSize: 5 }}
              columns={[
                { title: 'Date', dataIndex: 'purchase_date', render: (d: string) => dayjs(d).format('DD MMM YYYY') },
                { title: 'Qty', dataIndex: 'quantity', render: (v: number) => v.toFixed(2) },
                ...(showMoney ? [
                  { title: 'Unit Cost', dataIndex: 'unit_cost', render: (v: number | null) => v ? `₹${v}` : '—' },
                  { title: 'Total', dataIndex: 'total_cost', render: (v: number | null) => v ? `₹${v}` : '—' },
                ] : []),
                { title: 'Supplier', dataIndex: 'supplier_name', render: (v: string | null) => v || '—' },
              ]}
            />
            <Typography.Title level={5} style={{ marginTop: 16 }}>Stock History</Typography.Title>
            <Table
              dataSource={movements?.items || []}
              rowKey="id"
              size="small"
              loading={movementsLoading}
              pagination={{
                current: movementPage,
                pageSize: 10,
                total: movements?.total || 0,
                onChange: setMovementPage,
                showSizeChanger: false,
              }}
              columns={[
                { title: 'Date', dataIndex: 'created_at', render: (d: string) => dayjs(d).format('DD MMM YYYY HH:mm') },
                { title: 'Movement', dataIndex: 'kind', render: (k: StockMovementKind) => MOVEMENT_LABELS[k] || k },
                {
                  title: 'Qty',
                  dataIndex: 'quantity',
                  render: (v: number) => (
                    <span style={{ color: v < 0 ? '#cf1322' : '#389e0d' }}>{v > 0 ? `+${v}` : v}</span>
                  ),
                },
                { title: 'Balance', dataIndex: 'balance_after' },
                { title: 'Order', dataIndex: 'order_number', render: (v: number | null) => (v ? `#${v}` : '—') },
                { title: 'By', dataIndex: 'created_by_name', render: (v: string | null) => v || '—' },
                { title: 'Note', dataIndex: 'note', render: (v: string | null) => v || '—' },
              ]}
            />
          </div>
        )}
      </Modal>
    </div>
  );
}
