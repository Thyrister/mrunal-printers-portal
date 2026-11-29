import { useState } from 'react';
import { Table, Button, Input, Card, Typography, Space, Popconfirm, message, Select, Tag, Row, Col } from 'antd';
import { PlusOutlined, SearchOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { suppliersApi } from '../../api/suppliers';
import { inventoryApi } from '../../api/inventory';
import type { Supplier } from '../../types';
import { useAuth } from '../../context/AuthContext';

export default function SupplierList() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [materialId, setMaterialId] = useState<number | undefined>(undefined);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canManage = can('suppliers.manage');
  const canDelete = can('records.cancel');

  const { data, isLoading } = useQuery({
    queryKey: ['suppliers', page, search, materialId],
    queryFn: () => suppliersApi.list({
      page,
      page_size: 20,
      search,
      material_id: materialId,
    }),
  });

  const { data: materialsData } = useQuery({
    queryKey: ['materials', 'filter-options'],
    queryFn: () => inventoryApi.list(),
    enabled: can('inventory.view'),
  });

  const deleteMut = useMutation({
    mutationFn: suppliersApi.delete,
    onSuccess: () => {
      message.success('Supplier removed');
      queryClient.invalidateQueries({ queryKey: ['suppliers'] });
    },
  });

  const renderTags = (items: { id: number; name: string }[] | undefined, color: string) => {
    if (!items || items.length === 0) return <span style={{ color: '#bbb' }}>—</span>;
    const visible = items.slice(0, 3);
    const extra = items.length - visible.length;
    return (
      <Space size={[4, 4]} wrap>
        {visible.map((it) => (
          <Tag key={it.id} color={color} style={{ marginRight: 0 }}>{it.name}</Tag>
        ))}
        {extra > 0 && <Tag>+{extra}</Tag>}
      </Space>
    );
  };

  const columns = [
    { title: 'Name', dataIndex: 'name', key: 'name', sorter: (a: Supplier, b: Supplier) => a.name.localeCompare(b.name) },
    { title: 'Company', dataIndex: 'company_name', key: 'company_name', render: (v: string | null) => v || '—' },
    { title: 'City', dataIndex: 'city', key: 'city' },
    { title: 'Phone', dataIndex: 'phone', key: 'phone' },
    { title: 'Email', dataIndex: 'email', key: 'email', responsive: ['lg'] as any },
    { title: 'GST', dataIndex: 'gst_number', key: 'gst_number', render: (v: string | null) => v || '—', responsive: ['lg'] as any },
    {
      title: 'Inventory Items',
      key: 'materials',
      render: (_: unknown, r: Supplier) => renderTags(r.materials as any, 'green'),
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 120,
      render: (_: unknown, record: Supplier) => (
        <Space>
          {canManage && <Button type="text" icon={<EditOutlined />} onClick={() => navigate(`/suppliers/${record.id}/edit`)} />}
          {canDelete && (
            <Popconfirm title="Delete this supplier?" onConfirm={() => deleteMut.mutate(record.id)}>
              <Button type="text" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  const materialOptions = (materialsData || []).map((m) => ({
    label: m.unit ? `${m.name} (${m.unit})` : m.name,
    value: m.id,
  }));

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Suppliers</Typography.Title>
        {canManage && (
        <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/suppliers/new')}>
          Add Supplier
        </Button>
        )}
      </div>
      <Card bodyStyle={{ padding: 0 }}>
        <div style={{ padding: '16px 16px 0' }}>
          <Row gutter={[8, 8]}>
            <Col xs={24} sm={10} md={8}>
              <Input
                placeholder="Search suppliers..."
                prefix={<SearchOutlined />}
                allowClear
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              />
            </Col>
            <Col xs={24} sm={7} md={6}>
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                placeholder="Filter by inventory item"
                style={{ width: '100%' }}
                value={materialId}
                onChange={(v) => { setMaterialId(v); setPage(1); }}
                options={materialOptions}
              />
            </Col>
          </Row>
        </div>
        <Table
          dataSource={data?.items || []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          scroll={{ x: 1100 }}
          pagination={{
            current: page,
            total: data?.total || 0,
            pageSize: 20,
            onChange: setPage,
            showSizeChanger: false,
            showTotal: (t) => `${t} suppliers`,
          }}
          style={{ marginTop: 8 }}
        />
      </Card>
    </div>
  );
}
