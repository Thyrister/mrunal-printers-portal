import { useState } from 'react';
import { Card, Typography, Form, Input, Button, Table, Modal, Select, InputNumber, Tabs, message, Popconfirm, Space } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UserAddOutlined, LockOutlined, StopOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { authApi } from '../../api/auth';
import { useAuth } from '../../context/AuthContext';
import type { User, DropdownOption } from '../../types';
import api from '../../api/client';

export default function Settings() {
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuth();
  const [userModal, setUserModal] = useState(false);
  const [userForm] = Form.useForm();
  const [pwForm] = Form.useForm();

  const { data: users } = useQuery({ queryKey: ['users'], queryFn: authApi.listUsers });

  const createUserMut = useMutation({
    mutationFn: authApi.createUser,
    onSuccess: () => {
      message.success('User created');
      setUserModal(false);
      userForm.resetFields();
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });

  const setUserActiveMut = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) =>
      active ? authApi.activateUser(id) : authApi.deactivateUser(id),
    onSuccess: (_data, { active }) => {
      message.success(active ? 'User reactivated' : 'User deactivated');
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to update user'),
  });

  const changePasswordMut = useMutation({
    mutationFn: ({ current_password, new_password }: { current_password: string; new_password: string }) =>
      authApi.changePassword(current_password, new_password),
    onSuccess: () => {
      message.success('Password changed successfully');
      pwForm.resetFields();
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to change password'),
  });

  // Dropdown options management
  const [dropCategory, setDropCategory] = useState('paper_type');
  const [dropModal, setDropModal] = useState(false);
  const [dropForm] = Form.useForm();

  const { data: dropdownOpts } = useQuery({
    queryKey: ['dropdown-opts', dropCategory],
    queryFn: () => api.get<DropdownOption[]>(`/settings/dropdowns/${dropCategory}`).then((r) => r.data),
  });

  const createDropMut = useMutation({
    mutationFn: (data: any) => api.post('/settings/dropdowns', { ...data, category: dropCategory }),
    onSuccess: () => {
      message.success('Option added');
      setDropModal(false);
      dropForm.resetFields();
      queryClient.invalidateQueries({ queryKey: ['dropdown-opts'] });
    },
  });

  const deleteDropMut = useMutation({
    mutationFn: (id: number) => api.delete(`/settings/dropdowns/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['dropdown-opts'] }),
  });

  return (
    <div>
      <Typography.Title level={4}>Settings</Typography.Title>

      <Tabs
        items={[
          {
            key: 'password',
            label: 'Change Password',
            children: (
              <Card title="Change Password" style={{ maxWidth: 480 }}>
                <Form form={pwForm} layout="vertical" onFinish={(v) => changePasswordMut.mutate(v)}>
                  <Form.Item name="current_password" label="Current Password" rules={[{ required: true }]}>
                    <Input.Password placeholder="Enter current password" />
                  </Form.Item>
                  <Form.Item name="new_password" label="New Password" rules={[{ required: true, min: 8, message: 'Min 8 characters' }]}>
                    <Input.Password placeholder="Enter new password" />
                  </Form.Item>
                  <Form.Item
                    name="confirm_password"
                    label="Confirm New Password"
                    dependencies={['new_password']}
                    rules={[
                      { required: true },
                      ({ getFieldValue }) => ({
                        validator(_, value) {
                          if (!value || getFieldValue('new_password') === value) return Promise.resolve();
                          return Promise.reject(new Error('Passwords do not match'));
                        },
                      }),
                    ]}
                  >
                    <Input.Password placeholder="Confirm new password" />
                  </Form.Item>
                  <Button type="primary" htmlType="submit" icon={<LockOutlined />} loading={changePasswordMut.isPending}>
                    Change Password
                  </Button>
                </Form>
              </Card>
            ),
          },
          ...(currentUser?.role === 'super_admin' || currentUser?.role === 'admin' ? [{
            key: 'users',
            label: 'User Management',
            children: (
              <Card
                title="Users"
                extra={
                  <Button type="primary" icon={<UserAddOutlined />} onClick={() => { setUserModal(true); userForm.resetFields(); }}>
                    Add User
                  </Button>
                }
              >
                <Table
                  dataSource={users || []}
                  rowKey="id"
                  pagination={false}
                  scroll={{ x: 500 }}
                  columns={[
                    { title: 'Name', dataIndex: 'full_name' },
                    { title: 'Email', dataIndex: 'email' },
                    { title: 'Role', dataIndex: 'role', render: (v: string) => v === 'super_admin' ? 'Super Admin' : v.charAt(0).toUpperCase() + v.slice(1) },
                    { title: 'Active', dataIndex: 'is_active', render: (v: boolean) => v ? 'Yes' : 'No' },
                    {
                      title: 'Actions',
                      key: 'actions',
                      width: 120,
                      render: (_: unknown, r: User) => (
                        r.role === 'super_admin' || r.id === currentUser?.id ? null : r.is_active ? (
                          <Popconfirm
                            title="Deactivate this user?"
                            description="They can no longer sign in. Their history is kept."
                            onConfirm={() => setUserActiveMut.mutate({ id: r.id, active: false })}
                          >
                            <Button type="text" danger icon={<StopOutlined />} size="small">Deactivate</Button>
                          </Popconfirm>
                        ) : (
                          <Button type="link" size="small" onClick={() => setUserActiveMut.mutate({ id: r.id, active: true })}>
                            Reactivate
                          </Button>
                        )
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          }] : []),
          ...(currentUser?.role === 'super_admin' || currentUser?.role === 'admin' ? [{
            key: 'dropdowns',
            label: 'Dropdown Options',
            children: (
              <Card
                title="Dropdown Options"
                extra={
                  <Space>
                    <Select
                      value={dropCategory}
                      onChange={setDropCategory}
                      style={{ width: 200 }}
                      options={[
                        { label: 'Job Description', value: 'job_description' },
                        { label: 'Punching', value: 'punching' },
                        { label: 'Pasting', value: 'pasting' },
                        { label: 'HSL Coating', value: 'hsl_coating' },
                        { label: 'Paper Type', value: 'paper_type' },
                        { label: 'Plate Type', value: 'plate_type' },
                        { label: 'Printing', value: 'printing' },
                        { label: 'Sizes', value: 'print_size' },
                      ]}
                    />
                    <Button type="primary" icon={<PlusOutlined />} onClick={() => { setDropModal(true); dropForm.resetFields(); }}>
                      Add Option
                    </Button>
                  </Space>
                }
              >
                <Table
                  dataSource={dropdownOpts || []}
                  rowKey="id"
                  pagination={false}
                  scroll={{ x: 500 }}
                  columns={[
                    { title: 'Label', dataIndex: 'label' },
                    { title: 'Value', dataIndex: 'value' },
                    { title: 'Order', dataIndex: 'sort_order' },
                    {
                      title: 'Actions',
                      key: 'actions',
                      width: 80,
                      render: (_: unknown, r: DropdownOption) => (
                        <Popconfirm title="Delete?" onConfirm={() => deleteDropMut.mutate(r.id)}>
                          <Button type="text" danger icon={<DeleteOutlined />} size="small" />
                        </Popconfirm>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          }] : []),
        ]}
      />

      {/* Create User Modal */}
      <Modal
        title="Create User"
        open={userModal}
        onCancel={() => setUserModal(false)}
        onOk={() => userForm.submit()}
        confirmLoading={createUserMut.isPending}
      >
        <Form form={userForm} layout="vertical" onFinish={(v) => createUserMut.mutate(v)}>
          <Form.Item name="full_name" label="Full Name" rules={[{ required: true }]}>
            <Input placeholder="Full name" />
          </Form.Item>
          <Form.Item name="email" label="Email" rules={[{ required: true, type: 'email' }]}>
            <Input placeholder="Email" />
          </Form.Item>
          <Form.Item name="password" label="Password" rules={[{ required: true, min: 6 }]}>
            <Input.Password placeholder="Min 6 characters" />
          </Form.Item>
          <Form.Item name="role" label="Role" rules={[{ required: true }]}>
            <Select options={[
              { label: 'Admin', value: 'admin' },
              { label: 'Manager', value: 'manager' },
              { label: 'Operator', value: 'operator' },
            ].filter(() => true)} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Add Dropdown Option Modal */}
      <Modal
        title={`Add ${dropCategory.replace('_', ' ')} option`}
        open={dropModal}
        onCancel={() => setDropModal(false)}
        onOk={() => dropForm.submit()}
        confirmLoading={createDropMut.isPending}
      >
        <Form form={dropForm} layout="vertical" initialValues={{ sort_order: 0 }} onFinish={(v) => createDropMut.mutate(v)}>
          <Form.Item name="label" label="Label" rules={[{ required: true }]}>
            <Input placeholder="Display label" />
          </Form.Item>
          <Form.Item name="value" label="Value" rules={[{ required: true }]}>
            <Input placeholder="Stored value" />
          </Form.Item>
          <Form.Item name="sort_order" label="Sort Order">
            <InputNumber style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
