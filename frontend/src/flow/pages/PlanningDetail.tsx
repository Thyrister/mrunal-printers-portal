import { useState } from 'react';
import {
  Card, Table, Typography, Button, Space, Tag, Alert, Modal, InputNumber, Select, Input,
  message, Spin, Descriptions, Popconfirm, Empty, Row, Col, Statistic, Timeline, Divider, Grid,
} from 'antd';
import {
  ArrowLeftOutlined, ThunderboltOutlined, SwapOutlined, SendOutlined, DeleteOutlined,
  CheckCircleOutlined, CloseCircleOutlined, FileAddOutlined, PlusOutlined, HistoryOutlined,
} from '@ant-design/icons';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { enquiriesApi, requirementsApi, flowMaterialsApi } from '../api.endpoints';
import { errorMessage } from '../api';
import { EnquiryTag, RequirementTag, PurchaseTag } from '../statusTags';
import type { MaterialRequirement, MaterialAlternative } from '../types';

const num = (v: number) => Number(v.toFixed(3)).toLocaleString('en-IN');

export default function PlanningDetail() {
  const { id } = useParams();
  const enquiryId = Number(id);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const isMobile = !Grid.useBreakpoint().md;

  const [altFor, setAltFor] = useState<MaterialRequirement | null>(null);
  const [raiseFor, setRaiseFor] = useState<MaterialRequirement | null>(null);
  const [raiseNotes, setRaiseNotes] = useState('');
  const [raiseSupplier, setRaiseSupplier] = useState('');
  const [addOpen, setAddOpen] = useState(false);
  const [addMaterial, setAddMaterial] = useState<number | null>(null);
  const [addQty, setAddQty] = useState<number>(0);
  const [reviewOpen, setReviewOpen] = useState<'approve' | 'reject' | null>(null);
  const [reviewNotes, setReviewNotes] = useState('');
  const [historyFor, setHistoryFor] = useState<MaterialRequirement | null>(null);

  const { data: enquiry, isLoading } = useQuery({
    queryKey: ['flow-enquiry', id],
    queryFn: () => enquiriesApi.get(enquiryId),
    refetchInterval: 15000,
  });
  const { data: materials } = useQuery({ queryKey: ['flow-materials'], queryFn: flowMaterialsApi.list });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['flow-enquiry', id] });
    qc.invalidateQueries({ queryKey: ['flow-enquiries'] });
    qc.invalidateQueries({ queryKey: ['flow-summary'] });
    qc.invalidateQueries({ queryKey: ['flow-materials'] });
  };
  const fail = (fallback: string) => (e: unknown) => message.error(errorMessage(e, fallback));

  const suggestMut = useMutation({
    mutationFn: async () => {
      const res = await enquiriesApi.suggestMaterials(enquiryId);
      const existing = new Set((enquiry?.requirements || []).map((r) => r.material_id));
      const toAdd = res.suggestions.filter((s) => s.matched && s.material_id && !existing.has(s.material_id));
      for (const s of toAdd) {
        await enquiriesApi.addRequirement(enquiryId, {
          material_id: s.material_id,
          material_name: s.material_name,
          unit: s.unit,
          required_quantity: s.required_quantity,
        });
      }
      return { added: toAdd.length, sheets: res.sheets_required };
    },
    onSuccess: (r) => {
      message.success(
        r.added
          ? `Added ${r.added} material line${r.added > 1 ? 's' : ''} for ${r.sheets.toLocaleString('en-IN')} sheets`
          : 'Everything the calculator suggests is already listed',
      );
      refresh();
    },
    onError: fail('Could not calculate materials'),
  });

  const addMut = useMutation({
    mutationFn: () => {
      const m = materials?.find((x) => x.id === addMaterial);
      if (!m) throw new Error('Pick a material first');
      if (!addQty || addQty <= 0) throw new Error('Enter a quantity greater than zero');
      return enquiriesApi.addRequirement(enquiryId, {
        material_id: m.id, material_name: m.name, unit: m.unit, required_quantity: addQty,
      });
    },
    onSuccess: () => {
      message.success('Requirement added');
      setAddOpen(false); setAddMaterial(null); setAddQty(0);
      refresh();
    },
    onError: fail('Could not add the requirement'),
  });

  const removeMut = useMutation({
    mutationFn: requirementsApi.remove,
    onSuccess: () => { message.success('Requirement removed'); refresh(); },
    onError: fail('Could not remove the requirement'),
  });

  const qtyMut = useMutation({
    mutationFn: ({ rid, qty }: { rid: number; qty: number }) =>
      requirementsApi.update(rid, { required_quantity: qty }),
    onSuccess: () => refresh(),
    onError: fail('Could not update the quantity'),
  });

  const substituteMut = useMutation({
    mutationFn: ({ rid, mid }: { rid: number; mid: number }) => requirementsApi.substitute(rid, mid),
    onSuccess: (r) => { message.success(`Switched to ${r.material_name}`); setAltFor(null); refresh(); },
    onError: fail('Could not switch material'),
  });

  const raiseMut = useMutation({
    mutationFn: (rid: number) =>
      requirementsApi.raise(rid, { notes: raiseNotes || undefined, supplier_name: raiseSupplier || undefined }),
    onSuccess: () => {
      message.success('Sent to Purchasing');
      setRaiseFor(null); setRaiseNotes(''); setRaiseSupplier('');
      refresh();
    },
    onError: fail('Could not send this to Purchasing'),
  });

  const reviewMut = useMutation({
    mutationFn: (action: 'approve' | 'reject') =>
      action === 'approve'
        ? enquiriesApi.approve(enquiryId, reviewNotes || undefined)
        : enquiriesApi.reject(enquiryId, reviewNotes || undefined),
    onSuccess: (r, action) => {
      message.success(
        action === 'approve' ? `Approved — order #${r.order_number} created` : 'Enquiry rejected',
      );
      setReviewOpen(null); setReviewNotes('');
      refresh();
    },
    onError: fail('Could not complete the review'),
  });

  const jobMut = useMutation({
    mutationFn: () => enquiriesApi.createJob(enquiryId),
    onSuccess: (r) => { message.success(`Print job #${r.print_job_number} created`); refresh(); },
    onError: fail('Could not create the print job'),
  });

  const { data: alternatives, isFetching: altLoading } = useQuery({
    queryKey: ['flow-alternatives', altFor?.id],
    queryFn: () => requirementsApi.alternatives(altFor!.id),
    enabled: !!altFor,
  });

  if (isLoading || !enquiry) {
    return <div style={{ textAlign: 'center', padding: 60 }}><Spin size="large" /></div>;
  }

  const reqs = enquiry.requirements || [];
  const readiness = enquiry.readiness;
  const locked = enquiry.status === 'rejected' || !!enquiry.print_job_id;

  const columns = [
    {
      title: 'Material',
      key: 'name',
      render: (_: unknown, r: MaterialRequirement) => (
        <div>
          <div style={{ fontWeight: 500 }}>{r.material_name}</div>
          {r.substitute_for_name && (
            <div style={{ fontSize: 12, color: '#8c8c8c' }}>
              <SwapOutlined /> substituted for {r.substitute_for_name}
            </div>
          )}
        </div>
      ),
    },
    {
      title: 'Required',
      key: 'req',
      width: 130,
      align: 'right' as const,
      render: (_: unknown, r: MaterialRequirement) => (
        <InputNumber
          size="small"
          min={0.001}
          value={r.required_quantity}
          disabled={locked || !!r.purchase_request}
          onBlur={(e) => {
            const v = Number((e.target as HTMLInputElement).value);
            if (v && v !== r.required_quantity) qtyMut.mutate({ rid: r.id, qty: v });
          }}
          style={{ width: 100 }}
          addonAfter={undefined}
        />
      ),
    },
    { title: 'Unit', dataIndex: 'unit', width: 70, render: (v: string | null) => v || '—' },
    {
      title: 'In Stock',
      key: 'stock',
      width: 110,
      align: 'right' as const,
      render: (_: unknown, r: MaterialRequirement) => (
        <span style={{ color: r.is_fulfilled ? '#389e0d' : '#cf1322', fontWeight: 500 }}>
          {num(r.available_stock)}
        </span>
      ),
    },
    {
      title: 'Short By',
      key: 'short',
      width: 100,
      align: 'right' as const,
      render: (_: unknown, r: MaterialRequirement) =>
        r.shortfall > 0 ? <b style={{ color: '#cf1322' }}>{num(r.shortfall)}</b> : <span style={{ color: '#bbb' }}>—</span>,
    },
    {
      title: 'Status',
      key: 'status',
      width: 150,
      render: (_: unknown, r: MaterialRequirement) => (
        <Space direction="vertical" size={2}>
          <RequirementTag status={r.status} />
          {r.available_at && (
            <span style={{ fontSize: 12, color: '#08979c' }}>
              available by {dayjs(r.available_at).format('DD MMM YY')}
            </span>
          )}
        </Space>
      ),
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 260,
      render: (_: unknown, r: MaterialRequirement) => (
        <Space size={4} wrap>
          {!r.is_fulfilled && !r.purchase_request && (
            <Button size="small" icon={<SwapOutlined />} onClick={() => setAltFor(r)}>
              Alternatives
            </Button>
          )}
          {!r.is_fulfilled && !r.purchase_request && (
            <Button size="small" type="primary" icon={<SendOutlined />} onClick={() => setRaiseFor(r)}>
              To Purchasing
            </Button>
          )}
          {r.purchase_request && (
            <Button size="small" icon={<HistoryOutlined />} onClick={() => setHistoryFor(r)}>
              <PurchaseTag status={r.purchase_request.status} />
            </Button>
          )}
          {!r.purchase_request && !locked && (
            <Popconfirm title="Remove this material?" onConfirm={() => removeMut.mutate(r.id)}>
              <Button size="small" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16 }} wrap>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/flow/planning')}>Back</Button>
        <Typography.Title level={4} style={{ margin: 0 }}>
          Enquiry #{enquiry.enquiry_number}
        </Typography.Title>
        <EnquiryTag status={enquiry.status} />
        {enquiry.order_number && <Tag color="blue">Order #{enquiry.order_number}</Tag>}
        {enquiry.print_job_number && <Tag color="green">Print Job #{enquiry.print_job_number}</Tag>}
      </Space>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={16}>
          <Card size="small" style={{ marginBottom: 16 }}>
            <Descriptions size="small" column={isMobile ? 1 : 3} bordered>
              <Descriptions.Item label="Company">{enquiry.company_name}</Descriptions.Item>
              <Descriptions.Item label="Contact">{enquiry.customer_name}</Descriptions.Item>
              <Descriptions.Item label="Phone">{enquiry.phone || '—'}</Descriptions.Item>
              <Descriptions.Item label="Job">{enquiry.job_name}</Descriptions.Item>
              <Descriptions.Item label="Size">{enquiry.size}</Descriptions.Item>
              <Descriptions.Item label="Quantity">{enquiry.quantity.toLocaleString('en-IN')}</Descriptions.Item>
              <Descriptions.Item label="Paper">{enquiry.paper_type || '—'}{enquiry.gsm ? ` ${enquiry.gsm}gsm` : ''}</Descriptions.Item>
              <Descriptions.Item label="Printing">{enquiry.printing || '—'}</Descriptions.Item>
              <Descriptions.Item label="UPS">{enquiry.cards_per_sheet ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="Delivery">
                {enquiry.delivery_date ? dayjs(enquiry.delivery_date).format('DD MMM YYYY') : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="Rate">{enquiry.rate ? `₹${enquiry.rate}` : '—'}</Descriptions.Item>
              <Descriptions.Item label="Notes">{enquiry.notes || '—'}</Descriptions.Item>
            </Descriptions>
          </Card>
        </Col>

        <Col xs={24} lg={8}>
          <Card size="small" title="Readiness" style={{ marginBottom: 16 }}>
            <Row gutter={8} style={{ marginBottom: 12 }}>
              <Col span={12}>
                <Statistic
                  title="Sourced"
                  value={readiness.fulfilled_requirements}
                  suffix={`/ ${readiness.total_requirements}`}
                  valueStyle={{ color: readiness.total_requirements && readiness.fulfilled_requirements === readiness.total_requirements ? '#389e0d' : '#d46b08' }}
                />
              </Col>
              <Col span={12}>
                <Statistic title="With Purchasing" value={readiness.awaiting_purchasing} />
              </Col>
            </Row>
            {readiness.can_create_job ? (
              <Alert type="success" showIcon message="Everything is in stock — you can create the print job." />
            ) : (
              <Alert
                type={readiness.blockers.length > 2 ? 'warning' : 'info'}
                showIcon
                message="Not ready yet"
                description={
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {readiness.blockers.map((b, i) => <li key={i} style={{ fontSize: 12 }}>{b}</li>)}
                  </ul>
                }
              />
            )}

            <Divider style={{ margin: '16px 0 12px' }} />
            <Space direction="vertical" style={{ width: '100%' }}>
              {enquiry.status !== 'approved' && enquiry.status !== 'rejected' && (
                <Space wrap>
                  <Button type="primary" icon={<CheckCircleOutlined />} onClick={() => setReviewOpen('approve')}>
                    Approve → create Order
                  </Button>
                  <Button danger icon={<CloseCircleOutlined />} onClick={() => setReviewOpen('reject')}>
                    Reject
                  </Button>
                </Space>
              )}
              {enquiry.status === 'approved' && !enquiry.print_job_id && (
                <Button
                  type="primary"
                  block
                  icon={<FileAddOutlined />}
                  disabled={!readiness.can_create_job}
                  loading={jobMut.isPending}
                  onClick={() => jobMut.mutate()}
                >
                  Create Print Job
                </Button>
              )}
              {enquiry.print_job_id && (
                <Alert type="success" showIcon message={`Print job #${enquiry.print_job_number} created`} />
              )}
              {enquiry.review_notes && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Review note: {enquiry.review_notes}
                </Typography.Text>
              )}
            </Space>
          </Card>
        </Col>
      </Row>

      <Card
        title="Inventory Requirements"
        extra={
          <Space wrap>
            <Button
              icon={<ThunderboltOutlined />}
              loading={suggestMut.isPending}
              disabled={locked}
              onClick={() => suggestMut.mutate()}
            >
              Auto-calculate
            </Button>
            <Button icon={<PlusOutlined />} disabled={locked} onClick={() => setAddOpen(true)}>
              Add Material
            </Button>
          </Space>
        }
      >
        <Table
          rowKey="id"
          dataSource={reqs}
          columns={columns}
          pagination={false}
          size="small"
          scroll={{ x: 1000 }}
          locale={{
            emptyText: (
              <Empty description="No materials planned yet — try Auto-calculate to get started" />
            ),
          }}
        />
      </Card>

      {/* ── Alternatives ── */}
      <Modal
        open={!!altFor}
        onCancel={() => setAltFor(null)}
        footer={null}
        width={720}
        title={`Alternatives for ${altFor?.material_name || ''}`}
      >
        {altLoading ? (
          <div style={{ textAlign: 'center', padding: 32 }}><Spin /></div>
        ) : (
          <>
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
              message={
                `Need ${num(alternatives?.required_quantity || 0)}, only ${num(alternatives?.available_stock || 0)} in stock.`
              }
            />
            {(alternatives?.alternatives.length || 0) === 0 ? (
              <Empty description="No similar material has stock available — send this to Purchasing instead." />
            ) : (
              <Table
                rowKey="material_id"
                size="small"
                pagination={false}
                dataSource={alternatives?.alternatives || []}
                columns={[
                  { title: 'Material', dataIndex: 'name' },
                  {
                    title: 'In Stock',
                    key: 'stock',
                    align: 'right' as const,
                    render: (_: unknown, a: MaterialAlternative) => `${num(a.available_stock)} ${a.unit || ''}`,
                  },
                  {
                    title: 'Why',
                    dataIndex: 'reason',
                    render: (v: string, a: MaterialAlternative) => (
                      <span style={{ fontSize: 12, color: a.covers_requirement ? '#389e0d' : '#d46b08' }}>{v}</span>
                    ),
                  },
                  {
                    title: '',
                    key: 'use',
                    width: 90,
                    render: (_: unknown, a: MaterialAlternative) => (
                      <Button
                        size="small"
                        type={a.covers_requirement ? 'primary' : 'default'}
                        loading={substituteMut.isPending}
                        onClick={() => substituteMut.mutate({ rid: altFor!.id, mid: a.material_id })}
                      >
                        Use this
                      </Button>
                    ),
                  },
                ]}
              />
            )}
            <Divider />
            <Button
              icon={<SendOutlined />}
              onClick={() => { setRaiseFor(altFor); setAltFor(null); }}
              block
            >
              None of these work — send to Purchasing
            </Button>
          </>
        )}
      </Modal>

      {/* ── Raise to purchasing ── */}
      <Modal
        open={!!raiseFor}
        onCancel={() => setRaiseFor(null)}
        onOk={() => raiseMut.mutate(raiseFor!.id)}
        okText="Send to Purchasing"
        confirmLoading={raiseMut.isPending}
        title={`Request ${raiseFor?.material_name || ''}`}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={
            raiseFor
              ? `Purchasing will be asked for ${num(raiseFor.shortfall)} ${raiseFor.unit || ''} — the amount you are short.`
              : ''
          }
        />
        <Space direction="vertical" style={{ width: '100%' }}>
          <Input
            placeholder="Preferred supplier (optional)"
            value={raiseSupplier}
            onChange={(e) => setRaiseSupplier(e.target.value)}
          />
          <Input.TextArea
            rows={3}
            placeholder="Note for Purchasing (optional)"
            value={raiseNotes}
            onChange={(e) => setRaiseNotes(e.target.value)}
          />
        </Space>
      </Modal>

      {/* ── Add material ── */}
      <Modal
        open={addOpen}
        onCancel={() => setAddOpen(false)}
        onOk={() => addMut.mutate()}
        okText="Add"
        confirmLoading={addMut.isPending}
        title="Add an inventory requirement"
      >
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          <Select
            showSearch
            style={{ width: '100%' }}
            placeholder="Select inventory item"
            value={addMaterial}
            onChange={setAddMaterial}
            filterOption={(input, opt) => String(opt?.label ?? '').toLowerCase().includes(input.toLowerCase())}
            options={(materials || []).map((m) => ({
              value: m.id,
              label: `${m.name} — ${num(m.current_stock)} ${m.unit || ''} in stock`,
            }))}
          />
          <InputNumber
            style={{ width: '100%' }}
            min={0.001}
            placeholder="Quantity required"
            value={addQty || undefined}
            onChange={(v) => setAddQty(Number(v) || 0)}
          />
        </Space>
      </Modal>

      {/* ── Approve / reject ── */}
      <Modal
        open={!!reviewOpen}
        onCancel={() => setReviewOpen(null)}
        onOk={() => reviewMut.mutate(reviewOpen!)}
        okText={reviewOpen === 'approve' ? 'Approve & create Order' : 'Reject enquiry'}
        okButtonProps={{ danger: reviewOpen === 'reject' }}
        confirmLoading={reviewMut.isPending}
        title={reviewOpen === 'approve' ? 'Approve this enquiry' : 'Reject this enquiry'}
      >
        {reviewOpen === 'approve' && (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
            message="Approving creates a real confirmed sale order in the main portal, linked to this enquiry."
          />
        )}
        <Input.TextArea
          rows={3}
          placeholder="Notes (optional)"
          value={reviewNotes}
          onChange={(e) => setReviewNotes(e.target.value)}
        />
      </Modal>

      {/* ── Purchase request history ── */}
      <Modal
        open={!!historyFor}
        onCancel={() => setHistoryFor(null)}
        footer={null}
        title={`Purchasing — ${historyFor?.material_name || ''}`}
      >
        {historyFor?.purchase_request && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 16 }}>
              <Descriptions.Item label="Status">
                <PurchaseTag status={historyFor.purchase_request.status} />
              </Descriptions.Item>
              <Descriptions.Item label="Quantity requested">
                {num(historyFor.purchase_request.requested_quantity)} {historyFor.unit}
              </Descriptions.Item>
              <Descriptions.Item label="Expected">
                {historyFor.purchase_request.expected_date
                  ? dayjs(historyFor.purchase_request.expected_date).format('DD MMM YYYY')
                  : 'Not committed yet'}
              </Descriptions.Item>
              <Descriptions.Item label="Supplier">
                {historyFor.purchase_request.supplier_name || '—'}
              </Descriptions.Item>
            </Descriptions>
            <Timeline
              items={(historyFor.purchase_request.events || []).map((e) => ({
                children: (
                  <div>
                    <PurchaseTag status={e.status} />
                    {e.expected_date && (
                      <span style={{ fontSize: 12, marginLeft: 6 }}>
                        by {dayjs(e.expected_date).format('DD MMM YY')}
                      </span>
                    )}
                    {e.note && <div style={{ fontSize: 12, color: '#666' }}>{e.note}</div>}
                    <div style={{ fontSize: 11, color: '#999' }}>
                      {e.actor_role} · {e.created_at ? dayjs(e.created_at).format('DD MMM YY HH:mm') : ''}
                    </div>
                  </div>
                ),
              }))}
            />
          </>
        )}
      </Modal>
    </div>
  );
}
