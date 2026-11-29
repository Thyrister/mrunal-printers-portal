import { useState } from 'react';
import { Table, Button, Input, Card, Typography, Space, Popconfirm, Tag, message } from 'antd';
import { PlusOutlined, SearchOutlined, EditOutlined, DeleteOutlined, ShoppingCartOutlined, FileTextOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { customersApi } from '../../api/customers';
import type { Customer } from '../../types';
import { useAuth } from '../../context/AuthContext';

export default function CustomerList() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canManage = can('customers.manage');
  const canDelete = can('records.cancel');

  const { data, isLoading } = useQuery({
    queryKey: ['customers', page, search],
    queryFn: () => customersApi.list({ page, page_size: 20, search }),
  });

  const deleteMut = useMutation({
    mutationFn: customersApi.delete,
    onSuccess: () => {
      message.success('Customer removed');
      queryClient.invalidateQueries({ queryKey: ['customers'] });
    },
  });

  const columns = [
    { title: 'Name', dataIndex: 'name', key: 'name', sorter: (a: Customer, b: Customer) => a.name.localeCompare(b.name) },
    { title: 'Company', dataIndex: 'company_name', key: 'company_name', render: (v: string | null) => v || '—' },
    { title: 'City', dataIndex: 'city', key: 'city' },
    { title: 'Phone', dataIndex: 'phone', key: 'phone' },
    { title: 'Delivery Point', dataIndex: 'delivery_point', key: 'delivery_point', render: (v: string | null) => v || '—' },
    ...(can('orders.view') ? [{
      title: 'Orders',
      key: 'orders',
      width: 90,
      render: (_: unknown, record: Customer) => (
        <Button size="small" icon={<ShoppingCartOutlined />} onClick={() => navigate(`/orders?customer_id=${record.id}`)}>
          Orders
        </Button>
      ),
    }] : []),
    ...(can('billing.view') ? [{
      title: 'Invoices',
      key: 'invoices',
      width: 100,
      render: (_: unknown, record: Customer) => (
        <Button size="small" icon={<FileTextOutlined />} onClick={() => navigate(`/billing?customer_id=${record.id}`)}>
          Invoices
        </Button>
      ),
    }] : []),
    {
      title: 'Actions',
      key: 'actions',
      width: 120,
      render: (_: unknown, record: Customer) => (
        <Space>
          {canManage && <Button type="text" icon={<EditOutlined />} onClick={() => navigate(`/customers/${record.id}/edit`)} />}
          {canDelete && (
            <Popconfirm title="Delete this customer?" onConfirm={() => deleteMut.mutate(record.id)}>
              <Button type="text" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Customers</Typography.Title>
        {canManage && (
        <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/customers/new')}>
          Add Customer
        </Button>
        )}
      </div>
      <Card bodyStyle={{ padding: 0 }}>
        <div style={{ padding: '16px 16px 0' }}>
          <Input
            placeholder="Search customers..."
            prefix={<SearchOutlined />}
            allowClear
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            style={{ maxWidth: 320 }}
          />
        </div>
        <Table
          dataSource={data?.items || []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          scroll={{ x: 900 }}
          pagination={{
            current: page,
            total: data?.total || 0,
            pageSize: 20,
            onChange: setPage,
            showSizeChanger: false,
            showTotal: (t) => `${t} customers`,
          }}
          style={{ marginTop: 8 }}
        />
      </Card>
    </div>
  );
}
