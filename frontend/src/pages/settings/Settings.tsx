import { useState } from 'react';
import { Card, Typography, Form, Input, Button, Table, Modal, Select, InputNumber, Tabs, message, Popconfirm, Space, Tag } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UserAddOutlined, LockOutlined, StopOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { authApi } from '../../api/auth';
import { accessApi } from '../../api/access';
import AccessControl from './AccessControl';
import WorkingDay from './WorkingDay';
import { useAuth } from '../../context/AuthContext';
import type { User, DropdownOption, ProductionSection } from '../../types';
import { SECTION_LABELS, SECTION_ORDER } from '../../constants/productionSections';
import api from '../../api/client';
import { notifyMissingFields } from '../../utils/formValidation';

const STAGE_OPTIONS = SECTION_ORDER.map((s) => ({ label: SECTION_LABELS[s], value: s }));

const ASSIGNABLE_ROLES = [
  { label: 'Admin', value: 'admin' },
  { label: 'Manager', value: 'manager' },
  { label: 'Operator', value: 'operator' },
];

const ROLE_LABELS: Record<string, string> = {
  super_admin: 'Super Admin', admin: 'Admin', manager: 'Manager', operator: 'Operator',
};

/** Roles that are limited to production stages (admins always see everything). */
const STAGE_ROLES = ['manager', 'operator'];

function StageTags({ user, seesAll }: { user: User; seesAll: boolean }) {
  if (!STAGE_ROLES.includes(user.role) || seesAll) return <Typography.Text type="secondary">All job cards</Typography.Text>;
  if (user.production_stages.length === 0) return <Tag color="warning">No stages assigned</Tag>;
  return (
    <Space size={[4, 4]} wrap>
      {user.production_stages.map((s) => <Tag key={s}>{SECTION_LABELS[s]}</Tag>)}
    </Space>
  );
}

export default function Settings() {
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuth();
  const [userModal, setUserModal] = useState(false);
  const [userForm] = Form.useForm();
  const [editForm] = Form.useForm();
  const [editing, setEditing] = useState<User | null>(null);
  const newUserRole = Form.useWatch('role', userForm);
  const editRole = Form.useWatch('role', editForm);
  const [pwForm] = Form.useForm();

  const isAdmin = currentUser?.role === 'super_admin' || currentUser?.role === 'admin';
  const { data: users } = useQuery({ queryKey: ['users'], queryFn: authApi.listUsers, enabled: isAdmin });
  const { data: access } = useQuery({ queryKey: ['access'], queryFn: accessApi.get, enabled: isAdmin });
  const seesAllJobs = (role: string) => access?.roles.find((r) => r.role === role)?.granted.includes('jobs.view_all') ?? true;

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

  const updateUserMut = useMutation({
    mutationFn: ({ id, ...data }: { id: number; full_name: string; role: string; production_stages?: ProductionSection[] }) =>
      authApi.updateUser(id, data),
    onSuccess: () => {
      message.success('User updated');
      setEditing(null);
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to update user'),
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
  const [editingDrop, setEditingDrop] = useState<DropdownOption | null>(null);

  const { data: dropdownOpts } = useQuery({
    queryKey: ['dropdown-opts', dropCategory],
    queryFn: () => api.get<DropdownOption[]>(`/settings/dropdowns/${dropCategory}`).then((r) => r.data),
  });

  // Only the label is required; a blank Value is stored as the label and a
  // blank Order as 0.
  const saveDropMut = useMutation({
    mutationFn: (data: { label: string; value?: string; sort_order?: number | null }) => {
      const body = { label: data.label, value: data.value ?? null, sort_order: data.sort_order ?? null };
      return editingDrop
        ? api.put(`/settings/dropdowns/${editingDrop.id}`, body)
        : api.post('/settings/dropdowns', { ...body, category: dropCategory });
    },
    onSuccess: () => {
      message.success(editingDrop ? 'Option updated' : 'Option added');
      setDropModal(false);
      setEditingDrop(null);
      dropForm.resetFields();
      queryClient.invalidateQueries({ queryKey: ['dropdown-opts'] });
    },
    onError: (e: { response?: { data?: { detail?: unknown } } }) => {
      const detail = e.response?.data?.detail;
      message.error(typeof detail === 'string' ? detail : 'Could not save the option');
    },
  });

  const openDropModal = (option: DropdownOption | null) => {
    setEditingDrop(option);
    dropForm.resetFields();
    if (option) {
      dropForm.setFieldsValue({
        label: option.label,
        // A value that just repeats the label is shown as blank (optional).
        value: option.value === option.label ? undefined : option.value,
        sort_order: option.sort_order || undefined,
      });
    }
    setDropModal(true);
  };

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
                <Form form={pwForm} layout="vertical" onFinish={(v) => changePasswordMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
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
                  scroll={{ x: 700 }}
                  columns={[
                    { title: 'Name', dataIndex: 'full_name' },
                    { title: 'Email', dataIndex: 'email' },
                    { title: 'Role', dataIndex: 'role', render: (v: string) => ROLE_LABELS[v] ?? v },
                    {
                      title: 'Sees job cards at',
                      key: 'stages',
                      render: (_: unknown, r: User) => <StageTags user={r} seesAll={seesAllJobs(r.role)} />,
                    },
                    { title: 'Active', dataIndex: 'is_active', render: (v: boolean) => v ? 'Yes' : 'No' },
                    {
                      title: 'Actions',
                      key: 'actions',
                      width: 220,
                      render: (_: unknown, r: User) => (
                        r.role === 'super_admin' ? null : (
                          <Space size={0}>
                            <Button
                              type="text"
                              size="small"
                              icon={<EditOutlined />}
                              onClick={() => {
                                setEditing(r);
                                editForm.setFieldsValue({ full_name: r.full_name, role: r.role, production_stages: r.production_stages });
                              }}
                            >
                              Edit
                            </Button>
                            {r.id === currentUser?.id ? null : r.is_active ? (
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
                            )}
                          </Space>
                        )
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          }] : []),
          ...(isAdmin ? [{
            key: 'access',
            label: 'Access Control',
            children: <AccessControl />,
          }] : []),
          ...(isAdmin ? [{
            key: 'working-day',
            label: 'Working Day',
            children: <WorkingDay />,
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
                        { label: 'Slitting', value: 'slitting' },
                        { label: 'HSL Coating', value: 'hsl_coating' },
                        { label: 'Paper Type', value: 'paper_type' },
                        { label: 'Plate Type', value: 'plate_type' },
                        { label: 'Printing', value: 'printing' },
                        { label: 'Sizes', value: 'print_size' },
                      ]}
                    />
                    <Button type="primary" icon={<PlusOutlined />} onClick={() => openDropModal(null)}>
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
                      width: 100,
                      render: (_: unknown, r: DropdownOption) => (
                        <Space size={0}>
                          <Button type="text" icon={<EditOutlined />} size="small" title="Edit" onClick={() => openDropModal(r)} />
                          <Popconfirm title="Delete?" onConfirm={() => deleteDropMut.mutate(r.id)}>
                            <Button type="text" danger icon={<DeleteOutlined />} size="small" title="Delete" />
                          </Popconfirm>
                        </Space>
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
        <Form form={userForm} layout="vertical" onFinish={(v) => createUserMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Form.Item name="full_name" label="Full Name" rules={[{ required: true }]}>
            <Input placeholder="Full name" />
          </Form.Item>
          <Form.Item name="email" label="Email" rules={[{ required: true, type: 'email' }]}>
            <Input placeholder="Email" />
          </Form.Item>
          <Form.Item name="password" label="Password" rules={[{ required: true, min: 8 }]}>
            <Input.Password placeholder="Min 8 characters" />
          </Form.Item>
          <Form.Item name="role" label="Role" rules={[{ required: true }]}>
            <Select options={ASSIGNABLE_ROLES} />
          </Form.Item>
          {STAGE_ROLES.includes(newUserRole) && (
            <Form.Item
              name="production_stages"
              label="Production stages"
              extra="Unless their role may see every job card (see Access Control), they see and update only the job cards currently waiting on these stages."
            >
              <Select mode="multiple" options={STAGE_OPTIONS} placeholder="Pick one or more stages" />
            </Form.Item>
          )}
        </Form>
      </Modal>

      {/* Edit User Modal */}
      <Modal
        title={`Edit ${editing?.full_name ?? 'user'}`}
        open={!!editing}
        onCancel={() => setEditing(null)}
        onOk={() => editForm.submit()}
        confirmLoading={updateUserMut.isPending}
        destroyOnClose
      >
        <Form
          form={editForm}
          layout="vertical"
          onFinish={(v) => editing && updateUserMut.mutate({ id: editing.id, ...v })} onFinishFailed={notifyMissingFields()}
        >
          <Form.Item name="full_name" label="Full Name" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="role" label="Role" rules={[{ required: true }]}>
            <Select options={ASSIGNABLE_ROLES} disabled={editing?.id === currentUser?.id} />
          </Form.Item>
          {STAGE_ROLES.includes(editRole) && (
            <Form.Item
              name="production_stages"
              label="Production stages"
              extra="Unless their role may see every job card (see Access Control), they see and update only the job cards currently waiting on these stages. With none selected they see none."
            >
              <Select mode="multiple" options={STAGE_OPTIONS} placeholder="Pick one or more stages" />
            </Form.Item>
          )}
        </Form>
      </Modal>

      {/* Add Dropdown Option Modal */}
      <Modal
        title={`${editingDrop ? 'Edit' : 'Add'} ${dropCategory.replace(/_/g, ' ')} option`}
        open={dropModal}
        onCancel={() => { setDropModal(false); setEditingDrop(null); }}
        onOk={() => dropForm.submit()}
        confirmLoading={saveDropMut.isPending}
        destroyOnClose
      >
        <Form form={dropForm} layout="vertical" preserve={false} onFinish={(v) => saveDropMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Form.Item
            name="label"
            label="Label"
            rules={[{ required: true, whitespace: true, message: 'Enter a label' }]}
          >
            <Input placeholder="Display label" maxLength={100} />
          </Form.Item>
          <Form.Item name="value" label="Value (optional)" extra={editingDrop ? 'Leave blank to keep the current value.' : 'Leave blank to use the label.'}>
            <Input placeholder="Stored value" maxLength={100} />
          </Form.Item>
          <Form.Item name="sort_order" label="Order (optional)" extra="Leave blank for 0. Lower numbers are listed first.">
            <InputNumber style={{ width: '100%' }} precision={0} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
